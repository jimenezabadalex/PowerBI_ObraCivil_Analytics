"""Modelos ORM de estimaciones fiscales orientativas.

Todas las estimaciones quedan etiquetadas explícitamente como tales
(`es_estimacion = TRUE`) y nunca sustituyen declaraciones tributarias oficiales.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from obra_civil.db.base import Base
from obra_civil.db.models.common import (
    ID_TYPE,
    MONEDA_TYPE,
    MYSQL_TABLE_ARGS,
    TimestampMixin,
)
from obra_civil.db.models.enums import EstadoEstimacionFiscal, PeriodoFiscal

if TYPE_CHECKING:
    from obra_civil.db.models.tesoreria import MovimientoBancario


class EstimacionFiscal(TimestampMixin, Base):
    """Estimación tributaria interna por ejercicio, periodo y modelo orientativo."""

    __tablename__ = "estimaciones_fiscales"
    __table_args__ = (
        CheckConstraint("es_estimacion = 1", name="siempre_es_estimacion"),
        CheckConstraint("ejercicio >= 2000 AND ejercicio <= 2100", name="ejercicio_valido"),
        Index("ix_estimaciones_fiscales_ejercicio_periodo", "ejercicio", "periodo", "modelo_fiscal"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    ejercicio: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    periodo: Mapped[PeriodoFiscal] = mapped_column(
        Enum(PeriodoFiscal, native_enum=True, validate_strings=True),
        nullable=False,
    )
    modelo_fiscal: Mapped[str] = mapped_column(String(32), nullable=False)
    es_estimacion: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="1"
    )
    base_calculo_estimada: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    cuota_estimada: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    supuestos_calculo: Mapped[str] = mapped_column(Text, nullable=False)
    estado: Mapped[EstadoEstimacionFiscal] = mapped_column(
        Enum(EstadoEstimacionFiscal, native_enum=True, validate_strings=True),
        nullable=False,
        default=EstadoEstimacionFiscal.ESTIMACION_BORRADOR,
    )

    movimientos_asociados: Mapped[list[EstimacionFiscalMovimiento]] = relationship(
        back_populates="estimacion",
        cascade="all, delete-orphan",
    )


class EstimacionFiscalMovimiento(TimestampMixin, Base):
    """Vincula pagos o devoluciones fiscales reales con el periodo fiscal estimado."""

    __tablename__ = "estimacion_fiscal_movimientos"
    __table_args__ = (
        UniqueConstraint("estimacion_id", "movimiento_id", name="uq_estimacion_movimiento"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    estimacion_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("estimaciones_fiscales.id", ondelete="CASCADE"),
        nullable=False,
    )
    movimiento_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("movimientos_bancarios.id", ondelete="RESTRICT"),
        nullable=False,
    )
    importe_asignado: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    notas: Mapped[str | None] = mapped_column(Text, nullable=True)

    estimacion: Mapped[EstimacionFiscal] = relationship(back_populates="movimientos_asociados")
    movimiento: Mapped[MovimientoBancario] = relationship(back_populates="estimaciones_fiscales")
