"""Métricas estructuradas de calidad y comprobaciones de coherencia de lote."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class MetricasLote:
    """Resumen cuantitativo de calidad, deduplicación y clasificación de una importación."""

    total_filas: int
    filas_validas: int
    filas_con_errores: int
    nuevos: int
    existentes: int
    posibles_duplicados: int
    alertas_discontinuidad: int
    ingresos: int
    gastos: int
    neutros: int
    clasificados_auto: int
    ambiguos: int
    sin_clasificar: int
    fecha_min: date | None
    fecha_max: date | None

    @property
    def porcentaje_clasificado(self) -> float:
        if self.nuevos == 0:
            return 0.0
        return round(self.clasificados_auto / self.nuevos * 100.0, 2)


def validar_coherencia_metricas(metricas: MetricasLote) -> None:
    """Verifica invariantes aritméticos básicos del resumen del lote."""
    if metricas.filas_validas + metricas.filas_con_errores != metricas.total_filas:
        raise ValueError(
            "Incoherencia en métricas: filas_validas + filas_con_errores != total_filas."
        )

    if metricas.nuevos + metricas.existentes != metricas.filas_validas:
        raise ValueError(
            "Incoherencia en métricas: nuevos + existentes != filas_validas."
        )

    if metricas.ingresos + metricas.gastos + metricas.neutros != metricas.filas_validas:
        raise ValueError(
            "Incoherencia en métricas: ingresos + gastos + neutros != filas_validas."
        )

    if metricas.clasificados_auto + metricas.ambiguos + metricas.sin_clasificar != metricas.nuevos:
        raise ValueError(
            "Incoherencia en métricas: auto + ambiguos + sin_clasificar != nuevos."
        )
