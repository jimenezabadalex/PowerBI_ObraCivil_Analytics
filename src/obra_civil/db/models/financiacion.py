"""Modelos ORM de préstamos y subvenciones.

Separa explícitamente:
- En préstamos: cuota total vs. capital amortizado, intereses y comisiones.
- En subvenciones: importe concedido vs. cobros efectivos recibidos en banco.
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
    Integer,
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
    TASA_INTERES_TYPE,
    TimestampMixin,
)
from obra_civil.db.models.enums import (
    EstadoCuotaPrestamo,
    EstadoPrestamo,
    EstadoSubvencion,
)

if TYPE_CHECKING:
    from obra_civil.db.models.tesoreria import Contraparte, MovimientoBancario


class Prestamo(TimestampMixin, Base):
    """Contrato de préstamo o financiación de maquinaria/activos."""

    __tablename__ = "prestamos"
    __table_args__ = (
        CheckConstraint("capital_inicial > 0", name="capital_inicial_positivo"),
        CheckConstraint("num_cuotas > 0", name="num_cuotas_positivo"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    nombre: Mapped[str] = mapped_column(String(180), nullable=False)
    contraparte_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("contrapartes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    activo_financiado: Mapped[str | None] = mapped_column(String(180), nullable=True)
    fecha_inicio: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_fin: Mapped[date | None] = mapped_column(Date, nullable=True)
    capital_inicial: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    tipo_interes_anual: Mapped[Decimal] = mapped_column(
        TASA_INTERES_TYPE, nullable=False, default=Decimal("0.0000"), server_default="0.0000"
    )
    num_cuotas: Mapped[int] = mapped_column(Integer, nullable=False)
    estado: Mapped[EstadoPrestamo] = mapped_column(
        Enum(EstadoPrestamo, native_enum=True, validate_strings=True),
        nullable=False,
        default=EstadoPrestamo.ACTIVO,
    )
    notas: Mapped[str | None] = mapped_column(Text, nullable=True)

    entidad_financiera: Mapped[Contraparte] = relationship(back_populates="prestamos")
    cuotas: Mapped[list[PrestamoCuota]] = relationship(
        back_populates="prestamo",
        cascade="all, delete-orphan",
    )


class PrestamoCuota(TimestampMixin, Base):
    """Cuota individual de un préstamo desglosando amortización de capital e intereses."""

    __tablename__ = "prestamo_cuotas"
    __table_args__ = (
        UniqueConstraint("prestamo_id", "numero_cuota", name="uq_prestamo_numero_cuota"),
        CheckConstraint("numero_cuota > 0", name="numero_cuota_positivo"),
        CheckConstraint("cuota_total > 0", name="cuota_total_positiva"),
        CheckConstraint("capital_amortizado >= 0", name="capital_amortizado_no_negativo"),
        CheckConstraint("intereses >= 0", name="intereses_no_negativos"),
        CheckConstraint("comisiones >= 0", name="comisiones_no_negativas"),
        # Garantiza la identidad financiera: cuota = capital + intereses + comisiones
        # (ROUND(..., 2) evita falsos negativos por aritmética float interna de SQLite en pruebas).
        CheckConstraint(
            "ROUND(cuota_total, 2) = ROUND(capital_amortizado + intereses + comisiones, 2)",
            name="cuota_igual_desglose",
        ),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    prestamo_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("prestamos.id", ondelete="CASCADE"),
        nullable=False,
    )
    numero_cuota: Mapped[int] = mapped_column(Integer, nullable=False)
    fecha_vencimiento: Mapped[date] = mapped_column(Date, nullable=False)
    cuota_total: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    capital_amortizado: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    intereses: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    comisiones: Mapped[Decimal] = mapped_column(
        MONEDA_TYPE, nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    capital_pendiente_tras_cuota: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    movimiento_id: Mapped[int | None] = mapped_column(
        ID_TYPE,
        ForeignKey("movimientos_bancarios.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )
    estado: Mapped[EstadoCuotaPrestamo] = mapped_column(
        Enum(EstadoCuotaPrestamo, native_enum=True, validate_strings=True),
        nullable=False,
        default=EstadoCuotaPrestamo.PENDIENTE,
    )

    prestamo: Mapped[Prestamo] = relationship(back_populates="cuotas")
    movimiento: Mapped[MovimientoBancario | None] = relationship(back_populates="cuota_prestamo")


class Subvencion(TimestampMixin, Base):
    """Expediente de subvención (registro de solicitud y concesión, separado del cobro)."""

    __tablename__ = "subvenciones"
    __table_args__ = (
        CheckConstraint(
            "importe_solicitado IS NULL OR importe_solicitado >= 0",
            name="importe_solicitado_no_negativo",
        ),
        CheckConstraint(
            "importe_concedido IS NULL OR importe_concedido >= 0",
            name="importe_concedido_no_negativo",
        ),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    nombre: Mapped[str] = mapped_column(String(180), nullable=False)
    contraparte_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("contrapartes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    fecha_solicitud: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_concesion: Mapped[date | None] = mapped_column(Date, nullable=True)
    importe_solicitado: Mapped[Decimal | None] = mapped_column(MONEDA_TYPE, nullable=True)
    importe_concedido: Mapped[Decimal | None] = mapped_column(MONEDA_TYPE, nullable=True)
    estado: Mapped[EstadoSubvencion] = mapped_column(
        Enum(EstadoSubvencion, native_enum=True, validate_strings=True),
        nullable=False,
        default=EstadoSubvencion.SOLICITADA,
    )
    condiciones: Mapped[str | None] = mapped_column(Text, nullable=True)

    organismo: Mapped[Contraparte] = relationship(back_populates="subvenciones")
    cobros: Mapped[list[SubvencionCobro]] = relationship(
        back_populates="subvencion",
        cascade="all, delete-orphan",
    )


class SubvencionCobro(TimestampMixin, Base):
    """Cobro efectivo de una subvención vinculado a su movimiento bancario real."""

    __tablename__ = "subvencion_cobros"
    __table_args__ = (
        CheckConstraint("importe_cobrado > 0", name="importe_cobrado_positivo"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    subvencion_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("subvenciones.id", ondelete="CASCADE"),
        nullable=False,
    )
    movimiento_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("movimientos_bancarios.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    importe_cobrado: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    fecha_cobro: Mapped[date] = mapped_column(Date, nullable=False)
    notas: Mapped[str | None] = mapped_column(Text, nullable=True)

    subvencion: Mapped[Subvencion] = relationship(back_populates="cobros")
    movimiento: Mapped[MovimientoBancario] = relationship(back_populates="cobro_subvencion")
