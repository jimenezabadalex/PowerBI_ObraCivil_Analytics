"""Reglas puras de cálculo de facturación emitida y estado de cobro.

Principios obligatorios (GEMINI.md §12):
- Toda aritmética monetaria utiliza `Decimal` con redondeo explícito `ROUND_HALF_UP`.
- Nunca se asumen tipos de IVA o retención por defecto: el llamador debe
  indicar el porcentaje aplicable en cada operación.
- La facturación emitida (devengo) se mantiene siempre separada de los cobros
  bancarios efectivos (tesorería).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from obra_civil.db.models.enums import EstadoFactura

CERO = Decimal("0.00")
CIEN = Decimal("100")
DOS_DECIMALES = Decimal("0.01")


@dataclass(frozen=True)
class CalculoImportesFactura:
    """Desglose validado en Decimal(14,2) de una factura emitida."""

    base_imponible: Decimal
    iva_porcentaje: Decimal
    iva_importe: Decimal
    retencion_porcentaje: Decimal
    retencion_importe: Decimal
    total_factura: Decimal


def _cuantizar(valor: Decimal) -> Decimal:
    return Decimal(valor).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)


def calcular_importes_factura(
    *,
    base_imponible: Decimal,
    iva_porcentaje: Decimal = CERO,
    retencion_porcentaje: Decimal = CERO,
) -> CalculoImportesFactura:
    """Calcula IVA, retención y total de factura con precisión exacta `Decimal`."""
    base = _cuantizar(base_imponible)
    iva_pct = _cuantizar(iva_porcentaje)
    ret_pct = _cuantizar(retencion_porcentaje)

    if base < CERO:
        raise ValueError("La base imponible no puede ser negativa.")
    if not (CERO <= iva_pct <= CIEN):
        raise ValueError("El porcentaje de IVA debe estar entre 0 y 100.")
    if not (CERO <= ret_pct <= CIEN):
        raise ValueError("El porcentaje de retención debe estar entre 0 y 100.")

    iva_imp = (base * iva_pct / CIEN).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)
    ret_imp = (base * ret_pct / CIEN).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)
    total = (base + iva_imp - ret_imp).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)

    if total < CERO:
        raise ValueError(
            "El total de la factura no puede ser negativo (revise la retención aplicada)."
        )

    return CalculoImportesFactura(
        base_imponible=base,
        iva_porcentaje=iva_pct,
        iva_importe=iva_imp,
        retencion_porcentaje=ret_pct,
        retencion_importe=ret_imp,
        total_factura=total,
    )


def determinar_estado_factura(
    *,
    total_factura: Decimal,
    total_cobrado: Decimal,
    anulada: bool = False,
) -> EstadoFactura:
    """Determina el estado de cobro de una factura sin mezclar devengo y caja."""
    if anulada:
        return EstadoFactura.ANULADA

    total = _cuantizar(total_factura)
    cobrado = _cuantizar(total_cobrado)

    if cobrado < CERO:
        raise ValueError("El importe cobrado no puede ser negativo.")
    if cobrado > total:
        raise ValueError(
            f"El importe cobrado ({cobrado:.2f}) supera el total de la factura ({total:.2f})."
        )

    if cobrado == CERO:
        return EstadoFactura.EMITIDA
    if cobrado < total:
        return EstadoFactura.PARCIALMENTE_COBRADA
    return EstadoFactura.COBRADA
