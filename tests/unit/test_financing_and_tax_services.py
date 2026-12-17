"""Pruebas unitarias de servicios de préstamos, subvenciones y estimaciones fiscales."""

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
    EstadoCuotaPrestamo,
    EstadoEstimacionFiscal,
    EstadoPrestamo,
    EstadoSubvencion,
    MovimientoBancario,
    PeriodoFiscal,
    TipoContraparte,
)
from obra_civil.services.billing_service import crear_contraparte
from obra_civil.services.catalog_service import (
    crear_cuenta_bancaria,
    inicializar_categorias_base,
)
from obra_civil.services.financing_service import (
    conciliar_cuota_con_movimiento,
    crear_prestamo,
    crear_subvencion,
    desconciliar_cuota_prestamo,
    eliminar_cobro_subvencion,
    listar_cuotas_prestamo,
    listar_prestamos_con_resumen,
    listar_subvenciones_con_resumen,
    registrar_cobro_subvencion,
)
from obra_civil.services.import_service import (
    confirmar_importacion,
    previsualizar_importacion,
)
from obra_civil.services.tax_service import (
    actualizar_estimacion_fiscal,
    crear_estimacion_fiscal,
    desvincular_movimiento_fiscal,
    listar_estimaciones_con_resumen,
    vincular_movimiento_fiscal,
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
            codigo="CTA_FIN_DEMO",
            nombre="Cuenta Financiación Demo",
            entidad="BANCO_DEMO",
        )
        vista = previsualizar_importacion(session, cuenta_id=cuenta.id, fuente=CSV_SINTETICO)
        confirmar_importacion(session, vista)
        yield session
    finally:
        session.close()
        engine.dispose()


def test_prestamo_calendario_y_conciliacion_cuota_gasto(sesion: Session) -> None:
    entidad = crear_contraparte(
        sesion,
        nombre="FINANCIERA_DEMO_MAQUINARIA",
        tipo_contraparte=TipoContraparte.ENTIDAD_FINANCIERA,
    )

    prestamo = crear_prestamo(
        sesion,
        codigo="PREST-DEMO-01",
        nombre="Financiación Retroexcavadora Demo",
        contraparte_id=entidad.id,
        fecha_inicio=date(2026, 1, 8),
        capital_inicial=Decimal("2400.00"),
        tipo_interes_anual=Decimal("6.0000"),
        num_cuotas=2,
        generar_calendario=True,
    )
    cuotas = listar_cuotas_prestamo(sesion, prestamo_id=prestamo.id)
    assert len(cuotas) == 2

    mov_gasto_cuota = sesion.scalar(
        select(MovimientoBancario).where(MovimientoBancario.nro_apunte == "SIM-0003")
    )
    mov_gasto_otro = sesion.scalar(
        select(MovimientoBancario).where(MovimientoBancario.nro_apunte == "SIM-0004")
    )
    mov_ingreso = sesion.scalar(
        select(MovimientoBancario).where(MovimientoBancario.nro_apunte == "SIM-0001")
    )
    assert mov_gasto_cuota is not None and mov_gasto_otro is not None and mov_ingreso is not None

    # No se puede conciliar una cuota de préstamo con un INGRESO.
    with pytest.raises(ValueError, match="GASTO"):
        conciliar_cuota_con_movimiento(
            sesion,
            cuota_id=cuotas[0].id,
            movimiento_id=mov_ingreso.id,
        )

    conciliar_cuota_con_movimiento(sesion, cuota_id=cuotas[0].id, movimiento_id=mov_gasto_cuota.id)
    res_parcial = listar_prestamos_con_resumen(sesion)[0]
    assert res_parcial.cuotas_pagadas == 1
    assert res_parcial.capital_amortizado_acumulado == cuotas[0].capital_amortizado
    assert res_parcial.intereses_pagados_acumulados == cuotas[0].intereses
    assert res_parcial.prestamo.estado == EstadoPrestamo.ACTIVO

    # No se puede reutilizar el mismo movimiento en otra cuota.
    with pytest.raises(ValueError, match="ya está vinculado"):
        conciliar_cuota_con_movimiento(
            sesion,
            cuota_id=cuotas[1].id,
            movimiento_id=mov_gasto_cuota.id,
        )

    # Al conciliar la última cuota, el préstamo pasa a AMORTIZADO con capital pendiente 0.00.
    conciliar_cuota_con_movimiento(sesion, cuota_id=cuotas[1].id, movimiento_id=mov_gasto_otro.id)
    res_total = listar_prestamos_con_resumen(sesion)[0]
    assert res_total.capital_pendiente_actual == Decimal("0.00")
    assert res_total.prestamo.estado == EstadoPrestamo.AMORTIZADO

    # Desconciliar revierte cuota a PENDIENTE y préstamo a ACTIVO.
    desconciliar_cuota_prestamo(sesion, cuota_id=cuotas[1].id)
    sesion.refresh(cuotas[1])
    sesion.refresh(prestamo)
    assert cuotas[1].estado == EstadoCuotaPrestamo.PENDIENTE
    assert prestamo.estado == EstadoPrestamo.ACTIVO


