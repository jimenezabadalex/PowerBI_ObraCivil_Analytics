"""Pruebas unitarias del dominio puro de préstamos (cuadro francés) y subvenciones."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from obra_civil.db.models.enums import EstadoSubvencion
from obra_civil.domain.financiacion import (
    determinar_estado_subvencion,
    generar_cuadro_frances,
    sumar_meses,
    validar_desglose_cuota,
)


def test_validar_desglose_cuota_ok_y_error() -> None:
    res = validar_desglose_cuota(
        cuota_total=Decimal("1250.00"),
        capital_amortizado=Decimal("1062.50"),
        intereses=Decimal("187.50"),
        comisiones=Decimal("0.00"),
    )
    assert res == (Decimal("1250.00"), Decimal("1062.50"), Decimal("187.50"), Decimal("0.00"))

    with pytest.raises(ValueError, match="Desglose inconsistente"):
        validar_desglose_cuota(
            cuota_total=Decimal("1250.00"),
            capital_amortizado=Decimal("1000.00"),
            intereses=Decimal("100.00"),
        )


def test_sumar_meses_respeta_fin_de_mes() -> None:
    assert sumar_meses(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert sumar_meses(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert sumar_meses(date(2026, 1, 15), 12) == date(2027, 1, 15)


@pytest.mark.parametrize(
    ("capital", "tasa", "cuotas"),
    [
        (Decimal("10000.00"), Decimal("0.0000"), 12),
        (Decimal("50000.00"), Decimal("4.5000"), 48),
        (Decimal("12345.67"), Decimal("6.2500"), 17),
    ],
)
def test_generar_cuadro_frances_cuadra_exactamente_a_cero(
    capital: Decimal,
    tasa: Decimal,
    cuotas: int,
) -> None:
    plan = generar_cuadro_frances(
        capital_inicial=capital,
        tipo_interes_anual=tasa,
        num_cuotas=cuotas,
        fecha_primera_cuota=date(2026, 2, 1),
        comision_mensual=Decimal("5.00"),
    )
    assert len(plan) == cuotas
    assert sum((c.capital_amortizado for c in plan), Decimal("0.00")) == capital
    assert plan[-1].capital_pendiente_tras_cuota == Decimal("0.00")

    for cuota in plan:
        assert cuota.cuota_total == cuota.capital_amortizado + cuota.intereses + cuota.comisiones
        assert cuota.capital_amortizado >= Decimal("0.00")
        assert cuota.intereses >= Decimal("0.00")


def test_determinar_estado_subvencion() -> None:
    assert (
        determinar_estado_subvencion(
            estado_actual=EstadoSubvencion.SOLICITADA,
            importe_concedido=Decimal("6000.00"),
            importe_cobrado=Decimal("0.00"),
        )
        == EstadoSubvencion.CONCEDIDA
    )
    assert (
        determinar_estado_subvencion(
            estado_actual=EstadoSubvencion.CONCEDIDA,
            importe_concedido=Decimal("6000.00"),
            importe_cobrado=Decimal("3000.00"),
        )
        == EstadoSubvencion.PARCIALMENTE_COBRADA
    )
    assert (
        determinar_estado_subvencion(
            estado_actual=EstadoSubvencion.PARCIALMENTE_COBRADA,
            importe_concedido=Decimal("6000.00"),
            importe_cobrado=Decimal("6000.00"),
        )
        == EstadoSubvencion.COBRADA
    )
    with pytest.raises(ValueError, match="supera"):
        determinar_estado_subvencion(
            estado_actual=EstadoSubvencion.CONCEDIDA,
            importe_concedido=Decimal("6000.00"),
            importe_cobrado=Decimal("6500.00"),
        )
