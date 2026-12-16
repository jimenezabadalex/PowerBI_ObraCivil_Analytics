"""Gestión de conexiones y sesiones SQLAlchemy para la interfaz Streamlit.

Nunca expone credenciales en pantalla ni ejecuta lógica de negocio.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

import streamlit as st
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from obra_civil.config.settings import obtener_configuracion
from obra_civil.db.session import crear_motor, crear_sesion_factory, probar_conexion


@st.cache_resource(show_spinner=False)
def _crear_motor_cacheado(clave_entorno: str) -> Engine:
    """Crea y cachea un motor SQLAlchemy por configuración de entorno."""
    if clave_entorno.startswith("TEST_URL::"):
        url_prueba = clave_entorno.removeprefix("TEST_URL::")
        return create_engine(url_prueba, future=True)

    config = obtener_configuracion()
    return crear_motor(config.database)


def _resolver_clave_motor() -> str:
    app_env = os.environ.get("APP_ENV", "").strip().lower()
    test_db_url = os.environ.get("OBRA_CIVIL_TEST_DB_URL", "").strip()
    if app_env == "test" and test_db_url:
        return f"TEST_URL::{test_db_url}"

    config = obtener_configuracion()
    return (
        f"{config.app_env}:{config.database.host}:{config.database.port}:"
        f"{config.database.name}:{config.database.user}"
    )


def obtener_motor_activo() -> Engine:
    """Devuelve el motor SQLAlchemy configurado para el entorno actual."""
    clave = _resolver_clave_motor()
    return _crear_motor_cacheado(clave)


def obtener_session_factory() -> sessionmaker[Session]:
    """Devuelve la factoría de sesiones asociada al motor activo."""
    return crear_sesion_factory(obtener_motor_activo())


@contextmanager
def abrir_sesion() -> Iterator[Session]:
    """Abre y cierra una sesión SQLAlchemy de forma segura para una operación UI."""
    factory = obtener_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


def verificar_bd_disponible() -> tuple[bool, str | None]:
    """Comprueba conectividad básica (`SELECT 1`) devolviendo diagnóstico seguro."""
    try:
        engine = obtener_motor_activo()
        if probar_conexion(engine):
            return True, None
        return False, "La comprobación de conexión con la base de datos no devolvió respuesta válida."
    except ValueError as exc:
        return False, f"Configuración de entorno incompleta o inválida: {exc}"
    except SQLAlchemyError as exc:
        tipo_error = type(exc).__name__
        return (
            False,
            f"No se pudo conectar con la base de datos ({tipo_error}). "
            "Verifique que el servicio MySQL esté iniciado, el archivo `.env` exista "
            "y las migraciones Alembic (`alembic upgrade head`) estén aplicadas.",
        )
