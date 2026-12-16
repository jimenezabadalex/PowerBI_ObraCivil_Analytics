"""Servicio transaccional de clasificación automática y revisión manual.

Garantiza que ningún proceso automático sobrescriba movimientos marcados con
`revisado_manual = True` y registra trazabilidad en `auditoria_eventos`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from obra_civil.classification.engine import (
    ReglaDefinicion,
    clasificar_movimiento,
)
from obra_civil.db.models.auditoria import AuditoriaEvento
from obra_civil.db.models.common import ahora_utc_naive
from obra_civil.db.models.enums import EstadoClasificacion, OrigenAuditoria
from obra_civil.db.models.tesoreria import (
    Categoria,
    Contraparte,
    MovimientoBancario,
    ReglaClasificacion,
)


@dataclass(frozen=True)
class ResultadoReclasificacion:
    """Resumen cuantitativo de una ejecución de reclasificación automática."""

    evaluados: int
    actualizados: int
    protegidos_manual: int
    auto: int
    ambiguos: int
    sin_clasificar: int


def cargar_reglas_activas(session: Session) -> list[ReglaDefinicion]:
    """Lee desde base de datos las reglas activas junto con el nombre de su categoría."""
    consulta = (
        select(ReglaClasificacion)
        .options(joinedload(ReglaClasificacion.categoria))
        .where(ReglaClasificacion.activa.is_(True))
        .order_by(ReglaClasificacion.prioridad.asc(), ReglaClasificacion.id.asc())
    )
    reglas_orm = session.scalars(consulta).all()

    return [
        ReglaDefinicion(
            id=regla.id,
            categoria_id=regla.categoria_id,
            categoria_nombre=regla.categoria.nombre,
            patron=regla.patron,
            patron_normalizado=regla.patron_normalizado,
            tipo_coincidencia=regla.tipo_coincidencia,
            direccion_movimiento=regla.direccion_movimiento,
            prioridad=regla.prioridad,
            activa=regla.activa,
        )
        for regla in reglas_orm
        if regla.categoria is not None and regla.categoria.activa
    ]


def reclasificar_automaticos(
    session: Session,
    *,
    cuenta_id: int | None = None,
    solo_pendientes: bool = False,
    origen: OrigenAuditoria = OrigenAuditoria.ETL,
    auto_commit: bool = True,
) -> ResultadoReclasificacion:
    """Reevalúa reglas sobre movimientos NO revisados manualmente.

    Los registros con `revisado_manual = True` quedan protegidos y jamás son
    alterados por este servicio.
    """
    reglas = cargar_reglas_activas(session)

    consulta_base = select(MovimientoBancario)
    if cuenta_id is not None:
        consulta_base = consulta_base.where(MovimientoBancario.cuenta_id == cuenta_id)

    protegidos_manual = len(
        session.scalars(
            consulta_base.where(MovimientoBancario.revisado_manual.is_(True))
        ).all()
    )

    consulta_objetivo = consulta_base.where(MovimientoBancario.revisado_manual.is_(False))
    if solo_pendientes:
        consulta_objetivo = consulta_objetivo.where(
            MovimientoBancario.estado_clasificacion.in_(
                [EstadoClasificacion.SIN_CLASIFICAR, EstadoClasificacion.AMBIGUO]
            )
        )

    movimientos = session.scalars(consulta_objetivo).all()

    actualizados = 0
    conteo_auto = 0
    conteo_ambiguos = 0
    conteo_sin = 0

    try:
        for movimiento in movimientos:
            resultado = clasificar_movimiento(
                concepto_original=movimiento.concepto_original,
                concepto_normalizado=movimiento.concepto_normalizado,
                tipo_flujo=movimiento.tipo_flujo,
                reglas=reglas,
            )

            if resultado.estado == EstadoClasificacion.AUTO:
                conteo_auto += 1
            elif resultado.estado == EstadoClasificacion.AMBIGUO:
                conteo_ambiguos += 1
            else:
                conteo_sin += 1

            cambio = (
                movimiento.categoria_id != resultado.categoria_id
                or movimiento.regla_aplicada_id != resultado.regla_aplicada_id
                or movimiento.estado_clasificacion != resultado.estado
            )
            if cambio:
                movimiento.categoria_id = resultado.categoria_id
                movimiento.regla_aplicada_id = resultado.regla_aplicada_id
                movimiento.estado_clasificacion = resultado.estado
                actualizados += 1

        resumen = ResultadoReclasificacion(
            evaluados=len(movimientos),
            actualizados=actualizados,
            protegidos_manual=protegidos_manual,
            auto=conteo_auto,
            ambiguos=conteo_ambiguos,
            sin_clasificar=conteo_sin,
        )

        session.add(
            AuditoriaEvento(
                entidad="movimientos_bancarios",
                entidad_id=cuenta_id,
                accion="RECLASIFICACION_AUTOMATICA",
                detalle_json=json.dumps(
                    {
                        "cuenta_id": cuenta_id,
                        "solo_pendientes": solo_pendientes,
                        "evaluados": resumen.evaluados,
                        "actualizados": resumen.actualizados,
                        "protegidos_manual": resumen.protegidos_manual,
                        "auto": resumen.auto,
                        "ambiguos": resumen.ambiguos,
                        "sin_clasificar": resumen.sin_clasificar,
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )

        session.flush()
        if auto_commit:
            session.commit()

        return resumen
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def aplicar_revision_manual(
    session: Session,
    *,
    movimiento_id: int,
    categoria_id: int,
    contraparte_id: int | None = None,
    notas: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> MovimientoBancario:
    """Asigna manualmente categoría (y opcionalmente contraparte) bloqueando futuras reglas."""
    movimiento = session.get(MovimientoBancario, movimiento_id)
    if movimiento is None:
        raise ValueError(f"No existe el movimiento bancario con id={movimiento_id}.")

    categoria = session.get(Categoria, categoria_id)
    if categoria is None or not categoria.activa:
        raise ValueError(f"La categoría id={categoria_id} no existe o está inactiva.")

    if contraparte_id is not None:
        contraparte = session.get(Contraparte, contraparte_id)
        if contraparte is None:
            raise ValueError(f"No existe la contraparte con id={contraparte_id}.")

    estado_anterior = {
        "categoria_id": movimiento.categoria_id,
        "contraparte_id": movimiento.contraparte_id,
        "estado_clasificacion": movimiento.estado_clasificacion.value,
        "revisado_manual": movimiento.revisado_manual,
    }

    try:
        movimiento.categoria_id = categoria_id
        if contraparte_id is not None:
            movimiento.contraparte_id = contraparte_id
        movimiento.regla_aplicada_id = None
        movimiento.estado_clasificacion = EstadoClasificacion.REVISADO_MANUAL
        movimiento.revisado_manual = True
        movimiento.revisado_at = ahora_utc_naive()
        if notas is not None:
            movimiento.notas = notas

        session.add(
            AuditoriaEvento(
                entidad="movimientos_bancarios",
                entidad_id=movimiento.id,
                accion="REVISION_MANUAL",
                detalle_json=json.dumps(
                    {
                        "antes": estado_anterior,
                        "despues": {
                            "categoria_id": movimiento.categoria_id,
                            "contraparte_id": movimiento.contraparte_id,
                            "estado_clasificacion": movimiento.estado_clasificacion.value,
                            "revisado_manual": movimiento.revisado_manual,
                        },
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )

        session.flush()
        if auto_commit:
            session.commit()

        return movimiento
    except Exception:
        if auto_commit:
            session.rollback()
        raise
