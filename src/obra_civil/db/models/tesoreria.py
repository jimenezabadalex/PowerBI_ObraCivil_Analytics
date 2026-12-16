"""Modelos ORM de tesorería, importación incremental, clasificación y contrapartes."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CHAR,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from obra_civil.db.base import Base
from obra_civil.db.models.common import (
    ID_TYPE,
    MONEDA_TYPE,
    MYSQL_TABLE_ARGS,
    UINT_TYPE,
    TimestampMixin,
    ahora_utc_naive,
)
from obra_civil.db.models.enums import (
    DireccionMovimiento,
    EstadoClasificacion,
    EstadoLoteImportacion,
    FormatoImportacion,
    NaturalezaCategoria,
    TipoCoincidenciaRegla,
    TipoContraparte,
    TipoFlujo,
)

if TYPE_CHECKING:
    from obra_civil.db.models.facturacion import ConciliacionFactura, FacturaEmitida
    from obra_civil.db.models.financiacion import (
        Prestamo,
        PrestamoCuota,
        Subvencion,
        SubvencionCobro,
    )
    from obra_civil.db.models.fiscalidad import EstimacionFiscalMovimiento


class CuentaBancaria(TimestampMixin, Base):
    """Cuenta bancaria corporativa que agrupa lotes y movimientos de tesorería."""

    __tablename__ = "cuentas_bancarias"
    __table_args__ = (MYSQL_TABLE_ARGS,)

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    entidad: Mapped[str] = mapped_column(String(120), nullable=False)
    iban_enmascarado: Mapped[str | None] = mapped_column(String(34), nullable=True)
    moneda: Mapped[str] = mapped_column(CHAR(3), nullable=False, default="EUR", server_default="EUR")
    activa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")

    lotes: Mapped[list[LoteImportacion]] = relationship(back_populates="cuenta")
    movimientos: Mapped[list[MovimientoBancario]] = relationship(back_populates="cuenta")


class LoteImportacion(Base):
    """Registro auditable de cada carga incremental de extracto bancario."""

    __tablename__ = "lotes_importacion"
    __table_args__ = (
        Index("ix_lotes_importacion_cuenta_fecha", "cuenta_id", "created_at"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    cuenta_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("cuentas_bancarias.id", ondelete="RESTRICT"),
        nullable=False,
    )
    nombre_archivo: Mapped[str] = mapped_column(String(255), nullable=False)
    hash_archivo: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    formato: Mapped[FormatoImportacion] = mapped_column(
        Enum(FormatoImportacion, native_enum=True, validate_strings=True),
        nullable=False,
    )
    estado: Mapped[EstadoLoteImportacion] = mapped_column(
        Enum(EstadoLoteImportacion, native_enum=True, validate_strings=True),
        nullable=False,
        default=EstadoLoteImportacion.BORRADOR,
    )
    filas_totales: Mapped[int] = mapped_column(UINT_TYPE, nullable=False, default=0, server_default="0")
    filas_nuevas: Mapped[int] = mapped_column(UINT_TYPE, nullable=False, default=0, server_default="0")
    filas_duplicadas: Mapped[int] = mapped_column(UINT_TYPE, nullable=False, default=0, server_default="0")
    alertas_discontinuidad: Mapped[int] = mapped_column(
        UINT_TYPE, nullable=False, default=0, server_default="0"
    )
    fecha_min_movimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_max_movimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    observaciones: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=ahora_utc_naive,
        server_default=func.now(),
    )

    cuenta: Mapped[CuentaBancaria] = relationship(back_populates="lotes")
    movimientos: Mapped[list[MovimientoBancario]] = relationship(back_populates="lote")


class Categoria(TimestampMixin, Base):
    """Catálogo maestro de categorías analíticas y naturaleza financiera."""

    __tablename__ = "categorias"
    __table_args__ = (MYSQL_TABLE_ARGS,)

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    naturaleza: Mapped[NaturalezaCategoria] = mapped_column(
        Enum(NaturalezaCategoria, native_enum=True, validate_strings=True),
        nullable=False,
    )
    direccion_esperada: Mapped[DireccionMovimiento] = mapped_column(
        Enum(DireccionMovimiento, native_enum=True, validate_strings=True),
        nullable=False,
    )
    es_ingreso_operativo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    activa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)

    reglas: Mapped[list[ReglaClasificacion]] = relationship(back_populates="categoria")
    movimientos: Mapped[list[MovimientoBancario]] = relationship(back_populates="categoria")


class ReglaClasificacion(TimestampMixin, Base):
    """Regla priorizada de clasificación automática de movimientos bancarios."""

    __tablename__ = "reglas_clasificacion"
    __table_args__ = (
        Index("ix_reglas_clasificacion_activa_prioridad", "activa", "prioridad"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    categoria_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("categorias.id", ondelete="RESTRICT"),
        nullable=False,
    )
    patron: Mapped[str] = mapped_column(String(255), nullable=False)
    patron_normalizado: Mapped[str] = mapped_column(String(255), nullable=False)
    tipo_coincidencia: Mapped[TipoCoincidenciaRegla] = mapped_column(
        Enum(TipoCoincidenciaRegla, native_enum=True, validate_strings=True),
        nullable=False,
        default=TipoCoincidenciaRegla.CONTIENE,
    )
    direccion_movimiento: Mapped[DireccionMovimiento] = mapped_column(
        Enum(DireccionMovimiento, native_enum=True, validate_strings=True),
        nullable=False,
        default=DireccionMovimiento.AMBOS,
    )
    prioridad: Mapped[int] = mapped_column(Integer, nullable=False, default=100, server_default="100")
    activa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")

    categoria: Mapped[Categoria] = relationship(back_populates="reglas")
    movimientos: Mapped[list[MovimientoBancario]] = relationship(back_populates="regla_aplicada")


class Contraparte(TimestampMixin, Base):
    """Maestro unificado de clientes, proveedores, organismos y entidades financieras."""

    __tablename__ = "contrapartes"
    __table_args__ = (MYSQL_TABLE_ARGS,)

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(180), nullable=False)
    nombre_normalizado: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    tipo_contraparte: Mapped[TipoContraparte] = mapped_column(
        Enum(TipoContraparte, native_enum=True, validate_strings=True),
        nullable=False,
    )
    nif_cif: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)
    alias_anonimo: Mapped[str | None] = mapped_column(String(64), nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    notas: Mapped[str | None] = mapped_column(Text, nullable=True)

    movimientos: Mapped[list[MovimientoBancario]] = relationship(back_populates="contraparte")
    facturas_emitidas: Mapped[list[FacturaEmitida]] = relationship(back_populates="cliente")
    prestamos: Mapped[list[Prestamo]] = relationship(back_populates="entidad_financiera")
    subvenciones: Mapped[list[Subvencion]] = relationship(back_populates="organismo")


class MovimientoBancario(TimestampMixin, Base):
    """Tabla central de hechos de tesorería (cobros y pagos efectivos en banco)."""

    __tablename__ = "movimientos_bancarios"
    __table_args__ = (
        Index("ix_movimientos_cuenta_fecha", "cuenta_id", "fecha_operacion"),
        Index("ix_movimientos_estado_clasificacion", "estado_clasificacion"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    cuenta_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("cuentas_bancarias.id", ondelete="RESTRICT"),
        nullable=False,
    )
    lote_id: Mapped[int] = mapped_column(
        ID_TYPE,
        ForeignKey("lotes_importacion.id", ondelete="RESTRICT"),
        nullable=False,
    )
    fecha_operacion: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_valor: Mapped[date] = mapped_column(Date, nullable=False)
    nro_apunte: Mapped[str | None] = mapped_column(String(64), nullable=True)
    concepto_original: Mapped[str] = mapped_column(String(500), nullable=False)
    concepto_normalizado: Mapped[str] = mapped_column(String(500), nullable=False)
    contraparte_extraida: Mapped[str | None] = mapped_column(String(255), nullable=True)
    importe: Mapped[Decimal] = mapped_column(MONEDA_TYPE, nullable=False)
    saldo: Mapped[Decimal | None] = mapped_column(MONEDA_TYPE, nullable=True)
    tipo_flujo: Mapped[TipoFlujo] = mapped_column(
        Enum(TipoFlujo, native_enum=True, validate_strings=True),
        nullable=False,
    )
    # Huella SHA-256 determinista que impide duplicados en importaciones incrementales.
    hash_deduplicacion: Mapped[str] = mapped_column(CHAR(64), nullable=False, unique=True)
    categoria_id: Mapped[int | None] = mapped_column(
        ID_TYPE,
        ForeignKey("categorias.id", ondelete="SET NULL"),
        nullable=True,
    )
    regla_aplicada_id: Mapped[int | None] = mapped_column(
        ID_TYPE,
        ForeignKey("reglas_clasificacion.id", ondelete="SET NULL"),
        nullable=True,
    )
    contraparte_id: Mapped[int | None] = mapped_column(
        ID_TYPE,
        ForeignKey("contrapartes.id", ondelete="SET NULL"),
        nullable=True,
    )
    estado_clasificacion: Mapped[EstadoClasificacion] = mapped_column(
        Enum(EstadoClasificacion, native_enum=True, validate_strings=True),
        nullable=False,
        default=EstadoClasificacion.SIN_CLASIFICAR,
    )
    # Bloqueo explícito para impedir que reglas automáticas sobrescriban revisiones manuales.
    revisado_manual: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    revisado_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notas: Mapped[str | None] = mapped_column(Text, nullable=True)

    cuenta: Mapped[CuentaBancaria] = relationship(back_populates="movimientos")
    lote: Mapped[LoteImportacion] = relationship(back_populates="movimientos")
    categoria: Mapped[Categoria | None] = relationship(back_populates="movimientos")
    regla_aplicada: Mapped[ReglaClasificacion | None] = relationship(back_populates="movimientos")
    contraparte: Mapped[Contraparte | None] = relationship(back_populates="movimientos")

    conciliaciones_facturas: Mapped[list[ConciliacionFactura]] = relationship(
        back_populates="movimiento"
    )
    cuota_prestamo: Mapped[PrestamoCuota | None] = relationship(back_populates="movimiento")
    cobro_subvencion: Mapped[SubvencionCobro | None] = relationship(back_populates="movimiento")
    estimaciones_fiscales: Mapped[list[EstimacionFiscalMovimiento]] = relationship(
        back_populates="movimiento"
    )
