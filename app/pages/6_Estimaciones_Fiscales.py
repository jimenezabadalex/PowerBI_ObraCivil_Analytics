"""Página 6: Estimaciones fiscales orientativas y enlace con movimientos de tesorería.

Las cifras mostradas en esta página son EXCLUSIVAMENTE estimaciones internas de apoyo
y nunca sustituyen declaraciones tributarias oficiales ni el criterio de la asesoría fiscal.
"""

from __future__ import annotations

import sys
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
    EstadoEstimacionFiscal,
    OrigenAuditoria,
    PeriodoFiscal,
)
from obra_civil.services.catalog_service import listar_movimientos
from obra_civil.services.tax_service import (
    actualizar_estimacion_fiscal,
    crear_estimacion_fiscal,
    desvincular_movimiento_fiscal,
    listar_estimaciones_con_resumen,
    listar_vinculos_fiscales,
    vincular_movimiento_fiscal,
)


def main() -> None:
    st.set_page_config(page_title="Estimaciones Fiscales — V2", layout="wide")
    st.title("6 · Estimaciones Fiscales (Orientativas)")

    st.warning(
        "**Aviso importante:** Los cálculos y registros de este módulo son **estimaciones "
        "internas orientativas** para planificación de tesorería. No constituyen declaraciones "
        "fiscales oficiales ni sustituyen la contabilidad o el criterio de la asesoría fiscal."
    )

    if not asegurar_conexion_bd():
        return

    with abrir_sesion() as session:
        resumenes = listar_estimaciones_con_resumen(session)
        movimientos = listar_movimientos(session, limite=200)
        vinculos = listar_vinculos_fiscales(session)

    total_est = sum((Decimal(r.estimacion.cuota_estimada) for r in resumenes), Decimal("0.00"))
    total_pag = sum((r.impacto_neto_pagado for r in resumenes), Decimal("0.00"))
    total_desv = sum((r.desviacion_estimado_vs_pagado for r in resumenes), Decimal("0.00"))

    c1, c2, c3 = st.columns(3)
    c1.metric("Cuota total estimada", formatear_euros(total_est))
    c2.metric("Impacto neto en caja vinculado", formatear_euros(total_pag))
    c3.metric("Diferencia estimado vs. caja", formatear_euros(total_desv))

    st.divider()

    if resumenes:
        df_est = pd.DataFrame(
            [
                {
                    "ID": r.estimacion.id,
                    "Ejercicio": r.estimacion.ejercicio,
                    "Periodo": r.estimacion.periodo.value,
                    "Modelo": r.estimacion.modelo_fiscal,
                    "Tipo": "ESTIMACIÓN" if r.estimacion.es_estimacion else "—",
                    "Base estimada": formatear_euros(r.estimacion.base_calculo_estimada),
                    "Cuota estimada": formatear_euros(r.estimacion.cuota_estimada),
                    "Pagado neto caja": formatear_euros(r.impacto_neto_pagado),
                    "Diferencia": formatear_euros(r.desviacion_estimado_vs_pagado),
                    "Estado": r.estimacion.estado.value,
                }
                for r in resumenes
            ]
        )
        st.dataframe(df_est, use_container_width=True, hide_index=True)
    else:
        st.info("No hay estimaciones fiscales registradas todavía.")

    col_new, col_edit = st.columns(2)
    with col_new:
        st.subheader("Nueva estimación fiscal")
        with st.form("form_crear_estimacion"):
            c_a, c_b, c_c = st.columns(3)
            ejercicio = c_a.number_input("Ejercicio*", min_value=2000, max_value=2100, value=2026)
            periodo = c_b.selectbox(
                "Periodo*",
                list(PeriodoFiscal),
                format_func=lambda x: x.value,
            )
            modelo = c_c.text_input("Modelo orientativo*", placeholder="303")
            c_m1, c_m2 = st.columns(2)
            base_str = c_m1.text_input("Base de cálculo estimada (€)*", value="0.00")
            cuota_str = c_m2.text_input("Cuota estimada (€)*", value="0.00")
            supuestos = st.text_area(
                "Supuestos y criterio de cálculo* (obligatorio)",
                placeholder="Ej. IVA devengado en facturas emitidas T1 menos IVA soportado estimado según documentación.",
            )
            if st.form_submit_button("Guardar estimación", type="primary"):
                try:
                    with abrir_sesion() as session:
                        crear_estimacion_fiscal(
                            session,
                            ejercicio=int(ejercicio),
                            periodo=periodo,
                            modelo_fiscal=modelo,
                            base_calculo_estimada=Decimal(base_str.strip().replace(",", ".")),
                            cuota_estimada=Decimal(cuota_str.strip().replace(",", ".")),
                            supuestos_calculo=supuestos,
                            origen=OrigenAuditoria.STREAMLIT,
                        )
                    st.success("Estimación fiscal registrada correctamente.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"No se pudo guardar la estimación: {exc}")

    with col_edit:
        st.subheader("Actualizar estado de estimación")
        if resumenes:
            mapa_est = {
                f"#{r.estimacion.id} · {r.estimacion.ejercicio} {r.estimacion.periodo.value} Mod {r.estimacion.modelo_fiscal}": r.estimacion
                for r in resumenes
            }
            with st.form("form_estado_estimacion"):
                sel_e = st.selectbox("Estimación", list(mapa_est.keys()))
                obj = mapa_est[sel_e]
                nuevo_estado = st.selectbox(
                    "Nuevo estado",
                    list(EstadoEstimacionFiscal),
                    index=list(EstadoEstimacionFiscal).index(obj.estado),
                    format_func=lambda x: x.value,
                )
                if st.form_submit_button("Actualizar estado"):
                    try:
                        with abrir_sesion() as session:
                            actualizar_estimacion_fiscal(
                                session,
                                estimacion_id=obj.id,
                                estado=nuevo_estado,
                                origen=OrigenAuditoria.STREAMLIT,
                            )
                        st.success("Estado de estimación actualizado.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

    st.divider()
    st.subheader("Vincular pagos o devoluciones bancarias al periodo tributario")
    if resumenes and movimientos:
        mapa_e2 = {
            f"#{r.estimacion.id} · {r.estimacion.ejercicio} {r.estimacion.periodo.value} Mod {r.estimacion.modelo_fiscal}": r.estimacion.id
            for r in resumenes
        }
        mapa_mov = {
            f"#{m.id} | {m.fecha_operacion} | {formatear_euros(m.importe)} | {m.concepto_original[:45]}": m
            for m in movimientos
        }
        with st.form("form_vincular_fiscal"):
            sel_e2 = st.selectbox("Estimación fiscal", list(mapa_e2.keys()))
            sel_m2 = st.selectbox("Movimiento bancario", list(mapa_mov.keys()))
            notas = st.text_input("Notas (opcional)")
            if st.form_submit_button("Vincular movimiento", type="primary"):
                try:
                    with abrir_sesion() as session:
                        vincular_movimiento_fiscal(
                            session,
                            estimacion_id=mapa_e2[sel_e2],
                            movimiento_id=mapa_mov[sel_m2].id,
                            notas=notas or None,
                            origen=OrigenAuditoria.STREAMLIT,
                        )
                    st.success("Movimiento vinculado al periodo fiscal.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    if vinculos:
        df_v = pd.DataFrame(
            [
                {
                    "ID": v.id,
                    "Periodo": (
                        f"{v.estimacion.ejercicio} {v.estimacion.periodo.value} Mod {v.estimacion.modelo_fiscal}"
                        if v.estimacion
                        else str(v.estimacion_id)
                    ),
                    "Movimiento": f"#{v.movimiento_id} · {v.movimiento.concepto_original[:40]}"
                    if v.movimiento
                    else str(v.movimiento_id),
                    "Importe asignado": formatear_euros(v.importe_asignado),
                }
                for v in vinculos
            ]
        )
        st.dataframe(df_v, use_container_width=True, hide_index=True)

        mapa_v = {f"Vínculo #{v.id} ({formatear_euros(v.importe_asignado)})": v.id for v in vinculos}
        with st.form("form_desvincular_fiscal"):
            sel_v = st.selectbox("Desvincular movimiento", list(mapa_v.keys()))
            if st.form_submit_button("Eliminar vínculo"):
                try:
                    with abrir_sesion() as session:
                        desvincular_movimiento_fiscal(
                            session,
                            vinculo_id=mapa_v[sel_v],
                            origen=OrigenAuditoria.STREAMLIT,
                        )
                    st.success("Vínculo fiscal eliminado.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))


if __name__ == "__main__":
    main()
