"""Cálculo de huellas deterministas (SHA-256) y detección de duplicados.

Distingue entre:
- Movimiento ya existente en base de datos (mismo `hash_deduplicacion`): se omite
  para garantizar la idempotencia del proceso.
- Posible duplicado: filas con misma clave natural dentro del mismo extracto o
  coincidencia sospechosa de fecha+importe+concepto frente al histórico con distinto
  apunte/saldo, que se señalan en vista previa para revisión del supervisor.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Sequence

from obra_civil.etl.readers import RegistroMovimientoCrudo


@dataclass(frozen=True)
class RegistroEvaluadoDuplicado:
    """Movimiento válido enriquecido con su huella única y estado de deduplicación."""

    registro: RegistroMovimientoCrudo
    hash_deduplicacion: str
    ya_existe_en_bd: bool
    posible_duplicado: bool
    motivo_duplicado: str | None = None


def calcular_clave_natural_suave(
    fecha_operacion: date,
    importe: Decimal,
    concepto_normalizado: str,
) -> tuple[date, Decimal, str]:
    """Clave suave para alertar de posibles duplicados con distinto saldo o apunte."""
    return (fecha_operacion, importe, concepto_normalizado)


def calcular_hash_movimiento(
    *,
    cuenta_codigo: str,
    fecha_operacion: date,
    importe: Decimal,
    saldo: Decimal | None,
    concepto_normalizado: str,
    nro_apunte: str | None,
    ocurrencia_en_lote: int = 1,
) -> str:
    """Genera una huella SHA-256 determinista para un movimiento bancario.

    Incluir `ocurrencia_en_lote` permite diferenciar dos operaciones legítimas
    idénticas en el mismo día cuando el banco no informa `nro_apunte` ni saldo
    diferenciado, manteniendo la idempotencia si el mismo archivo se reimporta.
    """
    partes = [
        cuenta_codigo.strip().upper(),
        fecha_operacion.isoformat(),
        f"{importe:.2f}",
        f"{saldo:.2f}" if saldo is not None else "SIN_SALDO",
        concepto_normalizado,
        (nro_apunte or "").strip().upper(),
        str(ocurrencia_en_lote),
    ]
    carga = "|".join(partes).encode("utf-8")
    return hashlib.sha256(carga).hexdigest()


def evaluar_duplicados(
    *,
    cuenta_codigo: str,
    registros_validos: Sequence[RegistroMovimientoCrudo],
    hashes_existentes: set[str],
    claves_suaves_existentes: set[tuple[date, Decimal, str]] | None = None,
) -> list[RegistroEvaluadoDuplicado]:
    """Calcula huellas de deduplicación y clasifica cada registro frente al histórico."""
    claves_existentes = claves_suaves_existentes or set()
    contador_base: Counter[tuple[object, ...]] = Counter()
    resultados: list[RegistroEvaluadoDuplicado] = []

    for registro in registros_validos:
        assert registro.fecha_operacion is not None
        assert registro.importe is not None

        clave_base = (
            cuenta_codigo.strip().upper(),
            registro.fecha_operacion,
            registro.importe,
            registro.saldo,
            registro.concepto_normalizado,
            (registro.nro_apunte or "").strip().upper(),
        )
        contador_base[clave_base] += 1
        ocurrencia = contador_base[clave_base]

        huella = calcular_hash_movimiento(
            cuenta_codigo=cuenta_codigo,
            fecha_operacion=registro.fecha_operacion,
            importe=registro.importe,
            saldo=registro.saldo,
            concepto_normalizado=registro.concepto_normalizado,
            nro_apunte=registro.nro_apunte,
            ocurrencia_en_lote=ocurrencia,
        )

        ya_existe = huella in hashes_existentes
        posible_duplicado = False
        motivo: str | None = None

        if not ya_existe:
            if ocurrencia > 1:
                posible_duplicado = True
                motivo = (
                    f"Movimiento repetido dentro del mismo archivo (ocurrencia #{ocurrencia})."
                )
            else:
                clave_suave = calcular_clave_natural_suave(
                    registro.fecha_operacion,
                    registro.importe,
                    registro.concepto_normalizado,
                )
                if clave_suave in claves_existentes:
                    posible_duplicado = True
                    motivo = (
                        "Coincide en fecha, importe y concepto con un movimiento ya registrado "
                        "(difiere en saldo o número de apunte)."
                    )

        resultados.append(
            RegistroEvaluadoDuplicado(
                registro=registro,
                hash_deduplicacion=huella,
                ya_existe_en_bd=ya_existe,
                posible_duplicado=posible_duplicado,
                motivo_duplicado=motivo,
            )
        )

    return resultados
