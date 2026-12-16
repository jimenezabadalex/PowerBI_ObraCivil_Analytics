"""Página 2: Revisión manual y reclasificación automática segura de movimientos."""

from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import pandas as pd
import streamlit as st

from components.db_context import abrir_sesion
from components.ui_helpers import (
    asegurar_conexion_bd,
    etiqueta_estado_clasificacion,
    formatear_euros,
)
from obra_civil.db.models.enums import EstadoClasificacion, OrigenAuditoria
from obra_civil.services.catalog_service import (
    listar_categorias,
    listar_cuentas,
    listar_movimientos,
)
from obra_civil.services.classification_service import (
    aplicar_revision_manual,
    reclasificar_automaticos,
)


def main() -> None:
    st.set_page_config(page_title="Revisión y Clasificación — V2", layout="wide")
    st.title("2 · Revisión Manual y Clasificación de Movimientos")

    if not asegurar_conexion_bd():
        return

    with abrir_sesion() as session:
        cuentas = listar_cuentas(session, solo_activas=True)
        categorias = listar_categorias(session, solo_activas=True)

    col_f1, col_f2, col_f3 = st.columns(3)

    opciones_cuenta: dict[str, int | None] = {"Todas las cuentas": None}
    for c in cuentas:
        opciones_cuenta[f"{c.codigo} — {c.nombre}"] = c.id
    cuenta_sel = col_f1.selectbox("Cuenta", list(opciones_cuenta.keys()))
    cuenta_id = opciones_cuenta[cuenta_sel]

    todos_estados = list(EstadoClasificacion)
    estados_defecto = [EstadoClasificacion.SIN_CLASIFICAR, EstadoClasificacion.AMBIGUO]
    estados_sel = col_f2.multiselect(
        "Estados a mostrar",
        options=todos_estados,
        default=estados_defecto,
        format_func=etiqueta_estado_clasificacion,
    )
    texto_busqueda = col_f3.text_input("Buscar por concepto", placeholder="Ej. TALLER, COMBUSTIBLE")

    col_btn1, col_btn2 = st.columns([1, 3])
    solo_pendientes = col_btn2.checkbox(
        "Reclasificar solo pendientes (Sin clasificar / Ambiguo)",
        value=True,
    )
    if col_btn1.button("Ejecutar reclasificación automática"):
        with abrir_sesion() as session:
            res = reclasificar_automaticos(
                session,
                cuenta_id=cuenta_id,
                solo_pendientes=solo_pendientes,
                origen=OrigenAuditoria.STREAMLIT,
            )
        st.success(
            f"Reclasificación completada: {res.evaluados} evaluados, {res.actualizados} "
            f"actualizados, {res.protegidos_manual} protegidos por revisión manual."
        )
        st.rerun()

    st.divider()

    with abrir_sesion() as session:
        movimientos = listar_movimientos(
            session,
            cuenta_id=cuenta_id,
            estados=estados_sel or None,
            texto_busqueda=texto_busqueda or None,
            limite=200,
        )

    st.subheader(f"Movimientos encontrados ({len(movimientos)})")
    if not movimientos:
        st.info("No hay movimientos que coincidan con los filtros actuales.")
        return

    df_movs = pd.DataFrame(
        [
            {
                "ID": m.id,
                "Fecha": m.fecha_operacion,
                "Cuenta": m.cuenta.codigo if m.cuenta else "—",
                "Concepto": m.concepto_original,
                "Importe": formatear_euros(m.importe),
                "Flujo": m.tipo_flujo.value,
                "Categoría actual": m.categoria.nombre if m.categoria else "—",
                "Estado": etiqueta_estado_clasificacion(m.estado_clasificacion),
                "Manual": "Sí" if m.revisado_manual else "No",
            }
            for m in movimientos
        ]
    )
    st.dataframe(df_movs, use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("Aplicar revisión manual (protegida frente a reglas automáticas)")

    if not categorias:
        st.warning("No existen categorías activas. Cree o inicialice categorías en la página 3.")
        return

    mapa_movs = {
        f"#{m.id} | {m.fecha_operacion} | {formatear_euros(m.importe)} | {m.concepto_original[:60]}": m.id
        for m in movimientos
    }
    mapa_cats = {f"{c.nombre} ({c.naturaleza.value})": c.id for c in categorias}

    with st.form("form_revision_manual"):
        mov_label = st.selectbox("Movimiento a revisar", list(mapa_movs.keys()))
        cat_label = st.selectbox("Categoría asignada", list(mapa_cats.keys()))
        notas = st.text_input("Notas de revisión (opcional)")
        guardar = st.form_submit_button("Guardar revisión manual", type="primary")
        if guardar:
            try:
                with abrir_sesion() as session:
                    aplicar_revision_manual(
                        session,
                        movimiento_id=mapa_movs[mov_label],
                        categoria_id=mapa_cats[cat_label],
                        notas=notas or None,
                        origen=OrigenAuditoria.STREAMLIT,
                    )
                st.success(
                    f"Movimiento #{mapa_movs[mov_label]} marcado como revisado manualmente."
                )
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))


if __name__ == "__main__":
    main()
