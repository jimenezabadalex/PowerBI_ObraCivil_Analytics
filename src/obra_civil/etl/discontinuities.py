"""Detección de discontinuidades de saldo y huecos temporales en extractos bancarios.

Soporta extractos exportados tanto en orden cronológico ascendente como
descendente (habitual en la banca española) antes de verificar la identidad
contable de caja: `saldo_anterior + importe_actual == saldo_actual`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal, Sequence

from obra_civil.etl.readers import RegistroMovimientoCrudo

TipoAlertaDiscontinuidad = Literal[
    "SALTO_SALDO_INTERNO",
    "SALTO_SALDO_HISTORICO",
    "HUECO_TEMPORAL",
]


@dataclass(frozen=True)
class AlertaDiscontinuidad:
    """Incidencia detectada en la continuidad financiera o temporal de un lote."""

    tipo: TipoAlertaDiscontinuidad
    fila_origen: int | None
    fecha_anterior: date | None
    fecha_actual: date | None
    saldo_esperado: Decimal | None
    saldo_real: Decimal | None
    diferencia: Decimal | None
    mensaje: str


def _ordenar_cronologicamente(
    registros: Sequence[RegistroMovimientoCrudo],
) -> list[RegistroMovimientoCrudo]:
    """Preserva el orden interno del banco y solo invierte si el archivo viene descendente."""
    if len(registros) < 2:
        return list(registros)

    fechas = [r.fecha_operacion for r in registros if r.fecha_operacion is not None]
    if len(fechas) >= 2 and fechas[0] > fechas[-1]:
        return list(reversed(registros))
    return list(registros)


def detectar_discontinuidades(
    registros_validos: Sequence[RegistroMovimientoCrudo],
    *,
    ultimo_movimiento_historico: tuple[date, Decimal | None] | None = None,
    max_dias_hueco: int = 35,
) -> list[AlertaDiscontinuidad]:
    """Comprueba continuidad de saldos y huecos temporales en un conjunto de registros."""
    if not registros_validos:
        return []

    ordenados = _ordenar_cronologicamente(registros_validos)
    alertas: list[AlertaDiscontinuidad] = []

    # 1. Continuidad contra el último movimiento ya persistido en base de datos.
    if ultimo_movimiento_historico is not None:
        ultima_fecha_bd, ultimo_saldo_bd = ultimo_movimiento_historico
        primero = ordenados[0]
        assert primero.fecha_operacion is not None
        assert primero.importe is not None

        if primero.fecha_operacion >= ultima_fecha_bd:
            dias_hueco = (primero.fecha_operacion - ultima_fecha_bd).days
            if dias_hueco > max_dias_hueco:
                alertas.append(
                    AlertaDiscontinuidad(
                        tipo="HUECO_TEMPORAL",
                        fila_origen=primero.fila_origen,
                        fecha_anterior=ultima_fecha_bd,
                        fecha_actual=primero.fecha_operacion,
                        saldo_esperado=None,
                        saldo_real=primero.saldo,
                        diferencia=None,
                        mensaje=(
                            f"Hueco temporal de {dias_hueco} días entre el último movimiento "
                            f"en BD ({ultima_fecha_bd}) y el nuevo lote ({primero.fecha_operacion})."
                        ),
                    )
                )

            if ultimo_saldo_bd is not None and primero.saldo is not None:
                saldo_esperado = ultimo_saldo_bd + primero.importe
                if saldo_esperado != primero.saldo:
                    diferencia = primero.saldo - saldo_esperado
                    alertas.append(
                        AlertaDiscontinuidad(
                            tipo="SALTO_SALDO_HISTORICO",
                            fila_origen=primero.fila_origen,
                            fecha_anterior=ultima_fecha_bd,
                            fecha_actual=primero.fecha_operacion,
                            saldo_esperado=saldo_esperado,
                            saldo_real=primero.saldo,
                            diferencia=diferencia,
                            mensaje=(
                                f"Discontinuidad de saldo frente al histórico en fila "
                                f"{primero.fila_origen}: esperado {saldo_esperado:.2f} €, "
                                f"recibido {primero.saldo:.2f} € (diferencia {diferencia:+.2f} €)."
                            ),
                        )
                    )

    # 2. Continuidad interna entre filas consecutivas del propio extracto.
    for anterior, actual in zip(ordenados, ordenados[1:]):
        assert anterior.fecha_operacion is not None
        assert actual.fecha_operacion is not None
        assert actual.importe is not None

        dias_entre_filas = (actual.fecha_operacion - anterior.fecha_operacion).days
        if dias_entre_filas > max_dias_hueco:
            alertas.append(
                AlertaDiscontinuidad(
                    tipo="HUECO_TEMPORAL",
                    fila_origen=actual.fila_origen,
                    fecha_anterior=anterior.fecha_operacion,
                    fecha_actual=actual.fecha_operacion,
                    saldo_esperado=None,
                    saldo_real=actual.saldo,
                    diferencia=None,
                    mensaje=(
                        f"Hueco temporal interno de {dias_entre_filas} días entre "
                        f"{anterior.fecha_operacion} y {actual.fecha_operacion} "
                        f"(fila {actual.fila_origen})."
                    ),
                )
            )

        if anterior.saldo is not None and actual.saldo is not None:
            saldo_esperado = anterior.saldo + actual.importe
            if saldo_esperado != actual.saldo:
                diferencia = actual.saldo - saldo_esperado
                alertas.append(
                    AlertaDiscontinuidad(
                        tipo="SALTO_SALDO_INTERNO",
                        fila_origen=actual.fila_origen,
                        fecha_anterior=anterior.fecha_operacion,
                        fecha_actual=actual.fecha_operacion,
                        saldo_esperado=saldo_esperado,
                        saldo_real=actual.saldo,
                        diferencia=diferencia,
                        mensaje=(
                            f"Salto de saldo interno en fila {actual.fila_origen}: "
                            f"esperado {saldo_esperado:.2f} €, recibido {actual.saldo:.2f} € "
                            f"(diferencia {diferencia:+.2f} €)."
                        ),
                    )
                )

    return alertas
