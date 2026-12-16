"""Tipos SQL compartidos, constantes MySQL y mixins de auditoría temporal."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DECIMAL, BigInteger, DateTime, Integer, func
from sqlalchemy.dialects.mysql import BIGINT as MYSQL_BIGINT
from sqlalchemy.dialects.mysql import INTEGER as MYSQL_INTEGER
from sqlalchemy.orm import Mapped, mapped_column


def ahora_utc_naive() -> datetime:
    """Devuelve la marca temporal UTC sin tzinfo para columnas DATETIME de MySQL."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Claves primarias y foráneas: BIGINT UNSIGNED en MySQL 8.0, INTEGER en SQLite
# para garantizar autoincremento en pruebas unitarias en memoria.
ID_TYPE = (
    BigInteger()
    .with_variant(MYSQL_BIGINT(unsigned=True), "mysql")
    .with_variant(Integer(), "sqlite")
)

UINT_TYPE = Integer().with_variant(MYSQL_INTEGER(unsigned=True), "mysql")

# Tipos numéricos exactos obligatorios para valores monetarios y financieros.
MONEDA_TYPE = DECIMAL(14, 2)
TASA_INTERES_TYPE = DECIMAL(6, 4)
PORCENTAJE_TYPE = DECIMAL(5, 2)

MYSQL_TABLE_ARGS: dict[str, str] = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
}


class TimestampMixin:
    """Añade marcas temporales de creación y última modificación."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=ahora_utc_naive,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=ahora_utc_naive,
        onupdate=ahora_utc_naive,
        server_default=func.now(),
    )
