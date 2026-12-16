"""Página 3: Gestión de categorías, reglas priorizadas y probador interactivo."""

from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import pandas as pd
import streamlit as st

from components.db_context import abrir_sesion
from components.ui_helpers import asegurar_conexion_bd, etiqueta_estado_clasificacion
from obra_civil.db.models.enums import (
    DireccionMovimiento,
    NaturalezaCategoria,
    TipoCoincidenciaRegla,
    TipoFlujo,
)
from obra_civil.services.catalog_service import (
    actualizar_categoria,
    actualizar_regla,
    crear_categoria,
    crear_regla,
    inicializar_categorias_base,
    listar_categorias,
    listar_reglas,
    probar_reglas_sobre_concepto,
)


def _render_tab_categorias() -> None:
    col_head, col_btn = st.columns([3, 1])
    col_head.subheader("Catálogo de categorías")
    if col_btn.button("Cargar categorías iniciales"):
        with abrir_sesion() as session:
            res = inicializar_categorias_base(session)
        st.success(
            f"Seed ejecutado: {res['insertadas']} insertadas, {res['existentes']} ya existentes."
        )
        st.rerun()

    with abrir_sesion() as session:
        categorias = listar_categorias(session, solo_activas=False)

    if categorias:
        df_cats = pd.DataFrame(
            [
                {
                    "ID": c.id,
                    "Código": c.codigo,
                    "Nombre": c.nombre,
                    "Naturaleza": c.naturaleza.value,
                    "Dirección": c.direccion_esperada.value,
                    "Ingreso operativo": "Sí" if c.es_ingreso_operativo else "No",
                    "Activa": "Sí" if c.activa else "No",
                }
                for c in categorias
            ]
        )
        st.dataframe(df_cats, use_container_width=True, hide_index=True)

    col_new, col_edit = st.columns(2)
    with col_new:
        st.markdown("**Nueva categoría**")
        with st.form("form_crear_categoria"):
            codigo = st.text_input("Código*", placeholder="SUMINISTROS_OBRA")
            nombre = st.text_input("Nombre*", placeholder="Suministros de Obra")
            naturaleza = st.selectbox("Naturaleza", list(NaturalezaCategoria), format_func=lambda x: x.value)
            direccion = st.selectbox("Dirección esperada", list(DireccionMovimiento), format_func=lambda x: x.value)
            es_ing_op = st.checkbox("Es ingreso operativo")
            descripcion = st.text_input("Descripción (opcional)")
            if st.form_submit_button("Crear categoría", type="primary"):
                try:
                    with abrir_sesion() as session:
                        crear_categoria(
                            session,
                            codigo=codigo,
                            nombre=nombre,
                            naturaleza=naturaleza,
                            direccion_esperada=direccion,
                            es_ingreso_operativo=es_ing_op,
                            descripcion=descripcion or None,
                        )
                    st.success("Categoría creada correctamente.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    with col_edit:
        st.markdown("**Activar / desactivar categoría**")
        if categorias:
            mapa = {f"#{c.id} · {c.nombre} ({'Activa' if c.activa else 'Inactiva'})": c for c in categorias}
            with st.form("form_toggle_categoria"):
                sel = st.selectbox("Categoría", list(mapa.keys()))
                cat_obj = mapa[sel]
                nuevo_estado = st.checkbox("Activa", value=cat_obj.activa)
                if st.form_submit_button("Actualizar estado"):
                    try:
                        with abrir_sesion() as session:
                            actualizar_categoria(
                                session,
                                categoria_id=cat_obj.id,
                                activa=nuevo_estado,
                            )
                        st.success("Estado de categoría actualizado.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))


def _render_tab_reglas() -> None:
    st.subheader("Reglas de clasificación automática")
    with abrir_sesion() as session:
        categorias_activas = listar_categorias(session, solo_activas=True)
        reglas = listar_reglas(session, solo_activas=False)

    if reglas:
        df_reglas = pd.DataFrame(
            [
                {
                    "ID": r.id,
                    "Prioridad": r.prioridad,
                    "Categoría": r.categoria.nombre if r.categoria else "—",
                    "Patrón": r.patron,
                    "Normalizado": r.patron_normalizado,
                    "Coincidencia": r.tipo_coincidencia.value,
                    "Dirección": r.direccion_movimiento.value,
                    "Activa": "Sí" if r.activa else "No",
                }
                for r in reglas
            ]
        )
        st.dataframe(df_reglas, use_container_width=True, hide_index=True)
    else:
        st.info("Aún no existen reglas de clasificación registradas.")

    col_new, col_edit = st.columns(2)
    with col_new:
        st.markdown("**Nueva regla**")
        if not categorias_activas:
            st.warning("Cree primero categorías activas en la pestaña Categorías.")
        else:
            mapa_cats = {c.nombre: c.id for c in categorias_activas}
            with st.form("form_crear_regla"):
                cat_nombre = st.selectbox("Categoría destino", list(mapa_cats.keys()))
                patron = st.text_input("Patrón o palabra clave*", placeholder="ESTACION_COMBUSTIBLE")
                tipo = st.selectbox("Tipo de coincidencia", list(TipoCoincidenciaRegla), format_func=lambda x: x.value)
                direccion = st.selectbox("Dirección aplicable", list(DireccionMovimiento), format_func=lambda x: x.value)
                prioridad = st.number_input("Prioridad (menor = más prioritaria)", min_value=1, max_value=1000, value=100)
                if st.form_submit_button("Crear regla", type="primary"):
                    try:
                        with abrir_sesion() as session:
                            crear_regla(
                                session,
                                categoria_id=mapa_cats[cat_nombre],
                                patron=patron,
                                tipo_coincidencia=tipo,
                                direccion_movimiento=direccion,
                                prioridad=int(prioridad),
                            )
                        st.success("Regla creada correctamente.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

    with col_edit:
        st.markdown("**Editar prioridad o estado de regla**")
        if reglas:
            mapa_reglas = {f"#{r.id} (P{r.prioridad}) · {r.patron}": r for r in reglas}
            with st.form("form_editar_regla"):
                sel = st.selectbox("Regla", list(mapa_reglas.keys()))
                regla_obj = mapa_reglas[sel]
                nueva_prioridad = st.number_input(
                    "Nueva prioridad",
                    min_value=1,
                    max_value=1000,
                    value=int(regla_obj.prioridad),
                )
                nueva_activa = st.checkbox("Regla activa", value=regla_obj.activa)
                if st.form_submit_button("Guardar cambios"):
                    try:
                        with abrir_sesion() as session:
                            actualizar_regla(
                                session,
                                regla_id=regla_obj.id,
                                prioridad=int(nueva_prioridad),
                                activa=nueva_activa,
                            )
                        st.success("Regla actualizada.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))


def _render_tab_probador() -> None:
    st.subheader("Probador instantáneo de reglas")
    with st.form("form_probador_reglas"):
        concepto = st.text_input(
            "Concepto bancario de prueba",
            value="RCBO. ESTACION_COMBUSTIBLE_DEMO_SUR",
        )
        flujo = st.selectbox("Tipo de flujo", list(TipoFlujo), index=1, format_func=lambda x: x.value)
        if st.form_submit_button("Probar clasificación"):
            with abrir_sesion() as session:
                resultado = probar_reglas_sobre_concepto(
                    session,
                    concepto=concepto,
                    tipo_flujo=flujo,
                )
            st.write(f"**Estado:** {etiqueta_estado_clasificacion(resultado.estado)}")
            st.write(f"**Categoría:** {resultado.categoria_nombre or '—'}")
            st.write(f"**Regla aplicada ID:** {resultado.regla_aplicada_id or '—'}")
            if resultado.reglas_coincidentes_ids:
                st.write(f"**Reglas coincidentes IDs:** {list(resultado.reglas_coincidentes_ids)}")
            if resultado.motivo:
                st.info(resultado.motivo)


def main() -> None:
    st.set_page_config(page_title="Categorías y Reglas — V2", layout="wide")
    st.title("3 · Gestión de Categorías y Reglas de Clasificación")

    if not asegurar_conexion_bd():
        return

    tab_cats, tab_reglas, tab_test = st.tabs(
        ["Categorías", "Reglas de clasificación", "Probador de reglas"]
    )
    with tab_cats:
        _render_tab_categorias()
    with tab_reglas:
        _render_tab_reglas()
    with tab_test:
        _render_tab_probador()


if __name__ == "__main__":
    main()
