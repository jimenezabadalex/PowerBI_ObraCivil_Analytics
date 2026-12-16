"""Gestión de motores y sesiones SQLAlchemy para MySQL."""

from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from obra_civil.config.settings import DatabaseConfig


def crear_motor(db_config: DatabaseConfig) -> Engine:
    """Crea un motor SQLAlchemy configurado para conexiones estables con MySQL."""
    return create_engine(
        db_config.construir_url(),
        echo=db_config.echo,
        pool_pre_ping=True,
        future=True,
    )


def crear_sesion_factory(engine: Engine) -> sessionmaker[Session]:
    """Devuelve una factoría de sesiones con control explícito de transacciones."""
    return sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        future=True,
    )


def probar_conexion(engine: Engine) -> bool:
    """Ejecuta una comprobación mínima de conectividad sin leer datos de negocio."""
    with engine.connect() as conexion:
        resultado = conexion.execute(text("SELECT 1")).scalar()
        return resultado == 1
