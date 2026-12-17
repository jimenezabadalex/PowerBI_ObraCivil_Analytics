"""Portada principal de la aplicación Streamlit V2.

Solo contiene lógica de presentación y delega todas las operaciones en
`obra_civil.services`.
"""

from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import streamlit as st

from components.db_context import abrir_sesion
from components.ui_helpers import asegurar_conexion_bd
from obra_civil import __version__
from obra_civil.config.settings import obtener_configuracion
from obra_civil.services.catalog_service import (
    crear_cuenta_bancaria,
    inicializar_categorias_base,
    obtener_resumen_sistema,
)


def main() -> None:
    st.set_page_config(
        page_title="Gestión Financiera Obra Civil — V2",
        layout="wide",
    )

    config = obtener_configuracion()

    st.title("Gestión y Analítica Financiera — V2")
    st.caption(f"Versión {__version__} · Entorno activo: `{config.app_env}`")

    if not asegurar_conexion_bd():
        return

    with abrir_sesion() as session:
        resumen = obtener_resumen_sistema(session)

    st.success("Conexión con la base de datos verificada correctamente.")

    col1, col2, col3, col4, col5, col6 = st.columns(6)
    col1.metric("Cuentas activas", resumen.cuentas_activas)
    col2.metric("Categorías activas", resumen.categorias_activas)
    col3.metric("Reglas activas", resumen.reglas_activas)
    col4.metric("Lotes confirmados", resumen.lotes_confirmados)
    col5.metric("Movimientos", resumen.total_movimientos)
    col6.metric("Pendientes revisión", resumen.pendientes_revision)

    st.divider()

    if resumen.categorias_activas == 0:
        st.info("El catálogo de categorías está vacío. Puede cargar las categorías iniciales de la V2.")
        if st.button("Cargar categorías iniciales", type="primary"):
            with abrir_sesion() as session:
                resultado = inicializar_categorias_base(session)
            st.success(
                f"Catálogo inicializado: {resultado['insertadas']} categorías creadas, "
                f"{resultado['existentes']} ya existentes."
            )
            st.rerun()

    if resumen.cuentas_activas == 0:
        with st.expander("Crear primera cuenta bancaria", expanded=True):
            with st.form("form_primera_cuenta"):
                codigo = st.text_input("Código", value="CTA_PRINCIPAL")
                nombre = st.text_input("Nombre descriptivo", value="Cuenta Principal Desarrollo")
                entidad = st.text_input("Entidad financiera", value="BANCO_DEMO")
                iban = st.text_input("IBAN enmascarado (opcional)", value="ES00 **** **** 0000")
                enviado = st.form_submit_button("Crear cuenta")
                if enviado:
                    try:
                        with abrir_sesion() as session:
                            crear_cuenta_bancaria(
                                session,
                                codigo=codigo,
                                nombre=nombre,
                                entidad=entidad,
                                iban_enmascarado=iban or None,
                            )
                        st.success("Cuenta bancaria creada correctamente.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

    st.subheader("Módulos operativos disponibles")
    st.markdown(
        """
        - **1 · Importación Bancaria:** carga incremental CSV/Excel con vista previa, control de duplicados y discontinuidades antes de confirmar.
        - **2 · Revisión y Clasificación:** bandeja de movimientos `Sin clasificar` y `Ambiguo` con asignación manual protegida y reclasificación automática segura.
        - **3 · Categorías y Reglas:** gestión del catálogo maestro, reglas priorizadas y probador interactivo de conceptos.
        - **4 · Clientes y Facturación:** maestro de contrapartes, facturación emitida (devengo) y conciliación bancaria (caja).
        - **5 · Préstamos y Subvenciones:** amortización de capital vs. intereses de préstamos y subvenciones concedidas vs. cobradas.
        - **6 · Estimaciones Fiscales:** estimaciones orientativas documentadas y asociación de pagos/devoluciones bancarias por periodo tributario.
        """
    )


if __name__ == "__main__":
    main()
