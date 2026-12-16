"""Punto de entrada base de la aplicación Streamlit V2 (Fase 0).

Esta interfaz no contiene lógica de negocio ni consultas SQL directas;
delegará todas las operaciones a `obra_civil.services`.
"""

from __future__ import annotations

import streamlit as st

from obra_civil import __version__
from obra_civil.config.settings import obtener_configuracion


def main() -> None:
    """Renderiza la portada inicial de comprobación de entorno (Fase 0)."""
    st.set_page_config(
        page_title="Gestión Financiera Obra Civil — V2",
        layout="wide",
    )

    config = obtener_configuracion()

    st.title("Gestión y Analítica Financiera — V2")
    st.caption(f"Versión {__version__} · Entorno activo: `{config.app_env}`")

    st.info(
        "Fase 0 (Preparación) activa. La aplicación está lista para incorporar "
        "los módulos incrementales en las siguientes fases aprobadas."
    )

    st.subheader("Módulos planificados de la V2")
    st.markdown(
        """
        - Importación incremental de movimientos bancarios (CSV/Excel) con detección de duplicados y discontinuidades.
        - Clasificación automática por reglas priorizadas y cola de revisión manual.
        - Gestión de categorías, reglas y contrapartes/clientes.
        - Facturación emitida y conciliación bancaria.
        - Control de préstamos (separando amortización de capital e intereses) y subvenciones.
        - Estimaciones fiscales diferenciadas de declaraciones oficiales.
        - Vistas analíticas estables para integración con Power BI.
        """
    )


if __name__ == "__main__":
    main()
