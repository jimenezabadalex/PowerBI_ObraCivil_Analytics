"""Pruebas unitarias del motor de clasificación por reglas, prioridad y ambigüedad."""

from __future__ import annotations

import pytest

from obra_civil.classification.engine import (
    ReglaDefinicion,
    clasificar_movimiento,
    validar_patron_regla,
)
from obra_civil.db.models.enums import (
    DireccionMovimiento,
    EstadoClasificacion,
    TipoCoincidenciaRegla,
    TipoFlujo,
)


def _regla(
    *,
    id: int,
    categoria_id: int,
    categoria_nombre: str,
    patron: str,
    prioridad: int = 100,
    tipo: TipoCoincidenciaRegla = TipoCoincidenciaRegla.CONTIENE,
    direccion: DireccionMovimiento = DireccionMovimiento.AMBOS,
    activa: bool = True,
) -> ReglaDefinicion:
    return ReglaDefinicion(
        id=id,
        categoria_id=categoria_id,
        categoria_nombre=categoria_nombre,
        patron=patron,
        patron_normalizado=validar_patron_regla(patron, tipo),
        tipo_coincidencia=tipo,
        direccion_movimiento=direccion,
        prioridad=prioridad,
        activa=activa,
    )


def test_prioridad_menor_numero_gana() -> None:
    reglas = [
        _regla(id=1, categoria_id=10, categoria_nombre="Combustible", patron="ESTACION", prioridad=100),
        _regla(id=2, categoria_id=20, categoria_nombre="Mantenimiento", patron="ESTACION TALLER", prioridad=10),
    ]

    res = clasificar_movimiento(
        concepto_original="RCBO. ESTACION TALLER DEMO",
        concepto_normalizado="RCBO ESTACION TALLER DEMO",
        tipo_flujo=TipoFlujo.GASTO,
        reglas=reglas,
    )
    assert res.estado == EstadoClasificacion.AUTO
    assert res.categoria_id == 20
    assert res.regla_aplicada_id == 2


def test_empate_distintas_categorias_pasa_a_ambiguo() -> None:
    reglas = [
        _regla(id=1, categoria_id=10, categoria_nombre="Combustible", patron="DEMO", prioridad=50),
        _regla(id=2, categoria_id=20, categoria_nombre="Suministros", patron="SUR", prioridad=50),
    ]

    res = clasificar_movimiento(
        concepto_original="RCBO. DEMO SUR",
        concepto_normalizado="RCBO DEMO SUR",
        tipo_flujo=TipoFlujo.GASTO,
        reglas=reglas,
    )
    assert res.estado == EstadoClasificacion.AMBIGUO
    assert res.categoria_id is None
    assert res.regla_aplicada_id is None
    assert res.reglas_coincidentes_ids == (1, 2)


def test_empate_misma_categoria_no_es_ambiguo() -> None:
    reglas = [
        _regla(id=5, categoria_id=10, categoria_nombre="Combustible", patron="COMBUSTIBLE", prioridad=50),
        _regla(id=2, categoria_id=10, categoria_nombre="Combustible", patron="ESTACION", prioridad=50),
    ]

    res = clasificar_movimiento(
        concepto_original="RCBO. ESTACION COMBUSTIBLE DEMO",
        concepto_normalizado="RCBO ESTACION COMBUSTIBLE DEMO",
        tipo_flujo=TipoFlujo.GASTO,
        reglas=reglas,
    )
    assert res.estado == EstadoClasificacion.AUTO
    assert res.categoria_id == 10
    assert res.regla_aplicada_id == 2


def test_ingreso_positivo_sin_regla_no_tiene_fallback_automatico() -> None:
    reglas = [
        _regla(
            id=1,
            categoria_id=10,
            categoria_nombre="Combustible",
            patron="COMBUSTIBLE",
            direccion=DireccionMovimiento.GASTO,
        ),
    ]

    res = clasificar_movimiento(
        concepto_original="TRF. ENTRADA DESCONOCIDA",
        concepto_normalizado="TRF ENTRADA DESCONOCIDA",
        tipo_flujo=TipoFlujo.INGRESO,
        reglas=reglas,
    )
    assert res.estado == EstadoClasificacion.SIN_CLASIFICAR
    assert res.categoria_id is None


def test_filtro_por_direccion_inactivas_y_tipos_coincidencia() -> None:
    reglas = [
        _regla(
            id=1,
            categoria_id=10,
            categoria_nombre="Fiscalidad",
            patron="MOD 303",
            direccion=DireccionMovimiento.GASTO,
            activa=False,
        ),
        _regla(
            id=2,
            categoria_id=11,
            categoria_nombre="Subvenciones Cobradas",
            patron="TRF ORGANISMO",
            tipo=TipoCoincidenciaRegla.EMPIEZA_POR,
            direccion=DireccionMovimiento.INGRESO,
        ),
        _regla(
            id=3,
            categoria_id=12,
            categoria_nombre="Fiscalidad",
            patron=r"MOD\s+303",
            tipo=TipoCoincidenciaRegla.REGEX,
            direccion=DireccionMovimiento.GASTO,
        ),
        _regla(
            id=4,
            categoria_id=13,
            categoria_nombre="Tarjetas y Gastos Bancarios",
            patron="COMISION MANTENIMIENTO BANCO DEMO",
            tipo=TipoCoincidenciaRegla.EXACTA,
            direccion=DireccionMovimiento.GASTO,
        ),
    ]

    res_subv = clasificar_movimiento(
        concepto_original="TRF. ORGANISMO_SUBVENCION_DEMO",
        concepto_normalizado="TRF ORGANISMO SUBVENCION DEMO",
        tipo_flujo=TipoFlujo.INGRESO,
        reglas=reglas,
    )
    assert res_subv.categoria_id == 11

    res_regex = clasificar_movimiento(
        concepto_original="CARGO AEAT_DEMO MOD 303",
        concepto_normalizado="CARGO AEAT DEMO MOD 303",
        tipo_flujo=TipoFlujo.GASTO,
        reglas=reglas,
    )
    assert res_regex.categoria_id == 12
    assert res_regex.regla_aplicada_id == 3

    res_exacta = clasificar_movimiento(
        concepto_original="COMISION MANTENIMIENTO BANCO_DEMO",
        concepto_normalizado="COMISION MANTENIMIENTO BANCO DEMO",
        tipo_flujo=TipoFlujo.GASTO,
        reglas=reglas,
    )
    assert res_exacta.categoria_id == 13


def test_validar_patron_regla_rechaza_vacio_y_regex_invalida() -> None:
    with pytest.raises(ValueError, match="vacío"):
        validar_patron_regla("   ", TipoCoincidenciaRegla.CONTIENE)

    with pytest.raises(ValueError, match="Expresión regular inválida"):
        validar_patron_regla("[sin_cerrar", TipoCoincidenciaRegla.REGEX)
