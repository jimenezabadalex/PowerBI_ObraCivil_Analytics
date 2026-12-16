"""Módulo ETL incremental (ingesta, normalización, deduplicación, discontinuidades y validación)."""

from obra_civil.etl.deduplication import (
    RegistroEvaluadoDuplicado,
    calcular_clave_natural_suave,
    calcular_hash_movimiento,
    evaluar_duplicados,
)
from obra_civil.etl.discontinuities import AlertaDiscontinuidad, detectar_discontinuidades
from obra_civil.etl.normalization import (
    determinar_tipo_flujo,
    extraer_contraparte,
    normalizar_texto,
    parsear_decimal,
    parsear_fecha,
)
from obra_civil.etl.readers import (
    PerfilImportacion,
    RegistroMovimientoCrudo,
    ResultadoLectura,
    leer_archivo_movimientos,
)
from obra_civil.etl.validation import MetricasLote, validar_coherencia_metricas

__all__ = [
    "AlertaDiscontinuidad",
    "MetricasLote",
    "PerfilImportacion",
    "RegistroEvaluadoDuplicado",
    "RegistroMovimientoCrudo",
    "ResultadoLectura",
    "calcular_clave_natural_suave",
    "calcular_hash_movimiento",
    "detectar_discontinuidades",
    "determinar_tipo_flujo",
    "evaluar_duplicados",
    "extraer_contraparte",
    "leer_archivo_movimientos",
    "normalizar_texto",
    "parsear_decimal",
    "parsear_fecha",
    "validar_coherencia_metricas",
]
