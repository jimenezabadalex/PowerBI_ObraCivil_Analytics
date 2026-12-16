"""Modelos ORM de facturación emitida y conciliación con cobros bancarios.

Separa explícitamente la facturación devengada (facturas emitidas) de los
cobros efectivos recibidos en tesorería (movimientos bancarios).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    Index,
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
    PORCENTAJE_TYPE,
    TimestampMixin,
)
from obra_civil.db.models.enums import EstadoFactura, LineaNegocio

if TYPE_CHECKING:
    from obra_civil.db.models.tesoreria import Contraparte, MovimientoBancario


class FacturaEmitida(TimestampMixin, Base):
    """Factura emitida a clientes (devengo económico, independiente de la fecha de cobro)."""

    __tablename__ = "facturas_emitidas"
    __table_args__ = (
        CheckConstraint("base_imponible >= 0", name="base_imponible_no_negativa"),
        CheckConstraint("total_factura >= 0", name="total_factura_no_negativo"),
        Index("ix_facturas_emitidas_cliente_fecha", "contraparte_id", "fecha_emision"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    numero_factura: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    contraparte_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("contrapartes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    fecha_emision: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_vencimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    linea_negocio: Mapped[LineaNegocio] = mapped_column(
        Enum(LineaNegocio, native_enum=True, validate_strings=True),
        nullable=False,
        default=LineaNegocio.OBRA_CIVIL,
    )
    base_imponible: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    iva_porcentaje: Mapped[Decimal] = mapped_column(
        PORCENTAJE_TYPE, nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    iva_importe: Mapped[Decimal] = mapped_column(
        MONEDA_TYPE, nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    retencion_porcentaje: Mapped[Decimal] = mapped_column(
        PORCENTAJE_TYPE, nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    retencion_importe: Mapped[Decimal] = mapped_column(
        MONEDA_TYPE, nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    total_factura: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    estado: Mapped[EstadoFactura] = mapped_column(
        Enum(EstadoFactura, native_enum=True, validate_strings=True),
        nullable=False,
        default=EstadoFactura.EMITIDA,
    )
    notas: Mapped[str | None] = mapped_column(Text, nullable=True)

    cliente: Mapped[Contraparte] = relationship(back_populates="facturas_emitidas")
    conciliaciones: Mapped[list[ConciliacionFactura]] = relationship(
        back_populates="factura",
        cascade="all, delete-orphan",
    )


class ConciliacionFactura(TimestampMixin, Base):
    """Relación N:M entre facturas emitidas y cobros bancarios (soporta cobros parciales o agrupados)."""

    __tablename__ = "conciliaciones_facturas"
    __table_args__ = (
        CheckConstraint("importe_aplicado > 0", name="importe_aplicado_positivo"),
        UniqueConstraint("factura_id", "movimiento_id", name="uq_conciliacion_factura_movimiento"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    factura_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("facturas_emitidas.id", ondelete="CASCADE"),
        nullable=False,
    )
    movimiento_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("movimientos_bancarios.id", ondelete="RESTRICT"),
        nullable=False,
    )
    importe_aplicado: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    fecha_conciliacion: Mapped[date] = mapped_column(Date, nullable=False)
    notas: Mapped[str | None] = mapped_column(Text, nullable=True)

    factura: Mapped[FacturaEmitida] = relationship(back_populates="conciliaciones")
    movimiento: Mapped[MovimientoBancario] = relationship(back_populates="conciliaciones_facturas")
