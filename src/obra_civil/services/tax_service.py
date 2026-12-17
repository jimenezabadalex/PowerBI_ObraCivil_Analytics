"""Servicios transaccionales de estimaciones fiscales orientativas.

Principio obligatorio (GEMINI.md §12):
Las estimaciones fiscales NUNCA sustituyen declaraciones tributarias oficiales ni
asumen tipos impositivos o deducibilidades sin supuestos documentados por el usuario.
Todo registro se almacena explícitamente con `es_estimacion = True`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from obra_civil.db.models.auditoria import AuditoriaEvento
from obra_civil.db.models.enums import (
    EstadoEstimacionFiscal,
    OrigenAuditoria,
    PeriodoFiscal,
)
from obra_civil.db.models.fiscalidad import (
    EstimacionFiscal,
    EstimacionFiscalMovimiento,
)
from obra_civil.db.models.tesoreria import MovimientoBancario

CERO = Decimal("0.00")
DOS_DECIMALES = Decimal("0.01")


@dataclass(frozen=True)
class ResumenEstimacionFiscal:
    """Estimación fiscal orientativa comparada con los movimientos reales de tesorería enlazados."""

    estimacion: EstimacionFiscal
    flujo_caja_asociado: Decimal  # Negativo = pagos efectuados, positivo = devoluciones recibidas
    impacto_neto_pagado: Decimal  # Positivo = neto pagado en caja (-flujo_caja_asociado)
    desviacion_estimado_vs_pagado: Decimal


def _q2(valor: Decimal) -> Decimal:
    return Decimal(valor).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)


def crear_estimacion_fiscal(
    session: Session,
    *,
    ejercicio: int,
    periodo: PeriodoFiscal,
    modelo_fiscal: str,
    base_calculo_estimada: Decimal,
    cuota_estimada: Decimal,
    supuestos_calculo: str,
    estado: EstadoEstimacionFiscal = EstadoEstimacionFiscal.ESTIMACION_BORRADOR,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> EstimacionFiscal:
    """Registra una estimación tributaria interna exigiendo supuestos explícitos."""
    if not (2000 <= ejercicio <= 2100):
        raise ValueError(f"Ejercicio fiscal fuera de rango válido (2000-2100): {ejercicio}")

    modelo_norm = modelo_fiscal.strip().upper()
    supuestos_limpios = supuestos_calculo.strip()
    if not modelo_norm:
        raise ValueError("El modelo fiscal orientativo (ej. 303, 111, 200) es obligatorio.")
    if not supuestos_limpios:
        raise ValueError(
            "Debe documentar los supuestos de cálculo de la estimación fiscal "
            "(tipos aplicados, criterios de deducibilidad o referencia de asesoría)."
        )

    base = _q2(base_calculo_estimada)
    cuota = _q2(cuota_estimada)

    try:
        estimacion = EstimacionFiscal(
            ejercicio=ejercicio,
            periodo=periodo,
            modelo_fiscal=modelo_norm,
            es_estimacion=True,  # Invariante obligatorio: nunca declaración oficial.
            base_calculo_estimada=base,
            cuota_estimada=cuota,
            supuestos_calculo=supuestos_limpios,
            estado=estado,
        )
        session.add(estimacion)
        session.flush()

        session.add(
            AuditoriaEvento(
                entidad="estimaciones_fiscales",
                entidad_id=estimacion.id,
                accion="CREAR_ESTIMACION_FISCAL",
                detalle_json=json.dumps(
                    {
                        "ejercicio": ejercicio,
                        "periodo": periodo.value,
                        "modelo_fiscal": modelo_norm,
                        "cuota_estimada": f"{cuota:.2f}",
                        "es_estimacion": True,
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return estimacion
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def actualizar_estimacion_fiscal(
    session: Session,
    *,
    estimacion_id: int,
    estado: EstadoEstimacionFiscal | None = None,
    base_calculo_estimada: Decimal | None = None,
    cuota_estimada: Decimal | None = None,
    supuestos_calculo: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> EstimacionFiscal:
    estimacion = session.get(EstimacionFiscal, estimacion_id)
    if estimacion is None:
        raise ValueError(f"No existe la estimación fiscal con id={estimacion_id}.")

    if supuestos_calculo is not None and not supuestos_calculo.strip():
        raise ValueError("Los supuestos de cálculo de una estimación fiscal no pueden quedar vacíos.")

    try:
        if estado is not None:
            estimacion.estado = estado
        if base_calculo_estimada is not None:
            estimacion.base_calculo_estimada = _q2(base_calculo_estimada)
        if cuota_estimada is not None:
            estimacion.cuota_estimada = _q2(cuota_estimada)
        if supuestos_calculo is not None:
            estimacion.supuestos_calculo = supuestos_calculo.strip()
        estimacion.es_estimacion = True

        session.add(
            AuditoriaEvento(
                entidad="estimaciones_fiscales",
                entidad_id=estimacion.id,
                accion="ACTUALIZAR_ESTIMACION_FISCAL",
                detalle_json=json.dumps(
                    {
                        "estado": estimacion.estado.value,
                        "cuota_estimada": f"{Decimal(estimacion.cuota_estimada):.2f}",
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return estimacion
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def vincular_movimiento_fiscal(
    session: Session,
    *,
    estimacion_id: int,
    movimiento_id: int,
    importe_asignado: Decimal | None = None,
    notas: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> EstimacionFiscalMovimiento:
    """Asocia un pago o devolución fiscal en banco con el periodo tributario estimado."""
    estimacion = session.get(EstimacionFiscal, estimacion_id)
    if estimacion is None:
        raise ValueError(f"No existe la estimación fiscal con id={estimacion_id}.")

    movimiento = session.get(MovimientoBancario, movimiento_id)
    if movimiento is None:
        raise ValueError(f"No existe el movimiento bancario con id={movimiento_id}.")

    dup = session.scalar(
        select(EstimacionFiscalMovimiento.id).where(
            EstimacionFiscalMovimiento.estimacion_id == estimacion.id,
            EstimacionFiscalMovimiento.movimiento_id == movimiento.id,
        )
    )
    if dup is not None:
        raise ValueError("Ese movimiento ya está vinculado a la estimación fiscal indicada.")

    importe = _q2(importe_asignado if importe_asignado is not None else Decimal(movimiento.importe))
    if importe == CERO:
        raise ValueError("El importe asignado al periodo fiscal no puede ser cero.")

    try:
        vinculo = EstimacionFiscalMovimiento(
            estimacion_id=estimacion.id,
            movimiento_id=movimiento.id,
            importe_asignado=importe,
            notas=notas.strip() if notas else None,
        )
        session.add(vinculo)
        session.flush()

        session.add(
            AuditoriaEvento(
                entidad="estimacion_fiscal_movimientos",
                entidad_id=vinculo.id,
                accion="VINCULAR_MOVIMIENTO_FISCAL",
                detalle_json=json.dumps(
                    {
                        "estimacion_id": estimacion.id,
                        "movimiento_id": movimiento.id,
                        "importe_asignado": f"{importe:.2f}",
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return vinculo
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def desvincular_movimiento_fiscal(
    session: Session,
    *,
    vinculo_id: int,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> None:
    vinculo = session.get(EstimacionFiscalMovimiento, vinculo_id)
    if vinculo is None:
        raise ValueError(f"No existe el vínculo fiscal con id={vinculo_id}.")

    detalle = {
        "estimacion_id": vinculo.estimacion_id,
        "movimiento_id": vinculo.movimiento_id,
    }
    try:
        session.delete(vinculo)
        session.add(
            AuditoriaEvento(
                entidad="estimacion_fiscal_movimientos",
                entidad_id=vinculo_id,
                accion="DESVINCULAR_MOVIMIENTO_FISCAL",
                detalle_json=json.dumps(detalle, ensure_ascii=False),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def listar_estimaciones_con_resumen(
    session: Session,
    *,
    ejercicio: int | None = None,
    modelo_fiscal: str | None = None,
) -> list[ResumenEstimacionFiscal]:
    consulta = (
        select(EstimacionFiscal)
        .options(joinedload(EstimacionFiscal.movimientos_asociados))
        .order_by(
            desc(EstimacionFiscal.ejercicio),
            EstimacionFiscal.periodo.asc(),
            EstimacionFiscal.modelo_fiscal.asc(),
        )
    )
    if ejercicio is not None:
        consulta = consulta.where(EstimacionFiscal.ejercicio == ejercicio)
    if modelo_fiscal and modelo_fiscal.strip():
        consulta = consulta.where(
            EstimacionFiscal.modelo_fiscal == modelo_fiscal.strip().upper()
        )

    estimaciones = list(session.scalars(consulta).unique().all())
    resumenes: list[ResumenEstimacionFiscal] = []
    for est in estimaciones:
        flujo_caja = _q2(sum((Decimal(v.importe_asignado) for v in est.movimientos_asociados), CERO))
        # En banco, los pagos fiscales son negativos; en estimación positiva = a ingresar.
        impacto_neto_pagado = _q2(-flujo_caja)
        desviacion = _q2(Decimal(est.cuota_estimada) - impacto_neto_pagado)
        resumenes.append(
            ResumenEstimacionFiscal(
                estimacion=est,
                flujo_caja_asociado=flujo_caja,
                impacto_neto_pagado=impacto_neto_pagado,
                desviacion_estimado_vs_pagado=desviacion,
            )
        )
    return resumenes


def listar_vinculos_fiscales(
    session: Session,
    *,
    estimacion_id: int | None = None,
) -> list[EstimacionFiscalMovimiento]:
    consulta = (
        select(EstimacionFiscalMovimiento)
        .options(
            joinedload(EstimacionFiscalMovimiento.estimacion),
            joinedload(EstimacionFiscalMovimiento.movimiento),
        )
        .order_by(desc(EstimacionFiscalMovimiento.id))
    )
    if estimacion_id is not None:
        consulta = consulta.where(EstimacionFiscalMovimiento.estimacion_id == estimacion_id)
    return list(session.scalars(consulta).all())
