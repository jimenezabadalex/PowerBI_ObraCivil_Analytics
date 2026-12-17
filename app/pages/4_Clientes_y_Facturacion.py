"""Página 4: Gestión de contrapartes/clientes, facturación emitida y conciliación bancaria.

Mantiene separada la facturación emitida (devengo) de los cobros bancarios (caja)
y delega toda la lógica a `obra_civil.services.billing_service`.
"""

from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import pandas as pd
import streamlit as st

from components.db_context import abrir_sesion
from components.ui_helpers import asegurar_conexion_bd, formatear_euros
from obra_civil.db.models.enums import (
    EstadoFactura,
    LineaNegocio,
    OrigenAuditoria,
    TipoContraparte,
)
from obra_civil.services.billing_service import (
    actualizar_contraparte,
    anular_factura_emitida,
    conciliar_factura_con_movimiento,
    crear_contraparte,
    crear_factura_emitida,
    eliminar_conciliacion,
    listar_cobros_disponibles_para_conciliar,
    listar_conciliaciones,
    listar_contrapartes,
    listar_facturas_con_resumen,
    obtener_resumen_facturacion,
)


def _render_tab_contrapartes() -> None:
    st.subheader("Maestro de contrapartes y clientes")
    with abrir_sesion() as session:
        contrapartes = listar_contrapartes(session, solo_activas=False)

    if contrapartes:
        df_cp = pd.DataFrame(
            [
                {
                    "ID": c.id,
                    "Nombre": c.nombre,
                    "Tipo": c.tipo_contraparte.value,
                    "NIF/CIF": c.nif_cif or "—",
                    "Alias anónimo": c.alias_anonimo or "—",
                    "Activo": "Sí" if c.activo else "No",
                }
                for c in contrapartes
            ]
        )
        st.dataframe(df_cp, use_container_width=True, hide_index=True)
    else:
        st.info("Aún no existen contrapartes registradas.")

    col_new, col_edit = st.columns(2)
    with col_new:
        st.markdown("**Nueva contraparte**")
        with st.form("form_crear_contraparte"):
            nombre = st.text_input("Nombre o razón social*", placeholder="CLIENTE_FICTICIO_OBRA_01")
            tipo = st.selectbox(
                "Tipo de contraparte",
                list(TipoContraparte),
                format_func=lambda x: x.value,
            )
            nif = st.text_input("NIF/CIF (opcional)", placeholder="B00000001")
            alias = st.text_input("Alias anónimo (opcional)", placeholder="CLIENTE_001")
            notas = st.text_input("Notas (opcional)")
            if st.form_submit_button("Guardar contraparte", type="primary"):
                try:
                    with abrir_sesion() as session:
                        crear_contraparte(
                            session,
                            nombre=nombre,
                            tipo_contraparte=tipo,
                            nif_cif=nif or None,
                            alias_anonimo=alias or None,
                            notas=notas or None,
                            origen=OrigenAuditoria.STREAMLIT,
                        )
                    st.success("Contraparte creada correctamente.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    with col_edit:
        st.markdown("**Activar / desactivar contraparte**")
        if contrapartes:
            mapa = {
                f"#{c.id} · {c.nombre} ({c.tipo_contraparte.value})": c for c in contrapartes
            }
            with st.form("form_toggle_contraparte"):
                sel = st.selectbox("Contraparte", list(mapa.keys()))
                obj = mapa[sel]
                nuevo_activo = st.checkbox("Activa", value=obj.activo)
                if st.form_submit_button("Actualizar estado"):
                    try:
                        with abrir_sesion() as session:
                            actualizar_contraparte(
                                session,
                                contraparte_id=obj.id,
                                activo=nuevo_activo,
                                origen=OrigenAuditoria.STREAMLIT,
                            )
                        st.success("Estado de contraparte actualizado.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))


def _render_tab_facturas() -> None:
    st.subheader("Facturación emitida (ingresos devengados)")
    with abrir_sesion() as session:
        clientes = listar_contrapartes(
            session,
            solo_activas=True,
            tipos=[TipoContraparte.CLIENTE, TipoContraparte.MIXTO],
        )
        resumenes = listar_facturas_con_resumen(session, incluir_anuladas=True)

    if resumenes:
        df_fact = pd.DataFrame(
            [
                {
                    "ID": r.factura.id,
                    "Nº Factura": r.factura.numero_factura,
                    "Cliente": r.factura.cliente.nombre if r.factura.cliente else "—",
                    "Emisión": r.factura.fecha_emision,
                    "Línea": r.factura.linea_negocio.value,
                    "Base": formatear_euros(r.factura.base_imponible),
                    "IVA (%)": f"{r.factura.iva_porcentaje:.2f} %",
                    "Total factura": formatear_euros(r.factura.total_factura),
                    "Cobrado": formatear_euros(r.importe_cobrado),
                    "Pendiente": formatear_euros(r.importe_pendiente),
                    "Estado": r.factura.estado.value,
                }
                for r in resumenes
            ]
        )
        st.dataframe(df_fact, use_container_width=True, hide_index=True)
    else:
        st.info("No hay facturas emitidas registradas todavía.")

    col_new, col_cancel = st.columns(2)
    with col_new:
        st.markdown("**Registrar nueva factura emitida**")
        if not clientes:
            st.warning("Cree primero al menos una contraparte activa de tipo CLIENTE o MIXTO.")
        else:
            mapa_clientes = {f"{c.nombre} (#{c.id})": c.id for c in clientes}
            with st.form("form_crear_factura"):
                numero = st.text_input("Número de factura*", placeholder="F-2026-0001")
                cliente_lbl = st.selectbox("Cliente*", list(mapa_clientes.keys()))
                c_f1, c_f2 = st.columns(2)
                fecha_emision = c_f1.date_input("Fecha de emisión", value=date.today())
                fecha_venc = c_f2.date_input("Fecha de vencimiento", value=date.today())
                linea = st.selectbox(
                    "Línea de negocio",
                    list(LineaNegocio),
                    format_func=lambda x: x.value,
                )
                c_m1, c_m2, c_m3 = st.columns(3)
                base_str = c_m1.text_input("Base imponible (€)*", value="0.00")
                iva_str = c_m2.text_input("IVA (%)", value="0.00")
                ret_str = c_m3.text_input("Retención (%)", value="0.00")
                notas = st.text_input("Notas (opcional)")
                if st.form_submit_button("Registrar factura", type="primary"):
                    try:
                        base_dec = Decimal(base_str.strip().replace(",", "."))
                        iva_dec = Decimal(iva_str.strip().replace(",", "."))
                        ret_dec = Decimal(ret_str.strip().replace(",", "."))
                        with abrir_sesion() as session:
                            crear_factura_emitida(
                                session,
                                numero_factura=numero,
                                contraparte_id=mapa_clientes[cliente_lbl],
                                fecha_emision=fecha_emision,
                                fecha_vencimiento=fecha_venc,
                                linea_negocio=linea,
                                base_imponible=base_dec,
                                iva_porcentaje=iva_dec,
                                retencion_porcentaje=ret_dec,
                                notas=notas or None,
                                origen=OrigenAuditoria.STREAMLIT,
                            )
                        st.success("Factura emitida registrada correctamente.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"No se pudo registrar la factura: {exc}")

    with col_cancel:
        st.markdown("**Anular factura emitida (sin conciliaciones)**")
        anulables = [
            r for r in resumenes if r.factura.estado != EstadoFactura.ANULADA and r.importe_cobrado == Decimal("0.00")
        ]
        if anulables:
            mapa_anular = {
                f"{r.factura.numero_factura} · {formatear_euros(r.factura.total_factura)}": r.factura.id
                for r in anulables
            }
            with st.form("form_anular_factura"):
                sel_fact = st.selectbox("Factura", list(mapa_anular.keys()))
                motivo = st.text_input("Motivo de anulación")
                if st.form_submit_button("Anular factura"):
                    try:
                        with abrir_sesion() as session:
                            anular_factura_emitida(
                                session,
                                factura_id=mapa_anular[sel_fact],
                                motivo=motivo or None,
                                origen=OrigenAuditoria.STREAMLIT,
                            )
                        st.success("Factura anulada correctamente.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
        else:
            st.info("No hay facturas pendientes sin conciliaciones disponibles para anular.")


def _render_tab_conciliacion() -> None:
    st.subheader("Conciliación entre facturas emitidas y cobros bancarios")
    with abrir_sesion() as session:
        facturas_pend = [
            r
            for r in listar_facturas_con_resumen(session, incluir_anuladas=False)
            if r.importe_pendiente > Decimal("0.00")
        ]
        cobros_disp = listar_cobros_disponibles_para_conciliar(session, solo_con_disponible=True)
        conciliaciones = listar_conciliaciones(session, limite=100)

    if not facturas_pend or not cobros_disp:
        st.info(
            "Para conciliar se necesita al menos una factura pendiente de cobro y un movimiento "
            "bancario de INGRESO con importe disponible."
        )
    else:
        mapa_f = {
            f"{r.factura.numero_factura} | {r.factura.cliente.nombre if r.factura.cliente else '—'} | Pend: {formatear_euros(r.importe_pendiente)}": r
            for r in facturas_pend
        }
        mapa_m = {
            f"#{c.movimiento.id} | {c.movimiento.fecha_operacion} | {c.movimiento.concepto_original[:45]} | Disp: {formatear_euros(c.importe_disponible)}": c
            for c in cobros_disp
        }
        with st.form("form_conciliar_factura"):
            sel_f = st.selectbox("Factura pendiente", list(mapa_f.keys()))
            sel_m = st.selectbox("Cobro bancario disponible (INGRESO)", list(mapa_m.keys()))
            sugerido = min(mapa_f[sel_f].importe_pendiente, mapa_m[sel_m].importe_disponible)
            imp_str = st.text_input("Importe a aplicar (€)*", value=f"{sugerido:.2f}")
            notas = st.text_input("Notas de conciliación (opcional)")
            if st.form_submit_button("Conciliar cobro con factura", type="primary"):
                try:
                    importe_dec = Decimal(imp_str.strip().replace(",", "."))
                    with abrir_sesion() as session:
                        conciliar_factura_con_movimiento(
                            session,
                            factura_id=mapa_f[sel_f].factura.id,
                            movimiento_id=mapa_m[sel_m].movimiento.id,
                            importe_aplicado=importe_dec,
                            notas=notas or None,
                            origen=OrigenAuditoria.STREAMLIT,
                        )
                    st.success("Conciliación registrada correctamente.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"No se pudo conciliar: {exc}")

    st.divider()
    st.markdown("**Conciliaciones registradas**")
    if conciliaciones:
        df_conc = pd.DataFrame(
            [
                {
                    "ID": c.id,
                    "Fecha": c.fecha_conciliacion,
                    "Factura": c.factura.numero_factura if c.factura else "—",
                    "Cliente": c.factura.cliente.nombre if c.factura and c.factura.cliente else "—",
                    "Movimiento": f"#{c.movimiento_id} · {c.movimiento.concepto_original[:40]}"
                    if c.movimiento
                    else str(c.movimiento_id),
                    "Importe aplicado": formatear_euros(c.importe_aplicado),
                }
                for c in conciliaciones
            ]
        )
        st.dataframe(df_conc, use_container_width=True, hide_index=True)

        mapa_del = {
            f"Conciliación #{c.id} · {c.factura.numero_factura if c.factura else c.factura_id} ({formatear_euros(c.importe_aplicado)})": c.id
            for c in conciliaciones
        }
        with st.form("form_eliminar_conciliacion"):
            sel_del = st.selectbox("Deshacer conciliación", list(mapa_del.keys()))
            if st.form_submit_button("Eliminar conciliación seleccionada"):
                try:
                    with abrir_sesion() as session:
                        eliminar_conciliacion(
                            session,
                            conciliacion_id=mapa_del[sel_del],
                            origen=OrigenAuditoria.STREAMLIT,
                        )
                    st.success("Conciliación eliminada y estado de factura recalculado.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
    else:
        st.info("No existen conciliaciones registradas todavía.")


def main() -> None:
    st.set_page_config(page_title="Clientes y Facturación — V2", layout="wide")
    st.title("4 · Clientes, Facturación Emitida y Conciliación Bancaria")

    if not asegurar_conexion_bd():
        return

    with abrir_sesion() as session:
        resumen = obtener_resumen_facturacion(session)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Facturas activas", resumen.facturas_activas)
    c2.metric("Total facturado (devengo)", formatear_euros(resumen.total_facturado))
    c3.metric("Cobrado conciliado (caja)", formatear_euros(resumen.total_cobrado_conciliado))
    c4.metric("Pendiente de cobro", formatear_euros(resumen.total_pendiente_cobro))

    st.divider()

    tab_cp, tab_fact, tab_conc = st.tabs(
        ["Contrapartes y Clientes", "Facturas Emitidas", "Conciliación Bancaria"]
    )
    with tab_cp:
        _render_tab_contrapartes()
    with tab_fact:
        _render_tab_facturas()
    with tab_conc:
        _render_tab_conciliacion()


if __name__ == "__main__":
    main()
