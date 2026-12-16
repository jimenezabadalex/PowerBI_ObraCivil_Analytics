"""Pruebas unitarias del modelo relacional V2, restricciones e idempotencia del seed."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from obra_civil.db import models  # noqa: F401
from obra_civil.db.base import Base
from obra_civil.db.models import (
    Categoria,
    ConciliacionFactura,
    Contraparte,
    CuentaBancaria,
    EstadoClasificacion,
    EstadoCuotaPrestamo,
    EstadoEstimacionFiscal,
    EstadoFactura,
    EstadoLoteImportacion,
    EstadoPrestamo,
    EstadoSubvencion,
    EstimacionFiscal,
    FacturaEmitida,
    FormatoImportacion,
    LineaNegocio,
    LoteImportacion,
    MovimientoBancario,
    PeriodoFiscal,
    Prestamo,
    PrestamoCuota,
    Subvencion,
    SubvencionCobro,
    TipoContraparte,
    TipoFlujo,
)
from obra_civil.db.seeds import CATEGORIAS_INICIALES, cargar_categorias_iniciales

PROJECT_ROOT = Path(__file__).resolve().parents[2]

TABLAS_ESPERADAS = {
    "cuentas_bancarias",
    "lotes_importacion",
    "categorias",
    "reglas_clasificacion",
    "contrapartes",
    "movimientos_bancarios",
    "facturas_emitidas",
    "conciliaciones_facturas",
    "prestamos",
    "prestamo_cuotas",
    "subvenciones",
    "subvencion_cobros",
    "estimaciones_fiscales",
    "estimacion_fiscal_movimientos",
    "auditoria_eventos",
}

COLUMNAS_MONETARIAS = {
    "importe",
    "saldo",
    "base_imponible",
    "iva_importe",
    "retencion_importe",
    "total_factura",
    "importe_aplicado",
    "capital_inicial",
    "cuota_total",
    "capital_amortizado",
    "intereses",
    "comisiones",
    "capital_pendiente_tras_cuota",
    "importe_solicitado",
    "importe_concedido",
    "importe_cobrado",
    "base_calculo_estimada",
    "cuota_estimada",
    "importe_asignado",
}


@pytest.fixture()
def sesion_memoria() -> Session:
    """Crea un esquema SQLite en memoria con claves foráneas estrictas para pruebas unitarias."""
    engine = create_engine("sqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _activar_fk(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _crear_base_tesoreria(session: Session) -> tuple[CuentaBancaria, LoteImportacion, MovimientoBancario]:
    """Crea una cuenta, lote y movimiento ficticio mínimo para pruebas de integridad."""
    cuenta = CuentaBancaria(
        codigo="CTA_DEMO_01",
        nombre="Cuenta Demo Obra Civil",
        entidad="BANCO_DEMO",
    )
    session.add(cuenta)
    session.flush()

    lote = LoteImportacion(
        cuenta_id=cuenta.id,
        nombre_archivo="movimientos_sinteticos_demo.csv",
        hash_archivo="a" * 64,
        formato=FormatoImportacion.CSV,
        estado=EstadoLoteImportacion.CONFIRMADO,
        filas_totales=1,
        filas_nuevas=1,
    )
    session.add(lote)
    session.flush()

    movimiento = MovimientoBancario(
        cuenta_id=cuenta.id,
        lote_id=lote.id,
        fecha_operacion=date(2026, 1, 10),
        fecha_valor=date(2026, 1, 10),
        nro_apunte="SIM-0001",
        concepto_original="TRF. CLIENTE_FICTICIO_01",
        concepto_normalizado="TRF CLIENTE FICTICIO 01",
        importe=Decimal("4850.00"),
        saldo=Decimal("14850.00"),
        tipo_flujo=TipoFlujo.INGRESO,
        hash_deduplicacion="1" * 64,
        estado_clasificacion=EstadoClasificacion.SIN_CLASIFICAR,
    )
    session.add(movimiento)
    session.flush()
    return cuenta, lote, movimiento


def test_todas_las_tablas_estan_registradas() -> None:
    assert set(Base.metadata.tables.keys()) == TABLAS_ESPERADAS


def test_ninguna_columna_usa_float_y_monedas_son_decimal() -> None:
    columnas_monetarias_vistas: set[str] = set()

    for tabla in Base.metadata.tables.values():
        for columna in tabla.columns:
            assert not isinstance(columna.type, sa.Float), (
                f"Columna prohibida de tipo Float detectada: {tabla.name}.{columna.name}"
            )
            if columna.name in COLUMNAS_MONETARIAS:
                assert isinstance(columna.type, sa.Numeric), (
                    f"{tabla.name}.{columna.name} debe ser DECIMAL/Numeric"
                )
                assert columna.type.precision == 14
                assert columna.type.scale == 2
                columnas_monetarias_vistas.add(columna.name)

    assert columnas_monetarias_vistas == COLUMNAS_MONETARIAS


def test_todas_las_tablas_tienen_innodb_y_utf8mb4() -> None:
    for tabla in Base.metadata.tables.values():
        assert tabla.dialect_kwargs.get("mysql_engine") == "InnoDB"
        assert tabla.dialect_kwargs.get("mysql_charset") == "utf8mb4"
        assert tabla.dialect_kwargs.get("mysql_collate") == "utf8mb4_unicode_ci"


def test_integridad_hash_deduplicacion_unico(sesion_memoria: Session) -> None:
    cuenta, lote, _ = _crear_base_tesoreria(sesion_memoria)

    duplicado = MovimientoBancario(
        cuenta_id=cuenta.id,
        lote_id=lote.id,
        fecha_operacion=date(2026, 1, 10),
        fecha_valor=date(2026, 1, 10),
        concepto_original="TRF. CLIENTE_FICTICIO_01",
        concepto_normalizado="TRF CLIENTE FICTICIO 01",
        importe=Decimal("4850.00"),
        saldo=Decimal("14850.00"),
        tipo_flujo=TipoFlujo.INGRESO,
        hash_deduplicacion="1" * 64,
        estado_clasificacion=EstadoClasificacion.SIN_CLASIFICAR,
    )
    sesion_memoria.add(duplicado)

    with pytest.raises(IntegrityError):
        sesion_memoria.flush()
    sesion_memoria.rollback()


def test_integridad_prestamo_cuota_desglose_check(sesion_memoria: Session) -> None:
    entidad = Contraparte(
        nombre="FINANCIERA_DEMO_SA",
        nombre_normalizado="FINANCIERA DEMO SA",
        tipo_contraparte=TipoContraparte.ENTIDAD_FINANCIERA,
    )
    sesion_memoria.add(entidad)
    sesion_memoria.flush()

    prestamo = Prestamo(
        codigo="PREST-DEMO-01",
        nombre="Financiación Excavadora Ficticia",
        contraparte_id=entidad.id,
        fecha_inicio=date(2026, 1, 1),
        capital_inicial=Decimal("50000.00"),
        tipo_interes_anual=Decimal("4.5000"),
        num_cuotas=48,
        estado=EstadoPrestamo.ACTIVO,
    )
    sesion_memoria.add(prestamo)
    sesion_memoria.flush()

    cuota_valida = PrestamoCuota(
        prestamo_id=prestamo.id,
        numero_cuota=1,
        fecha_vencimiento=date(2026, 2, 1),
        cuota_total=Decimal("1250.00"),
        capital_amortizado=Decimal("1062.50"),
        intereses=Decimal("187.50"),
        comisiones=Decimal("0.00"),
        capital_pendiente_tras_cuota=Decimal("48937.50"),
        estado=EstadoCuotaPrestamo.PENDIENTE,
    )
    sesion_memoria.add(cuota_valida)
    sesion_memoria.flush()

    cuota_inconsistente = PrestamoCuota(
        prestamo_id=prestamo.id,
        numero_cuota=2,
        fecha_vencimiento=date(2026, 3, 1),
        cuota_total=Decimal("1250.00"),
        capital_amortizado=Decimal("900.00"),
        intereses=Decimal("100.00"),
        comisiones=Decimal("0.00"),
        capital_pendiente_tras_cuota=Decimal("48037.50"),
        estado=EstadoCuotaPrestamo.PENDIENTE,
    )
    sesion_memoria.add(cuota_inconsistente)

    with pytest.raises(IntegrityError):
        sesion_memoria.flush()
    sesion_memoria.rollback()


def test_integridad_conciliacion_factura_y_subvencion(sesion_memoria: Session) -> None:
    _, _, movimiento = _crear_base_tesoreria(sesion_memoria)

    cliente = Contraparte(
        nombre="CLIENTE_FICTICIO_OBRA_01",
        nombre_normalizado="CLIENTE FICTICIO OBRA 01",
        tipo_contraparte=TipoContraparte.CLIENTE,
    )
    organismo = Contraparte(
        nombre="ORGANISMO_SUBVENCION_DEMO",
        nombre_normalizado="ORGANISMO SUBVENCION DEMO",
        tipo_contraparte=TipoContraparte.ORGANISMO_PUBLICO,
    )
    sesion_memoria.add_all([cliente, organismo])
    sesion_memoria.flush()

    factura = FacturaEmitida(
        numero_factura="F-2026-0001",
        contraparte_id=cliente.id,
        fecha_emision=date(2026, 1, 2),
        linea_negocio=LineaNegocio.OBRA_CIVIL,
        base_imponible=Decimal("4008.26"),
        iva_porcentaje=Decimal("21.00"),
        iva_importe=Decimal("841.74"),
        total_factura=Decimal("4850.00"),
        estado=EstadoFactura.EMITIDA,
    )
    sesion_memoria.add(factura)
    sesion_memoria.flush()

    conciliacion = ConciliacionFactura(
        factura_id=factura.id,
        movimiento_id=movimiento.id,
        importe_aplicado=Decimal("2000.00"),
        fecha_conciliacion=date(2026, 1, 10),
    )
    sesion_memoria.add(conciliacion)
    sesion_memoria.flush()

    subvencion = Subvencion(
        codigo="SUBV-DEMO-2026",
        nombre="Ayuda Maquinaria Demo",
        contraparte_id=organismo.id,
        importe_concedido=Decimal("6000.00"),
        estado=EstadoSubvencion.CONCEDIDA,
    )
    sesion_memoria.add(subvencion)
    sesion_memoria.flush()

    cobro = SubvencionCobro(
        subvencion_id=subvencion.id,
        movimiento_id=movimiento.id,
        importe_cobrado=Decimal("3000.00"),
        fecha_cobro=date(2026, 1, 10),
    )
    sesion_memoria.add(cobro)
    sesion_memoria.flush()

    # Una conciliación con importe <= 0 debe fallar por CHECK constraint.
    invalida = ConciliacionFactura(
        factura_id=factura.id,
        movimiento_id=movimiento.id,
        importe_aplicado=Decimal("0.00"),
        fecha_conciliacion=date(2026, 1, 11),
    )
    sesion_memoria.add(invalida)
    with pytest.raises(IntegrityError):
        sesion_memoria.flush()
    sesion_memoria.rollback()


def test_estimacion_fiscal_siempre_es_estimacion(sesion_memoria: Session) -> None:
    valida = EstimacionFiscal(
        ejercicio=2026,
        periodo=PeriodoFiscal.T1,
        modelo_fiscal="303",
        es_estimacion=True,
        base_calculo_estimada=Decimal("10000.00"),
        cuota_estimada=Decimal("2100.00"),
        supuestos_calculo="Estimación orientativa de desarrollo sobre datos ficticios.",
        estado=EstadoEstimacionFiscal.ESTIMACION_BORRADOR,
    )
    sesion_memoria.add(valida)
    sesion_memoria.flush()

    invalida = EstimacionFiscal(
        ejercicio=2026,
        periodo=PeriodoFiscal.T2,
        modelo_fiscal="303",
        es_estimacion=False,
        base_calculo_estimada=Decimal("10000.00"),
        cuota_estimada=Decimal("2100.00"),
        supuestos_calculo="Intento inválido de marcar como no estimación.",
        estado=EstadoEstimacionFiscal.ESTIMACION_BORRADOR,
    )
    sesion_memoria.add(invalida)
    with pytest.raises(IntegrityError):
        sesion_memoria.flush()
    sesion_memoria.rollback()


def test_seed_categorias_es_idempotente(sesion_memoria: Session) -> None:
    primero = cargar_categorias_iniciales(sesion_memoria)
    segundo = cargar_categorias_iniciales(sesion_memoria)

    assert primero["insertadas"] == len(CATEGORIAS_INICIALES)
    assert primero["existentes"] == 0
    assert segundo["insertadas"] == 0
    assert segundo["existentes"] == len(CATEGORIAS_INICIALES)

    subv = sesion_memoria.query(Categoria).filter_by(codigo="SUBVENCIONES_COBRADAS").one()
    fin = sesion_memoria.query(Categoria).filter_by(codigo="FINANCIACION_RECIBIDA").one()
    obra = sesion_memoria.query(Categoria).filter_by(codigo="INGRESOS_OBRA_CIVIL").one()

    assert subv.es_ingreso_operativo is False
    assert fin.es_ingreso_operativo is False
    assert obra.es_ingreso_operativo is True


def test_alembic_genera_ddl_mysql_y_es_reversible(capsys: pytest.CaptureFixture[str]) -> None:
    cfg_up = AlembicConfig(str(PROJECT_ROOT / "alembic.ini"))
    command.upgrade(cfg_up, "head", sql=True)
    ddl_up = capsys.readouterr().out

    assert "DECIMAL(14, 2)" in ddl_up
    assert "BIGINT UNSIGNED" in ddl_up
    assert "ENGINE=InnoDB" in ddl_up
    assert "utf8mb4" in ddl_up
    assert "_ck_" not in ddl_up
    for tabla in TABLAS_ESPERADAS:
        assert f"CREATE TABLE {tabla}" in ddl_up

    cfg_down = AlembicConfig(str(PROJECT_ROOT / "alembic.ini"))
    command.downgrade(cfg_down, "head:base", sql=True)
    ddl_down = capsys.readouterr().out

    for tabla in TABLAS_ESPERADAS:
        assert f"DROP TABLE {tabla}" in ddl_down


def test_alembic_ejecuta_upgrade_y_downgrade_en_sqlite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifica ejecución real de la migración 0001 (upgrade + downgrade) sobre SQLite temporal."""
    db_file = tmp_path / "test_migracion.sqlite"
    url_sqlite = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setattr(
        "obra_civil.config.settings.DatabaseConfig.construir_url",
        lambda self: sa.engine.make_url(url_sqlite),
    )

    cfg = AlembicConfig(str(PROJECT_ROOT / "alembic.ini"))
    command.upgrade(cfg, "head")

    engine = create_engine(url_sqlite, future=True)
    tablas_creadas = set(inspect(engine).get_table_names()) - {"alembic_version"}
    assert tablas_creadas == TABLAS_ESPERADAS

    command.downgrade(cfg, "base")
    tablas_tras_downgrade = set(inspect(engine).get_table_names()) - {"alembic_version"}
    assert tablas_tras_downgrade == set()
    engine.dispose()
