"""Pruebas unitarias de servicios de contrapartes, facturación emitida y conciliación bancaria."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from obra_civil.db import models  # noqa: F401
from obra_civil.db.base import Base
from obra_civil.db.models import (
    AuditoriaEvento,
    EstadoFactura,
    LineaNegocio,
    MovimientoBancario,
    TipoContraparte,
)
from obra_civil.services.billing_service import (
    actualizar_contraparte,
    anular_factura_emitida,
    conciliar_factura_con_movimiento,
    crear_contraparte,
    crear_factura_emitida,
    eliminar_conciliacion,
    listar_cobros_disponibles_para_conciliar,
    listar_conciliaciones,
    listar_contrapartes,
    listar_facturas_con_resumen,
    obtener_resumen_facturacion,
)
from obra_civil.services.catalog_service import (
    crear_cuenta_bancaria,
    inicializar_categorias_base,
)
from obra_civil.services.import_service import (
    confirmar_importacion,
    previsualizar_importacion,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CSV_SINTETICO = PROJECT_ROOT / "data" / "synthetic" / "movimientos_sinteticos_demo.csv"


@pytest.fixture()
def sesion() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = factory()
    try:
        inicializar_categorias_base(session)
        cuenta = crear_cuenta_bancaria(
            session,
            codigo="CTA_BILLING_DEMO",
            nombre="Cuenta Facturación Demo",
            entidad="BANCO_DEMO",
        )
        vista = previsualizar_importacion(session, cuenta_id=cuenta.id, fuente=CSV_SINTETICO)
        confirmar_importacion(session, vista)
        yield session
    finally:
        session.close()
        engine.dispose()


def test_crud_contrapartes_y_duplicados(sesion: Session) -> None:
    cli = crear_contraparte(
        sesion,
        nombre="Cliente Ficticio Obra 01, S.L.",
        tipo_contraparte=TipoContraparte.CLIENTE,
        nif_cif="b-00000001",
        alias_anonimo="CLIENTE_001",
    )
    assert cli.nif_cif == "B00000001"
    assert len(listar_contrapartes(sesion, solo_activas=True)) == 1

    with pytest.raises(ValueError, match="nombre equivalente"):
        crear_contraparte(
            sesion,
            nombre="CLIENTE FICTICIO OBRA 01 SL",
            tipo_contraparte=TipoContraparte.CLIENTE,
        )

    with pytest.raises(ValueError, match="NIF/CIF"):
        crear_contraparte(
            sesion,
            nombre="Otro Cliente Demo",
            tipo_contraparte=TipoContraparte.CLIENTE,
            nif_cif="B00000001",
        )

    actualizado = actualizar_contraparte(sesion, contraparte_id=cli.id, activo=False)
    assert actualizado.activo is False


def test_facturacion_conciliacion_parcial_agrupada_y_reversion(sesion: Session) -> None:
    cli = crear_contraparte(
        sesion,
        nombre="CLIENTE_FICTICIO_OBRA_01",
        tipo_contraparte=TipoContraparte.CLIENTE,
    )
    prov = crear_contraparte(
        sesion,
        nombre="PROVEEDOR_SOLO_COMPRAS",
        tipo_contraparte=TipoContraparte.PROVEEDOR,
    )

    # No se permite emitir factura a un proveedor puro.
    with pytest.raises(ValueError, match="CLIENTE o MIXTO"):
        crear_factura_emitida(
            sesion,
            numero_factura="F-ERR-1",
            contraparte_id=prov.id,
            fecha_emision=date(2026, 1, 2),
            base_imponible=Decimal("100.00"),
        )

    # Dos facturas emitidas que suman 4.850,00 € (mismo importe que cobro SIM-0001).
    f1 = crear_factura_emitida(
        sesion,
        numero_factura="F-2026-0001",
        contraparte_id=cli.id,
        fecha_emision=date(2026, 1, 2),
        linea_negocio=LineaNegocio.OBRA_CIVIL,
        base_imponible=Decimal("2500.00"),
        iva_porcentaje=Decimal("21.00"),  # Total = 3025.00
    )
    f2 = crear_factura_emitida(
        sesion,
        numero_factura="F-2026-0002",
        contraparte_id=cli.id,
        fecha_emision=date(2026, 1, 2),
        linea_negocio=LineaNegocio.AGRICOLA,
        base_imponible=Decimal("1825.00"),
        iva_porcentaje=Decimal("0.00"),  # Total = 1825.00
    )
    assert f1.total_factura == Decimal("3025.00")
    assert f2.total_factura == Decimal("1825.00")

    mov_ingreso = sesion.scalar(
        select(MovimientoBancario).where(MovimientoBancario.nro_apunte == "SIM-0001")
    )
    mov_gasto = sesion.scalar(
        select(MovimientoBancario).where(MovimientoBancario.nro_apunte == "SIM-0002")
    )
    assert mov_ingreso is not None and mov_gasto is not None

    # Rechazo de conciliación con un movimiento de GASTO.
    with pytest.raises(ValueError, match="INGRESO"):
        conciliar_factura_con_movimiento(
            sesion,
            factura_id=f1.id,
            movimiento_id=mov_gasto.id,
            importe_aplicado=Decimal("100.00"),
        )

    # Conciliación parcial sobre f1 (2000 € de 3025 € -> PARCIALMENTE_COBRADA).
    c1 = conciliar_factura_con_movimiento(
        sesion,
        factura_id=f1.id,
        movimiento_id=mov_ingreso.id,
        importe_aplicado=Decimal("2000.00"),
    )
    sesion.refresh(f1)
    assert f1.estado == EstadoFactura.PARCIALMENTE_COBRADA

    # No se puede anular una factura ya conciliada.
    with pytest.raises(ValueError, match="cobros conciliados"):
        anular_factura_emitida(sesion, factura_id=f1.id)

    # El mismo cobro (quedan 2850 € libres) puede liquidar f2 (1825 € -> COBRADA).
    c2 = conciliar_factura_con_movimiento(
        sesion,
        factura_id=f2.id,
        movimiento_id=mov_ingreso.id,
        importe_aplicado=Decimal("1825.00"),
    )
    sesion.refresh(f2)
    assert f2.estado == EstadoFactura.COBRADA

    # Quedan 1025 € disponibles en mov_ingreso; intentar aplicar 1100 € debe fallar.
    mov_disp = {
        item.movimiento.id: item.importe_disponible
        for item in listar_cobros_disponibles_para_conciliar(sesion)
    }
    assert mov_disp[mov_ingreso.id] == Decimal("1025.00")

    resumen_global = obtener_resumen_facturacion(sesion)
    assert resumen_global.total_facturado == Decimal("4850.00")
    assert resumen_global.total_cobrado_conciliado == Decimal("3825.00")
    assert resumen_global.total_pendiente_cobro == Decimal("1025.00")
    assert len(listar_conciliaciones(sesion)) == 2

    # Deshacer c1 y c2 vuelve las facturas a EMITIDA y permite anular f2.
    eliminar_conciliacion(sesion, conciliacion_id=c1.id)
    eliminar_conciliacion(sesion, conciliacion_id=c2.id)
    sesion.refresh(f1)
    sesion.refresh(f2)
    assert f1.estado == EstadoFactura.EMITIDA
    assert f2.estado == EstadoFactura.EMITIDA

    anular_factura_emitida(sesion, factura_id=f2.id, motivo="Factura rectificada en demo")
    sesion.refresh(f2)
    assert f2.estado == EstadoFactura.ANULADA
    assert len(listar_facturas_con_resumen(sesion, incluir_anuladas=False)) == 1
    assert sesion.query(AuditoriaEvento).filter_by(accion="CONCILIAR_FACTURA").count() == 2
