"""Pruebas de integración controladas contra MySQL 8.0 de desarrollo.

No se ejecutan por defecto para evitar conexiones accidentales. Para ejecutarlas
contra la base de datos de desarrollo vacía configurada en `.env`:
    $env:RUN_MYSQL_INTEGRATION_TESTS="1"; .venv\\Scripts\\python.exe -m pytest tests/integration
"""

from __future__ import annotations

import os

import pytest

from obra_civil.config.settings import obtener_configuracion
from obra_civil.db.session import crear_motor, probar_conexion

EJECUTAR_MYSQL = os.environ.get("RUN_MYSQL_INTEGRATION_TESTS") == "1"


@pytest.mark.skipif(
    not EJECUTAR_MYSQL,
    reason="Prueba MySQL desactivada por defecto (definir RUN_MYSQL_INTEGRATION_TESTS=1).",
)
def test_conexion_mysql_desarrollo() -> None:
    config = obtener_configuracion()
    assert config.app_env in {"development", "test"}, (
        "Prohibido ejecutar pruebas de integración contra APP_ENV=production."
    )

    engine = crear_motor(config.database)
    try:
        assert probar_conexion(engine) is True
    finally:
        engine.dispose()
