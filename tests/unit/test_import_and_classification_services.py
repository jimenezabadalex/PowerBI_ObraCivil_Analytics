"""Pruebas integrales del flujo incremental de importación y protección de revisiones manuales."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from obra_civil.classification.engine import validar_patron_regla
from obra_civil.db import models  # noqa: F401
from obra_civil.db.base import Base
from obra_civil.db.models import (
    AuditoriaEvento,
    Categoria,
    CuentaBancaria,
    DireccionMovimiento,
    EstadoClasificacion,
    LoteImportacion,
    MovimientoBancario,
    ReglaClasificacion,
    TipoCoincidenciaRegla,
)
from obra_civil.db.seeds import cargar_categorias_iniciales
from obra_civil.services.classification_service import (
    aplicar_revision_manual,
    reclasificar_automaticos,
)
from obra_civil.services.import_service import (
    confirmar_importacion,
    previsualizar_importacion,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CSV_SINTETICO = PROJECT_ROOT / "data" / "synthetic" / "movimientos_sinteticos_demo.csv"


@pytest.fixture()
def sesion_bd() -> Session:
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
        cargar_categorias_iniciales(session)
        cuenta = CuentaBancaria(
            codigo="CTA_DEMO_V2",
            nombre="Cuenta Desarrollo Sintética",
            entidad="BANCO_DEMO",
        )
        session.add(cuenta)
        session.commit()
        yield session
    finally:
        session.close()
        engine.dispose()


def _agregar_regla(
    session: Session,
    *,
    codigo_categoria: str,
    patron: str,
    prioridad: int = 100,
    direccion: DireccionMovimiento = DireccionMovimiento.AMBOS,
) -> ReglaClasificacion:
    categoria = session.scalar(select(Categoria).where(Categoria.codigo == codigo_categoria))
    assert categoria is not None
    regla = ReglaClasificacion(
        categoria_id=categoria.id,
        patron=patron,
        patron_normalizado=validar_patron_regla(patron, TipoCoincidenciaRegla.CONTIENE),
        tipo_coincidencia=TipoCoincidenciaRegla.CONTIENE,
        direccion_movimiento=direccion,
        prioridad=prioridad,
        activa=True,
    )
    session.add(regla)
    session.commit()
    return regla


def test_flujo_completo_importacion_idempotencia_y_discontinuidad(sesion_bd: Session) -> None:
    cuenta = sesion_bd.scalar(select(CuentaBancaria))
    assert cuenta is not None

    _agregar_regla(sesion_bd, codigo_categoria="COMBUSTIBLE", patron="ESTACION_COMBUSTIBLE", direccion=DireccionMovimiento.GASTO)
    _agregar_regla(sesion_bd, codigo_categoria="SUBVENCIONES_COBRADAS", patron="ORGANISMO_SUBVENCION", direccion=DireccionMovimiento.INGRESO)
    _agregar_regla(sesion_bd, codigo_categoria="INGRESOS_OBRA_CIVIL", patron="CLIENTE_FICTICIO_OBRA", direccion=DireccionMovimiento.INGRESO)

    # 1. Vista previa no debe escribir nada en base de datos.
    vista1 = previsualizar_importacion(sesion_bd, cuenta_id=cuenta.id, fuente=CSV_SINTETICO)
    assert vista1.puede_confirmarse is True
    assert vista1.archivo_ya_importado_antes is False
    assert vista1.metricas is not None
    assert vista1.metricas.nuevos == 10
    assert vista1.metricas.existentes == 0
    assert vista1.metricas.clasificados_auto == 3
    assert vista1.metricas.sin_clasificar == 7
    assert vista1.metricas.alertas_discontinuidad == 0
    assert sesion_bd.query(MovimientoBancario).count() == 0
    assert sesion_bd.query(LoteImportacion).count() == 0

    # 2. Confirmación atómica.
    conf1 = confirmar_importacion(sesion_bd, vista1)
    assert conf1.insertados == 10
    assert conf1.omitidos_existentes == 0
    assert sesion_bd.query(MovimientoBancario).count() == 10
    assert sesion_bd.query(LoteImportacion).count() == 1
    assert sesion_bd.query(AuditoriaEvento).count() == 1

    # 3. Reimportación del mismo archivo -> 100 % idempotente (0 nuevos).
    vista2 = previsualizar_importacion(sesion_bd, cuenta_id=cuenta.id, fuente=CSV_SINTETICO)
    assert vista2.archivo_ya_importado_antes is True
    assert vista2.puede_confirmarse is False
    assert vista2.metricas is not None
    assert vista2.metricas.nuevos == 0
    assert vista2.metricas.existentes == 10

    conf2 = confirmar_importacion(sesion_bd, vista2)
    assert conf2.insertados == 0
    assert conf2.omitidos_existentes == 10
    assert sesion_bd.query(MovimientoBancario).count() == 10

    # 4. Importación incremental con 1 fila solapada + 2 nuevas (1 con salto de saldo).
    csv_febrero = (
        "Fecha de la operación;Fecha valor;Concepto;Importe;Saldo;Nro. Apunte\n"
        "30/01/2026;30/01/2026;COMISION MANTENIMIENTO BANCO_DEMO;-18,50 €;15.894,85 €;SIM-0010\n"
        "03/02/2026;03/02/2026;RCBO. ESTACION_COMBUSTIBLE_DEMO_NORTE;-200,00 €;15.694,85 €;SIM-0011\n"
        "06/02/2026;06/02/2026;RCBO. TALLER_DEMO_EXCEPCION;-100,00 €;15.000,00 €;SIM-0012\n"
    ).encode("utf-8")

    vista3 = previsualizar_importacion(
        sesion_bd,
        cuenta_id=cuenta.id,
        fuente=csv_febrero,
        nombre_archivo="febrero_demo.csv",
    )
    assert vista3.metricas is not None
    assert vista3.metricas.existentes == 1
    assert vista3.metricas.nuevos == 2
    assert vista3.metricas.alertas_discontinuidad == 1
    assert vista3.alertas_discontinuidad[0].tipo == "SALTO_SALDO_INTERNO"
    assert vista3.alertas_discontinuidad[0].diferencia == Decimal("-594.85")

    conf3 = confirmar_importacion(sesion_bd, vista3)
    assert conf3.insertados == 2
    assert conf3.omitidos_existentes == 1
    assert conf3.alertas_discontinuidad == 1
    assert sesion_bd.query(MovimientoBancario).count() == 12


def test_revision_manual_queda_protegida_frente_a_reclasificacion_automatica(sesion_bd: Session) -> None:
    cuenta = sesion_bd.scalar(select(CuentaBancaria))
    assert cuenta is not None

    vista = previsualizar_importacion(sesion_bd, cuenta_id=cuenta.id, fuente=CSV_SINTETICO)
    confirmar_importacion(sesion_bd, vista)

    mov_taller = sesion_bd.scalar(
        select(MovimientoBancario).where(MovimientoBancario.nro_apunte == "SIM-0004")
    )
    mov_asesoria = sesion_bd.scalar(
        select(MovimientoBancario).where(MovimientoBancario.nro_apunte == "SIM-0005")
    )
    cat_seguros = sesion_bd.scalar(select(Categoria).where(Categoria.codigo == "SEGUROS"))
    assert mov_taller is not None and mov_asesoria is not None and cat_seguros is not None

    # El supervisor revisa manualmente SIM-0004 asignándole SEGUROS.
    aplicar_revision_manual(
        sesion_bd,
        movimiento_id=mov_taller.id,
        categoria_id=cat_seguros.id,
        notas="Clasificado manualmente en prueba sintética.",
    )

    # Posteriormente se crea una regla de máxima prioridad que coincide con SIM-0004 y SIM-0005.
    _agregar_regla(sesion_bd, codigo_categoria="MANTENIMIENTO_REPARACIONES", patron="TALLER_DEMO", prioridad=1)
    _agregar_regla(sesion_bd, codigo_categoria="ASESORIA_SERVICIOS_PROF", patron="ASESORIA_FICTICIA", prioridad=1)

    res = reclasificar_automaticos(sesion_bd, cuenta_id=cuenta.id)
    assert res.protegidos_manual == 1
    assert res.evaluados == 9
    assert res.actualizados == 1

    sesion_bd.refresh(mov_taller)
    sesion_bd.refresh(mov_asesoria)

    # SIM-0004 NO debe haber sido tocado por la reclasificación automática.
    assert mov_taller.revisado_manual is True
    assert mov_taller.estado_clasificacion == EstadoClasificacion.REVISADO_MANUAL
    assert mov_taller.categoria_id == cat_seguros.id

    # SIM-0005 sí debe haberse clasificado automáticamente.
    cat_asesoria = sesion_bd.scalar(
        select(Categoria).where(Categoria.codigo == "ASESORIA_SERVICIOS_PROF")
    )
    assert cat_asesoria is not None
    assert mov_asesoria.estado_clasificacion == EstadoClasificacion.AUTO
    assert mov_asesoria.categoria_id == cat_asesoria.id
