"""Pruebas unitarias base de configuración, seguridad de credenciales y entorno V2."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from obra_civil import __version__
from obra_civil.config.settings import DatabaseConfig, obtener_configuracion
from obra_civil.db.base import Base


def test_version_paquete_v2() -> None:
    assert __version__.startswith("2.")


def test_configuracion_por_defecto_sin_env() -> None:
    config = obtener_configuracion(cargar_dotenv=False, environ={})

    assert config.app_env == "development"
    assert config.log_level == "INFO"
    assert config.database.host == "127.0.0.1"
    assert config.database.port == 3306
    assert config.database.name == "obra_civil_dev"
    assert config.database.echo is False


def test_configuracion_personalizada_y_url_mysql() -> None:
    env = {
        "APP_ENV": "test",
        "LOG_LEVEL": "debug",
        "DB_HOST": "localhost",
        "DB_PORT": "3307",
        "DB_NAME": "obra_civil_test",
        "DB_USER": "dev_tester",
        "DB_PASSWORD": "clave#super!secreta",
        "DB_ECHO": "true",
        "SYNTHETIC_DATA_DIR": "data/synthetic",
    }

    config = obtener_configuracion(cargar_dotenv=False, environ=env)
    url = config.database.construir_url()

    assert config.app_env == "test"
    assert config.log_level == "DEBUG"
    assert config.database.echo is True
    assert url.drivername == "mysql+pymysql"
    assert url.host == "localhost"
    assert url.port == 3307
    assert url.database == "obra_civil_test"
    assert url.username == "dev_tester"
    assert url.password == "clave#super!secreta"
    assert url.query["charset"] == "utf8mb4"


def test_repr_database_config_oculta_contrasena() -> None:
    db_config = DatabaseConfig(
        host="127.0.0.1",
        port=3306,
        name="obra_civil_dev",
        user="dev_user",
        password="secreto_muy_confidencial",
    )

    representacion = repr(db_config)
    assert "secreto_muy_confidencial" not in representacion
    assert "password='***'" in representacion


def test_app_env_invalido_lanza_error() -> None:
    with pytest.raises(ValueError, match="APP_ENV inválido"):
        obtener_configuracion(cargar_dotenv=False, environ={"APP_ENV": "staging"})


@pytest.mark.parametrize("puerto_invalido", ["abc", "0", "70000"])
def test_puerto_invalido_lanza_error(puerto_invalido: str) -> None:
    with pytest.raises(ValueError, match="DB_PORT"):
        obtener_configuracion(
            cargar_dotenv=False,
            environ={"DB_PORT": puerto_invalido},
        )


def test_url_sin_usuario_lanza_error() -> None:
    config = obtener_configuracion(cargar_dotenv=False, environ={})
    with pytest.raises(ValueError, match="DB_USER"):
        config.database.construir_url()


def test_base_orm_tiene_convenciones_de_nombres() -> None:
    convenciones = Base.metadata.naming_convention
    assert set(convenciones.keys()) >= {"pk", "fk", "uq", "ix", "ck"}


def test_dataset_sintetico_demo_existe_y_es_valido() -> None:
    config = obtener_configuracion(cargar_dotenv=False, environ={})
    ruta_csv: Path = config.synthetic_data_dir / "movimientos_sinteticos_demo.csv"

    assert ruta_csv.exists()

    df = pd.read_csv(ruta_csv, sep=";", encoding="utf-8")
    columnas_esperadas = {
        "Fecha de la operación",
        "Fecha valor",
        "Concepto",
        "Importe",
        "Saldo",
        "Nro. Apunte",
    }
    assert columnas_esperadas.issubset(set(df.columns))
    assert len(df) == 10
    assert df["Nro. Apunte"].str.startswith("SIM-").all()
