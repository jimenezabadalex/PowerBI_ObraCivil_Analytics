"""Pruebas unitarias del dominio puro de facturación emitida en Decimal."""

from __future__ import annotations

from decimal import Decimal

import pytest

from obra_civil.db.models.enums import EstadoFactura
from obra_civil.domain.facturacion import (
    calcular_importes_factura,
    determinar_estado_factura,
)


def test_calcular_importes_factura_con_iva_y_sin_retencion() -> None:
    res = calcular_importes_factura(
        base_imponible=Decimal("4008.26"),
        iva_porcentaje=Decimal("21.00"),
    )
    assert res.base_imponible == Decimal("4008.26")
    assert res.iva_importe == Decimal("841.73")
    assert res.retencion_importe == Decimal("0.00")
    assert res.total_factura == Decimal("4849.99")


def test_calcular_importes_factura_con_iva_y_retencion() -> None:
    res = calcular_importes_factura(
        base_imponible=Decimal("1000.00"),
        iva_porcentaje=Decimal("10.00"),
        retencion_porcentaje=Decimal("2.00"),
    )
    assert res.iva_importe == Decimal("100.00")
    assert res.retencion_importe == Decimal("20.00")
    assert res.total_factura == Decimal("1080.00")


def test_calcular_importes_factura_validaciones() -> None:
    with pytest.raises(ValueError, match="negativa"):
        calcular_importes_factura(base_imponible=Decimal("-10.00"))

    with pytest.raises(ValueError, match="IVA"):
        calcular_importes_factura(base_imponible=Decimal("100.00"), iva_porcentaje=Decimal("150"))

    with pytest.raises(ValueError, match="retención"):
        calcular_importes_factura(
            base_imponible=Decimal("100.00"),
            retencion_porcentaje=Decimal("-1"),
        )


def test_determinar_estado_factura() -> None:
    assert (
        determinar_estado_factura(total_factura=Decimal("1000.00"), total_cobrado=Decimal("0.00"))
        == EstadoFactura.EMITIDA
    )
    assert (
        determinar_estado_factura(total_factura=Decimal("1000.00"), total_cobrado=Decimal("400.00"))
        == EstadoFactura.PARCIALMENTE_COBRADA
    )
    assert (
        determinar_estado_factura(
            total_factura=Decimal("1000.00"), total_cobrado=Decimal("1000.00")
        )
        == EstadoFactura.COBRADA
    )
    assert (
        determinar_estado_factura(
            total_factura=Decimal("1000.00"),
            total_cobrado=Decimal("0.00"),
            anulada=True,
        )
        == EstadoFactura.ANULADA
    )

    with pytest.raises(ValueError, match="supera"):
        determinar_estado_factura(total_factura=Decimal("100.00"), total_cobrado=Decimal("150.00"))
