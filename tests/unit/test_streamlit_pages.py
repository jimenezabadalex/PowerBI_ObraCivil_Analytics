"""Pruebas automatizadas de las páginas Streamlit (AppTest) y separación de capas."""

from __future__ import annotations

import ast
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from streamlit.testing.v1 import AppTest

from obra_civil.db import models  # noqa: F401
from obra_civil.db.base import Base
from obra_civil.db.models import LineaNegocio, TipoContraparte
from obra_civil.services.billing_service import crear_contraparte, crear_factura_emitida
from obra_civil.services.catalog_service import (
    crear_cuenta_bancaria,
    inicializar_categorias_base,
)
from obra_civil.services.import_service import (
    confirmar_importacion,
    previsualizar_importacion,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = PROJECT_ROOT / "app"
CSV_SINTETICO = PROJECT_ROOT / "data" / "synthetic" / "movimientos_sinteticos_demo.csv"


def test_arquitectura_paginas_streamlit_no_importan_sql_directo() -> None:
    """Verifica separación estricta: `app/Home.py` y `app/pages/*` no importan SQLAlchemy."""
    archivos_ui = [APP_DIR / "Home.py", *sorted((APP_DIR / "pages").glob("*.py"))]
    assert len(archivos_ui) == 5

    for archivo in archivos_ui:
        arbol = ast.parse(archivo.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    assert not alias.name.startswith("sqlalchemy"), f"SQL directo en {archivo}"
            elif isinstance(nodo, ast.ImportFrom) and nodo.module:
                assert not nodo.module.startswith("sqlalchemy"), f"SQL directo en {archivo}"
                assert nodo.module != "obra_civil.db.session", f"Acceso directo a sesión en {archivo}"


def test_home_muestra_aviso_controlado_sin_conexion_bd(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("OBRA_CIVIL_TEST_DB_URL", raising=False)
    monkeypatch.setenv("DB_USER", "")

    at = AppTest.from_file(str(APP_DIR / "Home.py"), default_timeout=15)
    at.run()

    assert not at.exception
    assert len(at.warning) >= 1


@pytest.mark.parametrize(
    "ruta_pagina",
    [
        APP_DIR / "Home.py",
        APP_DIR / "pages" / "1_Importacion_Bancaria.py",
        APP_DIR / "pages" / "2_Revision_Clasificacion.py",
        APP_DIR / "pages" / "3_Categorias_y_Reglas.py",
        APP_DIR / "pages" / "4_Clientes_y_Facturacion.py",
    ],
)
def test_paginas_streamlit_renderizan_sin_errores_con_datos_sinteticos(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ruta_pagina: Path,
) -> None:
    db_file = tmp_path / "streamlit_test.sqlite"
    url_sqlite = f"sqlite:///{db_file.as_posix()}"

    engine = create_engine(url_sqlite, future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with factory() as session:
        inicializar_categorias_base(session)
        cuenta = crear_cuenta_bancaria(
            session,
            codigo="CTA_UI_DEMO",
            nombre="Cuenta UI Sintética",
            entidad="BANCO_DEMO",
        )
        vista = previsualizar_importacion(session, cuenta_id=cuenta.id, fuente=CSV_SINTETICO)
        confirmar_importacion(session, vista)
        cliente = crear_contraparte(
            session,
            nombre="CLIENTE_FICTICIO_UI",
            tipo_contraparte=TipoContraparte.CLIENTE,
        )
        crear_factura_emitida(
            session,
            numero_factura="F-UI-0001",
            contraparte_id=cliente.id,
            fecha_emision=date(2026, 1, 2),
            linea_negocio=LineaNegocio.OBRA_CIVIL,
            base_imponible=Decimal("1000.00"),
            iva_porcentaje=Decimal("21.00"),
        )
    engine.dispose()

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("OBRA_CIVIL_TEST_DB_URL", url_sqlite)

    at = AppTest.from_file(str(ruta_pagina), default_timeout=20)
    at.run()

    assert not at.exception, f"Excepción inesperada en {ruta_pagina.name}: {at.exception}"
    assert len(at.title) >= 1
