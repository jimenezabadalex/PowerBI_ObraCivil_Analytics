"""Motor puro de clasificación por reglas con prioridad y detección de ambigüedades.

Principios obligatorios (GEMINI.md §11 y §12):
- Evalúa únicamente reglas activas compatibles con la dirección del movimiento.
- Prioridad numérica estricta (menor valor entero = mayor prioridad).
- Si dos o más reglas de distinta categoría empatan en la mejor prioridad, el
  movimiento se marca como `AMBIGUO` y pasa a revisión manual.
- No existe fallback automático para ingresos positivos: si no coincide ninguna
  regla, el movimiento pasa a `SIN_CLASIFICAR` (evita mezclar clientes con
  subvenciones, préstamos o devoluciones fiscales).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from obra_civil.db.models.enums import (
    DireccionMovimiento,
    EstadoClasificacion,
    TipoCoincidenciaRegla,
    TipoFlujo,
)
from obra_civil.etl.normalization import normalizar_texto


@dataclass(frozen=True)
class ReglaDefinicion:
    """Representación inmutable en memoria de una regla de clasificación."""

    id: int
    categoria_id: int
    categoria_nombre: str
    patron: str
    patron_normalizado: str
    tipo_coincidencia: TipoCoincidenciaRegla
    direccion_movimiento: DireccionMovimiento
    prioridad: int
    activa: bool = True


@dataclass(frozen=True)
class ResultadoClasificacion:
    """Resultado trazable de evaluar un movimiento frente al conjunto de reglas."""

    estado: EstadoClasificacion
    categoria_id: int | None
    categoria_nombre: str | None
    regla_aplicada_id: int | None
    reglas_coincidentes_ids: tuple[int, ...] = ()
    motivo: str | None = None


def validar_patron_regla(
    patron: str,
    tipo_coincidencia: TipoCoincidenciaRegla,
) -> str:
    """Valida el patrón de una regla y devuelve su forma normalizada lista para persistir."""
    patron_limpio = patron.strip()
    if not patron_limpio:
        raise ValueError("El patrón de la regla no puede estar vacío.")

    if tipo_coincidencia == TipoCoincidenciaRegla.REGEX:
        try:
            re.compile(patron_limpio, re.IGNORECASE)
        except re.error as exc:
            raise ValueError(f"Expresión regular inválida en regla ({patron_limpio!r}): {exc}") from exc
        return patron_limpio

    normalizado = normalizar_texto(patron_limpio)
    if not normalizado:
        raise ValueError(
            f"El patrón {patron_limpio!r} no contiene caracteres alfanuméricos tras normalizar."
        )
    return normalizado


def _direccion_compatible(
    direccion_regla: DireccionMovimiento,
    tipo_flujo: TipoFlujo,
) -> bool:
    if direccion_regla == DireccionMovimiento.AMBOS:
        return True
    if direccion_regla == DireccionMovimiento.INGRESO:
        return tipo_flujo == TipoFlujo.INGRESO
    if direccion_regla == DireccionMovimiento.GASTO:
        return tipo_flujo == TipoFlujo.GASTO
    return False


def _regla_coincide(
    regla: ReglaDefinicion,
    concepto_original: str,
    concepto_normalizado: str,
) -> bool:
    if regla.tipo_coincidencia == TipoCoincidenciaRegla.CONTIENE:
        return bool(regla.patron_normalizado) and regla.patron_normalizado in concepto_normalizado

    if regla.tipo_coincidencia == TipoCoincidenciaRegla.EMPIEZA_POR:
        return bool(regla.patron_normalizado) and concepto_normalizado.startswith(
            regla.patron_normalizado
        )

    if regla.tipo_coincidencia == TipoCoincidenciaRegla.EXACTA:
        return bool(regla.patron_normalizado) and concepto_normalizado == regla.patron_normalizado

    if regla.tipo_coincidencia == TipoCoincidenciaRegla.REGEX:
        try:
            patron_compilado = re.compile(regla.patron, re.IGNORECASE)
        except re.error as exc:
            raise ValueError(
                f"Regla #{regla.id} contiene una expresión regular inválida: {exc}"
            ) from exc
        return bool(
            patron_compilado.search(concepto_original)
            or patron_compilado.search(concepto_normalizado)
        )

    return False


def clasificar_movimiento(
    *,
    concepto_original: str,
    concepto_normalizado: str,
    tipo_flujo: TipoFlujo,
    reglas: Sequence[ReglaDefinicion],
) -> ResultadoClasificacion:
    """Evalúa un movimiento frente a las reglas activas aplicando prioridad y control de ambigüedad."""
    coincidencias: list[ReglaDefinicion] = []

    for regla in reglas:
        if not regla.activa:
            continue
        if not _direccion_compatible(regla.direccion_movimiento, tipo_flujo):
            continue
        if _regla_coincide(regla, concepto_original, concepto_normalizado):
            coincidencias.append(regla)

    if not coincidencias:
        return ResultadoClasificacion(
            estado=EstadoClasificacion.SIN_CLASIFICAR,
            categoria_id=None,
            categoria_nombre=None,
            regla_aplicada_id=None,
            reglas_coincidentes_ids=(),
            motivo="Sin coincidencia con reglas activas.",
        )

    mejor_prioridad = min(regla.prioridad for regla in coincidencias)
    ganadoras = sorted(
        (regla for regla in coincidencias if regla.prioridad == mejor_prioridad),
        key=lambda regla: regla.id,
    )
    categorias_distintas = {regla.categoria_id for regla in ganadoras}

    if len(categorias_distintas) > 1:
        nombres = ", ".join(sorted({regla.categoria_nombre for regla in ganadoras}))
        return ResultadoClasificacion(
            estado=EstadoClasificacion.AMBIGUO,
            categoria_id=None,
            categoria_nombre=None,
            regla_aplicada_id=None,
            reglas_coincidentes_ids=tuple(regla.id for regla in ganadoras),
            motivo=(
                f"Coincidencia ambigua en prioridad {mejor_prioridad} entre categorías: {nombres}."
            ),
        )

    elegida = ganadoras[0]
    return ResultadoClasificacion(
        estado=EstadoClasificacion.AUTO,
        categoria_id=elegida.categoria_id,
        categoria_nombre=elegida.categoria_nombre,
        regla_aplicada_id=elegida.id,
        reglas_coincidentes_ids=tuple(regla.id for regla in ganadoras),
        motivo=None,
    )
