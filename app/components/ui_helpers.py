"""Utilidades visuales reutilizables para la interfaz Streamlit V2."""

from __future__ import annotations

from decimal import Decimal

import streamlit as st

from components.db_context import verificar_bd_disponible
from obra_civil.db.models.enums import EstadoClasificacion


def formatear_euros(valor: Decimal | None) -> str:
    """Formatea un importe Decimal al formato monetario español (p. ej. 4.850,00 €)."""
    if valor is None:
        return "—"
    texto = f"{valor:,.2f}"
    texto = texto.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{texto} €"


def etiqueta_estado_clasificacion(estado: EstadoClasificacion) -> str:
    """Devuelve una etiqueta legible para el estado de clasificación."""
    mapa = {
        EstadoClasificacion.AUTO: "Automático",
        EstadoClasificacion.AMBIGUO: "Ambiguo (revisar)",
        EstadoClasificacion.SIN_CLASIFICAR: "Sin clasificar",
        EstadoClasificacion.REVISADO_MANUAL: "Revisado manual",
    }
    return mapa.get(estado, estado.value)


def asegurar_conexion_bd() -> bool:
    """Muestra diagnóstico claro si la BD no está disponible y detiene el renderizado."""
    ok, error = verificar_bd_disponible()
    if not ok:
        st.warning(error or "Base de datos no disponible.")
        st.info(
            "Pasos recomendados en desarrollo local:\n"
            "1. Inicie el servicio `MySQL80`.\n"
            "2. Cree una base de datos vacía de desarrollo (ej. `obra_civil_dev`).\n"
            "3. Copie `.env.example` a `.env` con las credenciales locales.\n"
            "4. Ejecute `.venv\\Scripts\\python.exe -m alembic upgrade head`."
        )
        return False
    return True
