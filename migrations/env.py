"""Entorno de migraciones Alembic para la arquitectura V2.

Resuelve la cadena de conexión exclusivamente desde variables de entorno
a través de `obra_civil.config.settings`.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from obra_civil.config.settings import obtener_configuracion
from obra_civil.db import models as _models  # noqa: F401 - registra todas las tablas en Base.metadata
from obra_civil.db.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _obtener_url_bd(*, permitir_offline_sin_credenciales: bool = False) -> str:
    """Obtiene la URL de conexión MySQL desde la configuración validada."""
    app_config = obtener_configuracion()
    if permitir_offline_sin_credenciales and not app_config.database.user:
        return "mysql+pymysql://"
    return app_config.database.construir_url().render_as_string(hide_password=False)


def run_migrations_offline() -> None:
    """Ejecuta migraciones en modo offline (generación de script SQL)."""
    url = _obtener_url_bd(permitir_offline_sin_credenciales=True)
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Ejecuta migraciones directamente contra la base de datos configurada."""
    seccion = config.get_section(config.config_ini_section, {})
    seccion["sqlalchemy.url"] = _obtener_url_bd()

    connectable = engine_from_config(
        seccion,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
