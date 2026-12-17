"""Reglas financieras puras para control de préstamos y subvenciones.

Principios obligatorios (GEMINI.md §12):
- Nunca confundir la cuota total de un préstamo con la amortización de capital:
  `cuota_total == capital_amortizado + intereses + comisiones`.
- Nunca confundir una subvención concedida con una subvención efectivamente cobrada.
- Toda aritmética financiera se calcula en `Decimal` con redondeo explícito `ROUND_HALF_UP`.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from obra_civil.db.models.enums import EstadoSubvencion

CERO = Decimal("0.00")
DOS_DECIMALES = Decimal("0.01")
CUATRO_DECIMALES = Decimal("0.0001")


@dataclass(frozen=True)
class CuotaPlanificada:
    """Desglose exacto de una cuota individual en un cuadro de amortización."""

    numero_cuota: int
    fecha_vencimiento: date
    cuota_total: Decimal
    capital_amortizado: Decimal
    intereses: Decimal
    comisiones: Decimal
    capital_pendiente_tras_cuota: Decimal


def _q2(valor: Decimal) -> Decimal:
    return Decimal(valor).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)


def sumar_meses(fecha_base: date, meses: int) -> date:
    """Suma meses naturales manteniendo el último día válido del mes destino."""
    total_meses = (fecha_base.year * 12 + (fecha_base.month - 1)) + meses
    anio, mes_cero = divmod(total_meses, 12)
    mes = mes_cero + 1
    ultimo_dia = calendar.monthrange(anio, mes)[1]
    return date(anio, mes, min(fecha_base.day, ultimo_dia))


def validar_desglose_cuota(
    *,
    cuota_total: Decimal,
    capital_amortizado: Decimal,
    intereses: Decimal,
    comisiones: Decimal = CERO,
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """Valida que la cuota total coincida exactamente con capital + intereses + comisiones."""
    cuota = _q2(cuota_total)
    capital = _q2(capital_amortizado)
    int_val = _q2(intereses)
    com_val = _q2(comisiones)

    if cuota <= CERO:
        raise ValueError("La cuota total debe ser mayor que cero.")
    if capital < CERO or int_val < CERO or com_val < CERO:
        raise ValueError("Capital amortizado, intereses y comisiones no pueden ser negativos.")

    suma = _q2(capital + int_val + com_val)
    if cuota != suma:
        raise ValueError(
            f"Desglose inconsistente: cuota_total ({cuota:.2f}) != "
            f"capital ({capital:.2f}) + intereses ({int_val:.2f}) + comisiones ({com_val:.2f})."
        )

    return cuota, capital, int_val, com_val


def generar_cuadro_frances(
    *,
    capital_inicial: Decimal,
    tipo_interes_anual: Decimal,
    num_cuotas: int,
    fecha_primera_cuota: date,
    comision_mensual: Decimal = CERO,
) -> list[CuotaPlanificada]:
    """Genera un cuadro de amortización mensual (sistema francés) en `Decimal`.

    La última cuota ajusta el capital amortizado al saldo pendiente exacto para
    garantizar que `sum(capital_amortizado) == capital_inicial` y que el capital
    pendiente final sea exactamente `0.00`.
    """
    capital = _q2(capital_inicial)
    tasa_anual = Decimal(tipo_interes_anual).quantize(CUATRO_DECIMALES, rounding=ROUND_HALF_UP)
    comision = _q2(comision_mensual)

    if capital <= CERO:
        raise ValueError("El capital inicial debe ser mayor que cero.")
    if tasa_anual < Decimal("0.0000"):
        raise ValueError("El tipo de interés anual no puede ser negativo.")
    if num_cuotas <= 0:
        raise ValueError("El número de cuotas debe ser mayor que cero.")
    if comision < CERO:
        raise ValueError("La comisión mensual no puede ser negativa.")

    cuotas: list[CuotaPlanificada] = []
    pendiente = capital

    if tasa_anual == Decimal("0.0000"):
        capital_base = (capital / Decimal(num_cuotas)).quantize(
            DOS_DECIMALES, rounding=ROUND_HALF_UP
        )
        for i in range(1, num_cuotas + 1):
            amortizacion = pendiente if i == num_cuotas else min(capital_base, pendiente)
            intereses = CERO
            cuota_total = _q2(amortizacion + intereses + comision)
            pendiente = _q2(pendiente - amortizacion)
            cuotas.append(
                CuotaPlanificada(
                    numero_cuota=i,
                    fecha_vencimiento=sumar_meses(fecha_primera_cuota, i - 1),
                    cuota_total=cuota_total,
                    capital_amortizado=amortizacion,
                    intereses=intereses,
                    comisiones=comision,
                    capital_pendiente_tras_cuota=pendiente,
                )
            )
        return cuotas

    # Tasa mensual exacta en alta precisión Decimal.
    tasa_mensual = tasa_anual / Decimal("100") / Decimal("12")
    factor = (Decimal("1") + tasa_mensual) ** num_cuotas
    cuota_sin_comision = (capital * (tasa_mensual * factor) / (factor - Decimal("1"))).quantize(
        DOS_DECIMALES, rounding=ROUND_HALF_UP
    )

    for i in range(1, num_cuotas + 1):
        intereses = (pendiente * tasa_mensual).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)
        if i == num_cuotas:
            amortizacion = pendiente
        else:
            amortizacion = _q2(cuota_sin_comision - intereses)
            if amortizacion > pendiente:
                amortizacion = pendiente
            if amortizacion < CERO:
                amortizacion = CERO

        cuota_total = _q2(amortizacion + intereses + comision)
        pendiente = _q2(pendiente - amortizacion)
        cuotas.append(
            CuotaPlanificada(
                numero_cuota=i,
                fecha_vencimiento=sumar_meses(fecha_primera_cuota, i - 1),
                cuota_total=cuota_total,
                capital_amortizado=amortizacion,
                intereses=intereses,
                comisiones=comision,
                capital_pendiente_tras_cuota=pendiente,
            )
        )

    return cuotas


def determinar_estado_subvencion(
    *,
    estado_actual: EstadoSubvencion,
    importe_concedido: Decimal | None,
    importe_cobrado: Decimal,
) -> EstadoSubvencion:
    """Determina el estado de una subvención distinguiendo concesión de cobro efectivo."""
    cobrado = _q2(importe_cobrado)
    if cobrado < CERO:
        raise ValueError("El importe cobrado de una subvención no puede ser negativo.")

    if cobrado == CERO:
        if estado_actual in {EstadoSubvencion.DENEGADA, EstadoSubvencion.RENUNCIADA}:
            return estado_actual
        if importe_concedido is not None and _q2(importe_concedido) > CERO:
            return EstadoSubvencion.CONCEDIDA
        return EstadoSubvencion.SOLICITADA

    if importe_concedido is not None:
        concedido = _q2(importe_concedido)
        if cobrado > concedido:
            raise ValueError(
                f"El importe cobrado ({cobrado:.2f}) supera el importe concedido ({concedido:.2f})."
            )
        if cobrado == concedido:
            return EstadoSubvencion.COBRADA

    return EstadoSubvencion.PARCIALMENTE_COBRADA
