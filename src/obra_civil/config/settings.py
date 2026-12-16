"""Carga y validación de configuración mediante variables de entorno.

Toda credencial o parámetro dependiente del entorno se obtiene fuera
del código fuente (variables de entorno o archivo local `.env` ignorado
por Git), evitando exponer claves en el repositorio.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from dotenv import load_dotenv
from sqlalchemy.engine import URL

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENTORNOS_VALIDOS = frozenset({"development", "test", "production"})


@dataclass(frozen=True)
class DatabaseConfig:
    """Parámetros de conexión a MySQL sin exponer contraseñas en texto plano."""

    host: str
    port: int
    name: str
    user: str
    password: str
    echo: bool = False

    def construir_url(self) -> URL:
        """Construye una URL segura de SQLAlchemy para MySQL con PyMySQL."""
        if not self.host or not self.name or not self.user:
            raise ValueError(
                "La configuración de base de datos requiere DB_HOST, DB_NAME y DB_USER."
            )

        return URL.create(
            drivername="mysql+pymysql",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.name,
            query={"charset": "utf8mb4"},
        )

    def __repr__(self) -> str:
        # Oculta siempre la contraseña en logs, trazas y depuración.
        return (
            f"DatabaseConfig(host={self.host!r}, port={self.port!r}, "
            f"name={self.name!r}, user={self.user!r}, password='***', "
            f"echo={self.echo!r})"
        )


@dataclass(frozen=True)
class AppConfig:
    """Configuración global de la aplicación V2."""

    app_env: str
    log_level: str
    project_root: Path
    synthetic_data_dir: Path
    database: DatabaseConfig


def _parse_bool(valor: str | None, defecto: bool = False) -> bool:
    """Convierte valores textuales de entorno a booleano."""
    if valor is None:
        return defecto
    return valor.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


def _parse_port(valor: str | None, defecto: int = 3306) -> int:
    """Valida que el puerto de base de datos esté en un rango TCP válido."""
    if valor is None or not valor.strip():
        return defecto
    try:
        puerto = int(valor.strip())
    except ValueError as exc:
        raise ValueError(f"DB_PORT debe ser un entero válido, recibido: {valor!r}") from exc

    if not (1 <= puerto <= 65535):
        raise ValueError(f"DB_PORT fuera de rango válido (1-65535): {puerto}")
    return puerto


def obtener_configuracion(
    env_file: Path | None = None,
    *,
    cargar_dotenv: bool = True,
    environ: Mapping[str, str] | None = None,
) -> AppConfig:
    """Construye la configuración validada desde el entorno.

    Parámetros:
        env_file: Ruta opcional a un archivo `.env`. Por defecto usa
            `PROJECT_ROOT / ".env"` si existe.
        cargar_dotenv: Si es True y `environ` es None, carga el `.env` local
            sin sobrescribir variables ya definidas en el sistema.
        environ: Diccionario explícito de variables (útil en pruebas unitarias).
    """
    if environ is None:
        if cargar_dotenv:
            ruta_env = env_file if env_file is not None else PROJECT_ROOT / ".env"
            if ruta_env.exists():
                load_dotenv(dotenv_path=ruta_env, override=False)
        origen: Mapping[str, str] = os.environ
    else:
        origen = environ

    app_env = origen.get("APP_ENV", "development").strip().lower()
    if app_env not in ENTORNOS_VALIDOS:
        raise ValueError(
            f"APP_ENV inválido: {app_env!r}. Valores permitidos: {sorted(ENTORNOS_VALIDOS)}"
        )

    log_level = origen.get("LOG_LEVEL", "INFO").strip().upper()

    synthetic_rel = origen.get("SYNTHETIC_DATA_DIR", "data/synthetic").strip()
    synthetic_path = Path(synthetic_rel)
    if not synthetic_path.is_absolute():
        synthetic_path = PROJECT_ROOT / synthetic_path

    db_config = DatabaseConfig(
        host=origen.get("DB_HOST", "127.0.0.1").strip(),
        port=_parse_port(origen.get("DB_PORT"), defecto=3306),
        name=origen.get("DB_NAME", "obra_civil_dev").strip(),
        user=origen.get("DB_USER", "").strip(),
        password=origen.get("DB_PASSWORD", ""),
        echo=_parse_bool(origen.get("DB_ECHO"), defecto=False),
    )

    return AppConfig(
        app_env=app_env,
        log_level=log_level,
        project_root=PROJECT_ROOT,
        synthetic_data_dir=synthetic_path,
        database=db_config,
    )
