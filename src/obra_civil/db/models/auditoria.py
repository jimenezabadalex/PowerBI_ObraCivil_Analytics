"""Modelo ORM de auditoría inmutable para trazabilidad operativa."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Enum, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from obra_civil.db.base import Base
from obra_civil.db.models.common import ID_TYPE, MYSQL_TABLE_ARGS, ahora_utc_naive
from obra_civil.db.models.enums import OrigenAuditoria


class AuditoriaEvento(Base):
    """Registro de eventos relevantes (importaciones, reglas y revisiones manuales)."""

    __tablename__ = "auditoria_eventos"
    __table_args__ = (
        Index("ix_auditoria_entidad_fecha", "entidad", "entidad_id", "created_at"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    entidad: Mapped[str] = mapped_column(String(64), nullable=False)
    entidad_id: Mapped[int | None] = mapped_column(ID_TYPE, nullable=True)
    accion: Mapped[str] = mapped_column(String(64), nullable=False)
    detalle_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    origen: Mapped[OrigenAuditoria] = mapped_column(
        Enum(OrigenAuditoria, native_enum=True, validate_strings=True),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=ahora_utc_naive,
        server_default=func.now(),
    )
