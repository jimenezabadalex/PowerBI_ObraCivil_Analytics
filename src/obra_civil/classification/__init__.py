"""Motor de clasificación por reglas con prioridad, ambigüedad y revisión manual."""

from obra_civil.classification.engine import (
    ReglaDefinicion,
    ResultadoClasificacion,
    clasificar_movimiento,
    validar_patron_regla,
)

__all__ = [
    "ReglaDefinicion",
    "ResultadoClasificacion",
    "clasificar_movimiento",
    "validar_patron_regla",
]