def test_subvencion_concedida_vs_cobro_parcial_y_reversion(sesion: Session) -> None:
    organismo = crear_contraparte(
        sesion,
        nombre="ORGANISMO_SUBVENCION_DEMO",
        tipo_contraparte=TipoContraparte.ORGANISMO_PUBLICO,
    )
    subv = crear_subvencion(
        sesion,
        codigo="SUBV-DEMO-2026",
        nombre="Ayuda Maquinaria Demo",
        contraparte_id=organismo.id,
        fecha_concesion=date(2026, 1, 5),
        importe_solicitado=Decimal("8000.00"),
        importe_concedido=Decimal("6000.00"),
    )
    assert subv.estado == EstadoSubvencion.CONCEDIDA

    mov_subv = sesion.scalar(
        select(MovimientoBancario).where(MovimientoBancario.nro_apunte == "SIM-0006")
    )
    mov_gasto = sesion.scalar(
        select(MovimientoBancario).where(MovimientoBancario.nro_apunte == "SIM-0002")
    )
    assert mov_subv is not None and mov_gasto is not None

    with pytest.raises(ValueError, match="INGRESO"):
        registrar_cobro_subvencion(
            sesion,
            subvencion_id=subv.id,
            movimiento_id=mov_gasto.id,
        )

    # Cobro parcial de 3.000,00 € frente a 6.000,00 € concedidos -> PARCIALMENTE_COBRADA.
    cobro = registrar_cobro_subvencion(
        sesion,
        subvencion_id=subv.id,
        movimiento_id=mov_subv.id,
    )
    res = listar_subvenciones_con_resumen(sesion)[0]
    assert res.subvencion.estado == EstadoSubvencion.PARCIALMENTE_COBRADA
    assert res.importe_cobrado == Decimal("3000.00")
    assert res.importe_pendiente_cobro == Decimal("3000.00")

    eliminar_cobro_subvencion(sesion, cobro_id=cobro.id)
    sesion.refresh(subv)
    assert subv.estado == EstadoSubvencion.CONCEDIDA


def test_estimaciones_fiscales_supuestos_obligatorios_y_vinculo_caja(sesion: Session) -> None:
    with pytest.raises(ValueError, match="supuestos de cálculo"):
        crear_estimacion_fiscal(
            sesion,
            ejercicio=2026,
            periodo=PeriodoFiscal.T1,
            modelo_fiscal="303",
            base_calculo_estimada=Decimal("10000.00"),
            cuota_estimada=Decimal("1200.00"),
            supuestos_calculo="   ",
        )

    est = crear_estimacion_fiscal(
        sesion,
        ejercicio=2026,
        periodo=PeriodoFiscal.T1,
        modelo_fiscal="303",
        base_calculo_estimada=Decimal("10000.00"),
        cuota_estimada=Decimal("1200.00"),
        supuestos_calculo="Estimación interna orientativa T1 sobre facturas emitidas y soportadas.",
    )
    assert est.es_estimacion is True

    mov_aeat = sesion.scalar(
        select(MovimientoBancario).where(MovimientoBancario.nro_apunte == "SIM-0007")
    )
    assert mov_aeat is not None  # -1.180,40 €

    vinculo = vincular_movimiento_fiscal(
        sesion,
        estimacion_id=est.id,
        movimiento_id=mov_aeat.id,
        notas="Pago bancario Mod 303 demo",
    )

    res = listar_estimaciones_con_resumen(sesion, ejercicio=2026)[0]
    assert res.flujo_caja_asociado == Decimal("-1180.40")
    assert res.impacto_neto_pagado == Decimal("1180.40")
    assert res.desviacion_estimado_vs_pagado == Decimal("19.60")

    actualizar_estimacion_fiscal(
        sesion,
        estimacion_id=est.id,
        estado=EstadoEstimacionFiscal.CONTRASTADA_ASESORIA,
    )
    sesion.refresh(est)
    assert est.estado == EstadoEstimacionFiscal.CONTRASTADA_ASESORIA

    desvincular_movimiento_fiscal(sesion, vinculo_id=vinculo.id)
    assert sesion.query(AuditoriaEvento).filter_by(accion="VINCULAR_MOVIMIENTO_FISCAL").count() == 1
