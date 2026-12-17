"""Página 5: Control de préstamos (capital vs. intereses) y subvenciones (concedido vs. cobrado).

Delega toda la lógica de negocio y persistencia a `obra_civil.services.financing_service`.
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
    EstadoCuotaPrestamo,
    OrigenAuditoria,
    TipoContraparte,
)
from obra_civil.services.billing_service import listar_contrapartes
from obra_civil.services.financing_service import (
    conciliar_cuota_con_movimiento,
    crear_prestamo,
    crear_subvencion,
    desconciliar_cuota_prestamo,
    eliminar_cobro_subvencion,
    listar_cobros_subvencion,
    listar_cuotas_prestamo,
    listar_gastos_disponibles_para_cuotas,
    listar_ingresos_disponibles_para_subvenciones,
    listar_prestamos_con_resumen,
    listar_subvenciones_con_resumen,
    registrar_cobro_subvencion,
)


def _render_tab_prestamos() -> None:
    st.subheader("Control de préstamos y financiación de maquinaria")
    with abrir_sesion() as session:
        resumenes = listar_prestamos_con_resumen(session)
        entidades = listar_contrapartes(
            session,
            solo_activas=True,
            tipos=[
                TipoContraparte.ENTIDAD_FINANCIERA,
                TipoContraparte.PROVEEDOR,
                TipoContraparte.MIXTO,
            ],
        )
        gastos_disp = listar_gastos_disponibles_para_cuotas(session)

    cap_inicial = sum((Decimal(r.prestamo.capital_inicial) for r in resumenes), Decimal("0.00"))
    cap_amort = sum((r.capital_amortizado_acumulado for r in resumenes), Decimal("0.00"))
    cap_pend = sum((r.capital_pendiente_actual for r in resumenes), Decimal("0.00"))
    int_pag = sum((r.intereses_pagados_acumulados for r in resumenes), Decimal("0.00"))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Capital financiado", formatear_euros(cap_inicial))
    c2.metric("Capital amortizado", formatear_euros(cap_amort))
    c3.metric("Capital pendiente", formatear_euros(cap_pend))
    c4.metric("Intereses pagados", formatear_euros(int_pag))

    if resumenes:
        df_p = pd.DataFrame(
            [
                {
                    "ID": r.prestamo.id,
                    "Código": r.prestamo.codigo,
                    "Nombre": r.prestamo.nombre,
                    "Entidad": r.prestamo.entidad_financiera.nombre
                    if r.prestamo.entidad_financiera
                    else "—",
                    "Capital inicial": formatear_euros(r.prestamo.capital_inicial),
                    "Amortizado": formatear_euros(r.capital_amortizado_acumulado),
                    "Pendiente": formatear_euros(r.capital_pendiente_actual),
                    "Intereses": formatear_euros(r.intereses_pagados_acumulados),
                    "Cuotas pagadas": f"{r.cuotas_pagadas}/{r.prestamo.num_cuotas}",
                    "Estado": r.prestamo.estado.value,
                }
                for r in resumenes
            ]
        )
        st.dataframe(df_p, use_container_width=True, hide_index=True)

    with st.expander("Dar de alta nuevo préstamo"):
        if not entidades:
            st.warning(
                "Cree primero una contraparte activa de tipo ENTIDAD_FINANCIERA, PROVEEDOR o MIXTO "
                "en la página 4."
            )
        else:
            mapa_ent = {f"{e.nombre} (#{e.id})": e.id for e in entidades}
            with st.form("form_crear_prestamo"):
                c_a, c_b = st.columns(2)
                codigo = c_a.text_input("Código*", placeholder="PREST-MAQ-2026")
                nombre = c_b.text_input("Descripción*", placeholder="Financiación Excavadora Demo")
                ent_lbl = st.selectbox("Entidad financiera*", list(mapa_ent.keys()))
                activo = st.text_input("Activo financiado (opcional)", placeholder="Excavadora 20T")
                c_1, c_2, c_3, c_4 = st.columns(4)
                fecha_ini = c_1.date_input("Fecha inicio", value=date.today())
                cap_str = c_2.text_input("Capital inicial (€)*", value="24000.00")
                tasa_str = c_3.text_input("Interés anual (%)*", value="4.5000")
                num_cuotas = c_4.number_input("Nº cuotas", min_value=1, max_value=360, value=24)
                generar_cal = st.checkbox(
                    "Generar automáticamente el cuadro de amortización francés en Decimal",
                    value=True,
                )
                if st.form_submit_button("Guardar préstamo", type="primary"):
                    try:
                        with abrir_sesion() as session:
                            crear_prestamo(
                                session,
                                codigo=codigo,
                                nombre=nombre,
                                contraparte_id=mapa_ent[ent_lbl],
                                fecha_inicio=fecha_ini,
                                capital_inicial=Decimal(cap_str.strip().replace(",", ".")),
                                tipo_interes_anual=Decimal(tasa_str.strip().replace(",", ".")),
                                num_cuotas=int(num_cuotas),
                                activo_financiado=activo or None,
                                generar_calendario=generar_cal,
                                origen=OrigenAuditoria.STREAMLIT,
                            )
                        st.success("Préstamo registrado correctamente.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"No se pudo crear el préstamo: {exc}")

    if resumenes:
        st.divider()
        mapa_pr = {f"{r.prestamo.codigo} — {r.prestamo.nombre}": r.prestamo.id for r in resumenes}
        sel_pr = st.selectbox("Inspeccionar cuotas del préstamo", list(mapa_pr.keys()))
        prestamo_id = mapa_pr[sel_pr]

        with abrir_sesion() as session:
            cuotas = listar_cuotas_prestamo(session, prestamo_id=prestamo_id)

        if cuotas:
            df_c = pd.DataFrame(
                [
                    {
                        "Cuota #": c.numero_cuota,
                        "Vencimiento": c.fecha_vencimiento,
                        "Cuota total": formatear_euros(c.cuota_total),
                        "Capital amortizado": formatear_euros(c.capital_amortizado),
                        "Intereses": formatear_euros(c.intereses),
                        "Comisiones": formatear_euros(c.comisiones),
                        "Capital pendiente": formatear_euros(c.capital_pendiente_tras_cuota),
                        "Estado": c.estado.value,
                        "Movimiento": f"#{c.movimiento_id}" if c.movimiento_id else "—",
                    }
                    for c in cuotas
                ]
            )
            st.dataframe(df_c, use_container_width=True, hide_index=True)

            pendientes = [c for c in cuotas if c.estado == EstadoCuotaPrestamo.PENDIENTE]
            conciliadas = [c for c in cuotas if c.movimiento_id is not None]

            col_conc, col_des = st.columns(2)
            with col_conc:
                st.markdown("**Conciliar cuota con movimiento de GASTO**")
                if pendientes and gastos_disp:
                    mapa_cuo = {
                        f"Cuota #{c.numero_cuota} ({c.fecha_vencimiento}) · {formatear_euros(c.cuota_total)}": c.id
                        for c in pendientes
                    }
                    mapa_g = {
                        f"#{m.id} | {m.fecha_operacion} | {formatear_euros(m.importe)} | {m.concepto_original[:40]}": m.id
                        for m in gastos_disp
                    }
                    with st.form("form_conciliar_cuota"):
                        sel_c = st.selectbox("Cuota pendiente", list(mapa_cuo.keys()))
                        sel_g = st.selectbox("Movimiento bancario (GASTO)", list(mapa_g.keys()))
                        if st.form_submit_button("Conciliar cuota", type="primary"):
                            try:
                                with abrir_sesion() as session:
                                    conciliar_cuota_con_movimiento(
                                        session,
                                        cuota_id=mapa_cuo[sel_c],
                                        movimiento_id=mapa_g[sel_g],
                                        origen=OrigenAuditoria.STREAMLIT,
                                    )
                                st.success("Cuota conciliada correctamente.")
                                st.rerun()
                            except ValueError as exc:
                                st.error(str(exc))
                else:
                    st.info("No hay cuotas pendientes y/o movimientos de gasto libres.")

            with col_des:
                st.markdown("**Desconciliar cuota**")
                if conciliadas:
                    mapa_des = {
                        f"Cuota #{c.numero_cuota} (Mov #{c.movimiento_id})": c.id
                        for c in conciliadas
                    }
                    with st.form("form_desconciliar_cuota"):
                        sel_d = st.selectbox("Cuota conciliada", list(mapa_des.keys()))
                        if st.form_submit_button("Desconciliar cuota"):
                            try:
                                with abrir_sesion() as session:
                                    desconciliar_cuota_prestamo(
                                        session,
                                        cuota_id=mapa_des[sel_d],
                                        origen=OrigenAuditoria.STREAMLIT,
                                    )
                                st.success("Cuota desconciliada.")
                                st.rerun()
                            except ValueError as exc:
                                st.error(str(exc))


def _render_tab_subvenciones() -> None:
    st.subheader("Control de subvenciones (concedido vs. cobrado en caja)")
    with abrir_sesion() as session:
        resumenes = listar_subvenciones_con_resumen(session)
        organismos = listar_contrapartes(
            session,
            solo_activas=True,
            tipos=[
                TipoContraparte.ORGANISMO_PUBLICO,
                TipoContraparte.ENTIDAD_FINANCIERA,
                TipoContraparte.OTRO,
            ],
        )
        ingresos_disp = listar_ingresos_disponibles_para_subvenciones(session)
        cobros = listar_cobros_subvencion(session)

    total_conc = sum(
        (Decimal(r.subvencion.importe_concedido or 0) for r in resumenes),
        Decimal("0.00"),
    )
    total_cobr = sum((r.importe_cobrado for r in resumenes), Decimal("0.00"))
    total_pend = sum((r.importe_pendiente_cobro for r in resumenes), Decimal("0.00"))

    c1, c2, c3 = st.columns(3)
    c1.metric("Total concedido", formatear_euros(total_conc))
    c2.metric("Total cobrado en banco", formatear_euros(total_cobr))
    c3.metric("Pendiente de cobro", formatear_euros(total_pend))

    if resumenes:
        df_s = pd.DataFrame(
            [
                {
                    "ID": r.subvencion.id,
                    "Código": r.subvencion.codigo,
                    "Nombre": r.subvencion.nombre,
                    "Organismo": r.subvencion.organismo.nombre if r.subvencion.organismo else "—",
                    "Solicitado": formatear_euros(r.subvencion.importe_solicitado),
                    "Concedido": formatear_euros(r.subvencion.importe_concedido),
                    "Cobrado": formatear_euros(r.importe_cobrado),
                    "Pendiente": formatear_euros(r.importe_pendiente_cobro),
                    "Estado": r.subvencion.estado.value,
                }
                for r in resumenes
            ]
        )
        st.dataframe(df_s, use_container_width=True, hide_index=True)

    with st.expander("Registrar nueva subvención"):
        if not organismos:
            st.warning(
                "Cree primero una contraparte activa de tipo ORGANISMO_PUBLICO en la página 4."
            )
        else:
            mapa_org = {f"{o.nombre} (#{o.id})": o.id for o in organismos}
            with st.form("form_crear_subvencion"):
                c_a, c_b = st.columns(2)
                codigo = c_a.text_input("Código expediente*", placeholder="SUBV-2026-01")
                nombre = c_b.text_input("Nombre*", placeholder="Ayuda Modernización Maquinaria")
                org_lbl = st.selectbox("Organismo concedente*", list(mapa_org.keys()))
                c_1, c_2, c_3 = st.columns(3)
                fecha_conc = c_1.date_input("Fecha concesión", value=date.today())
                imp_sol_str = c_2.text_input("Importe solicitado (€)", value="0.00")
                imp_conc_str = c_3.text_input("Importe concedido (€)", value="0.00")
                condiciones = st.text_input("Condiciones / observaciones (opcional)")
                if st.form_submit_button("Guardar subvención", type="primary"):
                    try:
                        sol_val = Decimal(imp_sol_str.strip().replace(",", "."))
                        conc_val = Decimal(imp_conc_str.strip().replace(",", "."))
                        with abrir_sesion() as session:
                            crear_subvencion(
                                session,
                                codigo=codigo,
                                nombre=nombre,
                                contraparte_id=mapa_org[org_lbl],
                                fecha_concesion=fecha_conc,
                                importe_solicitado=sol_val if sol_val > 0 else None,
                                importe_concedido=conc_val if conc_val > 0 else None,
                                condiciones=condiciones or None,
                                origen=OrigenAuditoria.STREAMLIT,
                            )
                        st.success("Subvención registrada correctamente.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"No se pudo crear la subvención: {exc}")

    st.divider()
    col_reg, col_del = st.columns(2)
    with col_reg:
        st.markdown("**Registrar cobro efectivo de subvención (INGRESO)**")
        if resumenes and ingresos_disp:
            mapa_sub = {
                f"{r.subvencion.codigo} · {r.subvencion.nombre} (Pend: {formatear_euros(r.importe_pendiente_cobro)})": r.subvencion.id
                for r in resumenes
            }
            mapa_ing = {
                f"#{m.id} | {m.fecha_operacion} | {formatear_euros(m.importe)} | {m.concepto_original[:40]}": m
                for m in ingresos_disp
            }
            with st.form("form_cobro_subvencion"):
                sel_sub = st.selectbox("Subvención", list(mapa_sub.keys()))
                sel_ing = st.selectbox("Movimiento bancario (INGRESO)", list(mapa_ing.keys()))
                imp_str = st.text_input(
                    "Importe cobrado (€)",
                    value=f"{Decimal(mapa_ing[sel_ing].importe):.2f}",
                )
                if st.form_submit_button("Vincular cobro", type="primary"):
                    try:
                        with abrir_sesion() as session:
                            registrar_cobro_subvencion(
                                session,
                                subvencion_id=mapa_sub[sel_sub],
                                movimiento_id=mapa_ing[sel_ing].id,
                                importe_cobrado=Decimal(imp_str.strip().replace(",", ".")),
                                origen=OrigenAuditoria.STREAMLIT,
                            )
                        st.success("Cobro de subvención registrado.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        else:
            st.info("Se requiere al menos una subvención y un movimiento de INGRESO libre.")

    with col_del:
        st.markdown("**Cobros registrados**")
        if cobros:
            df_cb = pd.DataFrame(
                [
                    {
                        "ID": c.id,
                        "Subvención": c.subvencion.codigo if c.subvencion else c.subvencion_id,
                        "Movimiento": f"#{c.movimiento_id}",
                        "Fecha cobro": c.fecha_cobro,
                        "Importe": formatear_euros(c.importe_cobrado),
                    }
                    for c in cobros
                ]
            )
            st.dataframe(df_cb, use_container_width=True, hide_index=True)

            mapa_cb = {
                f"Cobro #{c.id} · {formatear_euros(c.importe_cobrado)}": c.id for c in cobros
            }
            with st.form("form_del_cobro_subv"):
                sel_cb = st.selectbox("Eliminar cobro", list(mapa_cb.keys()))
                if st.form_submit_button("Eliminar cobro seleccionado"):
                    try:
                        with abrir_sesion() as session:
                            eliminar_cobro_subvencion(
                                session,
                                cobro_id=mapa_cb[sel_cb],
                                origen=OrigenAuditoria.STREAMLIT,
                            )
                        st.success("Cobro eliminado y estado recalculado.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))


def main() -> None:
    st.set_page_config(page_title="Préstamos y Subvenciones — V2", layout="wide")
    st.title("5 · Control de Préstamos y Subvenciones")

    if not asegurar_conexion_bd():
        return

    tab_pr, tab_sub = st.tabs(["Préstamos y Maquinaria", "Subvenciones"])
    with tab_pr:
        _render_tab_prestamos()
    with tab_sub:
        _render_tab_subvenciones()


if __name__ == "__main__":
    main()
