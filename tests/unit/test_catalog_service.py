"""Pruebas unitarias de servicios CRUD de cuentas, categorías, reglas y consultas."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from obra_civil.db import models  # noqa: F401
from obra_civil.db.base import Base
from obra_civil.db.models import (
    AuditoriaEvento,
    DireccionMovimiento,
    EstadoClasificacion,
    NaturalezaCategoria,
    TipoCoincidenciaRegla,
    TipoFlujo,
)
from obra_civil.services.catalog_service import (
    actualizar_categoria,
    actualizar_regla,
    crear_categoria,
    crear_cuenta_bancaria,
    crear_regla,
    inicializar_categorias_base,
    listar_categorias,
    listar_cuentas,
    listar_lotes_recientes,
    listar_movimientos,
    listar_reglas,
    obtener_resumen_sistema,
    probar_reglas_sobre_concepto,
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
        yield session
    finally:
        session.close()
        engine.dispose()


def test_crud_cuenta_bancaria_y_duplicado(sesion: Session) -> None:
    cuenta = crear_cuenta_bancaria(
        sesion,
        codigo="cta_demo_01",
        nombre="Cuenta Demo",
        entidad="BANCO_DEMO",
        iban_enmascarado="ES00 **** 1234",
    )
    assert cuenta.codigo == "CTA_DEMO_01"
    assert len(listar_cuentas(sesion, solo_activas=True)) == 1

    with pytest.raises(ValueError, match="Ya existe"):
        crear_cuenta_bancaria(sesion, codigo="CTA_DEMO_01", nombre="Otra", entidad="OTRO")

    assert sesion.query(AuditoriaEvento).filter_by(accion="CREAR_CUENTA").count() == 1


def test_crud_categorias_validaciones_y_seed(sesion: Session) -> None:
    seed = inicializar_categorias_base(sesion)
    assert seed["insertadas"] > 0

    cat = crear_categoria(
        sesion,
        codigo="maquinaria aux",
        nombre="Maquinaria Auxiliar",
        naturaleza=NaturalezaCategoria.OPERATIVO,
        direccion_esperada=DireccionMovimiento.GASTO,
    )
    assert cat.codigo == "MAQUINARIA_AUX"

    with pytest.raises(ValueError, match="ingreso operativo"):
        crear_categoria(
            sesion,
            codigo="ERROR_CAT",
            nombre="Error Cat",
            naturaleza=NaturalezaCategoria.OPERATIVO,
            direccion_esperada=DireccionMovimiento.GASTO,
            es_ingreso_operativo=True,
        )

    actualizada = actualizar_categoria(sesion, categoria_id=cat.id, activa=False)
    assert actualizada.activa is False
    assert all(c.id != cat.id for c in listar_categorias(sesion, solo_activas=True))


def test_crud_reglas_y_probador_concepto(sesion: Session) -> None:
    inicializar_categorias_base(sesion)
    cats = {c.codigo: c for c in listar_categorias(sesion)}

    regla = crear_regla(
        sesion,
        categoria_id=cats["COMBUSTIBLE"].id,
        patron="ESTACION_COMBUSTIBLE",
        tipo_coincidencia=TipoCoincidenciaRegla.CONTIENE,
        direccion_movimiento=DireccionMovimiento.GASTO,
        prioridad=20,
    )
    assert regla.patron_normalizado == "ESTACION COMBUSTIBLE"
    assert len(listar_reglas(sesion, solo_activas=True)) == 1

    prueba_ok = probar_reglas_sobre_concepto(
        sesion,
        concepto="RCBO. ESTACION_COMBUSTIBLE_DEMO_SUR",
        tipo_flujo=TipoFlujo.GASTO,
    )
    assert prueba_ok.estado == EstadoClasificacion.AUTO
    assert prueba_ok.categoria_id == cats["COMBUSTIBLE"].id

    actualizar_regla(sesion, regla_id=regla.id, activa=False)
    prueba_sin = probar_reglas_sobre_concepto(
        sesion,
        concepto="RCBO. ESTACION_COMBUSTIBLE_DEMO_SUR",
        tipo_flujo=TipoFlujo.GASTO,
    )
    assert prueba_sin.estado == EstadoClasificacion.SIN_CLASIFICAR

    with pytest.raises(ValueError, match="Expresión regular inválida"):
        crear_regla(
            sesion,
            categoria_id=cats["FISCALIDAD"].id,
            patron="[invalido",
            tipo_coincidencia=TipoCoincidenciaRegla.REGEX,
        )


def test_resumen_sistema_lotes_y_filtros_movimientos(sesion: Session) -> None:
    inicializar_categorias_base(sesion)
    cuenta = crear_cuenta_bancaria(sesion, codigo="CTA_TEST", nombre="Test", entidad="DEMO")

    vista = previsualizar_importacion(sesion, cuenta_id=cuenta.id, fuente=CSV_SINTETICO)
    confirmar_importacion(sesion, vista)

    resumen = obtener_resumen_sistema(sesion)
    assert resumen.cuentas_activas == 1
    assert resumen.lotes_confirmados == 1
    assert resumen.total_movimientos == 10
    assert resumen.pendientes_revision == 10

    lotes = listar_lotes_recientes(sesion, cuenta_id=cuenta.id)
    assert len(lotes) == 1

    movs_taller = listar_movimientos(
        sesion,
        cuenta_id=cuenta.id,
        estados=[EstadoClasificacion.SIN_CLASIFICAR],
        texto_busqueda="taller",
    )
    assert len(movs_taller) == 1
    assert movs_taller[0].nro_apunte == "SIM-0004"
