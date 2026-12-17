"""Servicios transaccionales para control de préstamos y subvenciones.

Respeta estrictamente las reglas financieras de GEMINI.md §12:
- Préstamos: desglose obligatorio de cuota en capital amortizado, intereses y comisiones;
  conciliación exclusiva con movimientos de `GASTO`.
- Subvenciones: separación explícita entre importe solicitado/concedido e importe
  cobrado en cuenta; conciliación exclusiva con movimientos de `INGRESO`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, joinedload

from obra_civil.db.models.auditoria import AuditoriaEvento
from obra_civil.db.models.enums import (
    EstadoCuotaPrestamo,
    EstadoPrestamo,
    EstadoSubvencion,
    OrigenAuditoria,
    TipoContraparte,
    TipoFlujo,
)
from obra_civil.db.models.financiacion import (
    Prestamo,
    PrestamoCuota,
    Subvencion,
    SubvencionCobro,
)
from obra_civil.db.models.tesoreria import Contraparte, MovimientoBancario
from obra_civil.domain.financiacion import (
    CERO,
    CUATRO_DECIMALES,
    DOS_DECIMALES,
    determinar_estado_subvencion,
    generar_cuadro_frances,
    validar_desglose_cuota,
)

TIPOS_ENTIDAD_PRESTAMO = frozenset(
    {TipoContraparte.ENTIDAD_FINANCIERA, TipoContraparte.PROVEEDOR, TipoContraparte.MIXTO}
)
TIPOS_ORGANISMO_SUBVENCION = frozenset(
    {TipoContraparte.ORGANISMO_PUBLICO, TipoContraparte.ENTIDAD_FINANCIERA, TipoContraparte.OTRO}
)


@dataclass(frozen=True)
class ResumenPrestamo:
    """Resumen financiero de un préstamo separando capital amortizado e intereses."""

    prestamo: Prestamo
    cuotas_registradas: int
    cuotas_pagadas: int
    capital_amortizado_acumulado: Decimal
    intereses_pagados_acumulados: Decimal
    comisiones_pagadas_acumuladas: Decimal
    capital_pendiente_actual: Decimal


@dataclass(frozen=True)
class ResumenSubvencion:
    """Resumen de subvención separando importe concedido frente a cobrado en tesorería."""

    subvencion: Subvencion
    importe_cobrado: Decimal
    importe_pendiente_cobro: Decimal


def _q2(valor: Decimal) -> Decimal:
    return Decimal(valor).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)


# =====================================================================
# PRÉSTAMOS Y CUOTAS
# =====================================================================


def crear_prestamo(
    session: Session,
    *,
    codigo: str,
    nombre: str,
    contraparte_id: int,
    fecha_inicio: date,
    capital_inicial: Decimal,
    tipo_interes_anual: Decimal,
    num_cuotas: int,
    activo_financiado: str | None = None,
    fecha_fin: date | None = None,
    generar_calendario: bool = False,
    fecha_primera_cuota: date | None = None,
    comision_mensual: Decimal = CERO,
    notas: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> Prestamo:
    codigo_norm = codigo.strip().upper()
    nombre_limpio = nombre.strip()
    if not codigo_norm or not nombre_limpio:
        raise ValueError("El código y el nombre del préstamo son obligatorios.")

    capital = _q2(capital_inicial)
    tasa = Decimal(tipo_interes_anual).quantize(CUATRO_DECIMALES, rounding=ROUND_HALF_UP)
    if capital <= CERO:
        raise ValueError("El capital inicial debe ser mayor que cero.")
    if tasa < Decimal("0.0000"):
        raise ValueError("El tipo de interés anual no puede ser negativo.")
    if num_cuotas <= 0:
        raise ValueError("El número de cuotas debe ser mayor que cero.")

    entidad = session.get(Contraparte, contraparte_id)
    if entidad is None or not entidad.activo:
        raise ValueError(f"La entidad contraparte id={contraparte_id} no existe o está inactiva.")
    if entidad.tipo_contraparte not in TIPOS_ENTIDAD_PRESTAMO:
        raise ValueError(
            "La contraparte de un préstamo debe ser ENTIDAD_FINANCIERA, PROVEEDOR o MIXTO."
        )

    dup = session.scalar(select(Prestamo.id).where(Prestamo.codigo == codigo_norm))
    if dup is not None:
        raise ValueError(f"Ya existe un préstamo registrado con código {codigo_norm!r}.")

    cuadro = (
        generar_cuadro_frances(
            capital_inicial=capital,
            tipo_interes_anual=tasa,
            num_cuotas=num_cuotas,
            fecha_primera_cuota=fecha_primera_cuota or fecha_inicio,
            comision_mensual=comision_mensual,
        )
        if generar_calendario
        else []
    )
    fecha_fin_final = fecha_fin or (cuadro[-1].fecha_vencimiento if cuadro else None)

    try:
        prestamo = Prestamo(
            codigo=codigo_norm,
            nombre=nombre_limpio,
            contraparte_id=entidad.id,
            activo_financiado=activo_financiado.strip() if activo_financiado else None,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin_final,
            capital_inicial=capital,
            tipo_interes_anual=tasa,
            num_cuotas=num_cuotas,
            estado=EstadoPrestamo.ACTIVO,
            notas=notas.strip() if notas else None,
        )
        session.add(prestamo)
        session.flush()

        for item in cuadro:
            session.add(
                PrestamoCuota(
                    prestamo_id=prestamo.id,
                    numero_cuota=item.numero_cuota,
                    fecha_vencimiento=item.fecha_vencimiento,
                    cuota_total=item.cuota_total,
                    capital_amortizado=item.capital_amortizado,
                    intereses=item.intereses,
                    comisiones=item.comisiones,
                    capital_pendiente_tras_cuota=item.capital_pendiente_tras_cuota,
                    estado=EstadoCuotaPrestamo.PENDIENTE,
                )
            )

        session.add(
            AuditoriaEvento(
                entidad="prestamos",
                entidad_id=prestamo.id,
                accion="CREAR_PRESTAMO",
                detalle_json=json.dumps(
                    {
                        "codigo": prestamo.codigo,
                        "capital_inicial": f"{capital:.2f}",
                        "num_cuotas": num_cuotas,
                        "cuotas_generadas": len(cuadro),
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return prestamo
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def registrar_cuota_prestamo(
    session: Session,
    *,
    prestamo_id: int,
    numero_cuota: int,
    fecha_vencimiento: date,
    cuota_total: Decimal,
    capital_amortizado: Decimal,
    intereses: Decimal,
    comisiones: Decimal = CERO,
    capital_pendiente_tras_cuota: Decimal,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> PrestamoCuota:
    prestamo = session.get(Prestamo, prestamo_id)
    if prestamo is None:
        raise ValueError(f"No existe el préstamo con id={prestamo_id}.")
    if numero_cuota <= 0:
        raise ValueError("El número de cuota debe ser mayor que cero.")

    cuota_v, cap_v, int_v, com_v = validar_desglose_cuota(
        cuota_total=cuota_total,
        capital_amortizado=capital_amortizado,
        intereses=intereses,
        comisiones=comisiones,
    )
    pend_v = _q2(capital_pendiente_tras_cuota)
    if pend_v < CERO:
        raise ValueError("El capital pendiente tras cuota no puede ser negativo.")

    dup = session.scalar(
        select(PrestamoCuota.id).where(
            PrestamoCuota.prestamo_id == prestamo.id,
            PrestamoCuota.numero_cuota == numero_cuota,
        )
    )
    if dup is not None:
        raise ValueError(f"Ya existe la cuota #{numero_cuota} para el préstamo {prestamo.codigo}.")

    try:
        cuota = PrestamoCuota(
            prestamo_id=prestamo.id,
            numero_cuota=numero_cuota,
            fecha_vencimiento=fecha_vencimiento,
            cuota_total=cuota_v,
            capital_amortizado=cap_v,
            intereses=int_v,
            comisiones=com_v,
            capital_pendiente_tras_cuota=pend_v,
            estado=EstadoCuotaPrestamo.PENDIENTE,
        )
        session.add(cuota)
        session.flush()

        session.add(
            AuditoriaEvento(
                entidad="prestamo_cuotas",
                entidad_id=cuota.id,
                accion="REGISTRAR_CUOTA_PRESTAMO",
                detalle_json=json.dumps(
                    {
                        "prestamo_id": prestamo.id,
                        "numero_cuota": numero_cuota,
                        "cuota_total": f"{cuota_v:.2f}",
                        "capital_amortizado": f"{cap_v:.2f}",
                        "intereses": f"{int_v:.2f}",
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return cuota
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def _recalcular_estado_prestamo(session: Session, prestamo: Prestamo) -> None:
    if prestamo.estado == EstadoPrestamo.CANCELADO:
        return
    amortizado = session.scalar(
        select(func.coalesce(func.sum(PrestamoCuota.capital_amortizado), 0)).where(
            PrestamoCuota.prestamo_id == prestamo.id,
            PrestamoCuota.estado.in_([EstadoCuotaPrestamo.PAGADA, EstadoCuotaPrestamo.CONCILIADA]),
        )
    )
    if _q2(Decimal(amortizado or 0)) >= _q2(Decimal(prestamo.capital_inicial)):
        prestamo.estado = EstadoPrestamo.AMORTIZADO
    else:
        prestamo.estado = EstadoPrestamo.ACTIVO


def conciliar_cuota_con_movimiento(
    session: Session,
    *,
    cuota_id: int,
    movimiento_id: int,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> PrestamoCuota:
    """Enlaza el pago de una cuota de préstamo con su movimiento bancario de GASTO."""
    cuota = session.get(PrestamoCuota, cuota_id)
    if cuota is None:
        raise ValueError(f"No existe la cuota de préstamo con id={cuota_id}.")
    if cuota.movimiento_id is not None:
        raise ValueError("Esta cuota ya está conciliada con un movimiento bancario.")

    movimiento = session.get(MovimientoBancario, movimiento_id)
    if movimiento is None:
        raise ValueError(f"No existe el movimiento bancario con id={movimiento_id}.")
    if movimiento.tipo_flujo != TipoFlujo.GASTO or Decimal(movimiento.importe) >= CERO:
        raise ValueError("Una cuota de préstamo solo puede conciliarse con un movimiento de GASTO.")

    ya_usado = session.scalar(
        select(PrestamoCuota.id).where(PrestamoCuota.movimiento_id == movimiento.id)
    )
    if ya_usado is not None:
        raise ValueError("Ese movimiento bancario ya está vinculado a otra cuota de préstamo.")

    prestamo = session.get(Prestamo, cuota.prestamo_id)
    assert prestamo is not None

    try:
        cuota.movimiento_id = movimiento.id
        cuota.estado = EstadoCuotaPrestamo.CONCILIADA
        if movimiento.contraparte_id is None:
            movimiento.contraparte_id = prestamo.contraparte_id

        session.flush()
        _recalcular_estado_prestamo(session, prestamo)

        session.add(
            AuditoriaEvento(
                entidad="prestamo_cuotas",
                entidad_id=cuota.id,
                accion="CONCILIAR_CUOTA_PRESTAMO",
                detalle_json=json.dumps(
                    {
                        "prestamo_id": prestamo.id,
                        "numero_cuota": cuota.numero_cuota,
                        "movimiento_id": movimiento.id,
                        "capital_amortizado": f"{Decimal(cuota.capital_amortizado):.2f}",
                        "intereses": f"{Decimal(cuota.intereses):.2f}",
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return cuota
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def desconciliar_cuota_prestamo(
    session: Session,
    *,
    cuota_id: int,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> PrestamoCuota:
    cuota = session.get(PrestamoCuota, cuota_id)
    if cuota is None:
        raise ValueError(f"No existe la cuota de préstamo con id={cuota_id}.")
    if cuota.movimiento_id is None:
        raise ValueError("La cuota indicada no tiene ningún movimiento conciliado.")

    prestamo = session.get(Prestamo, cuota.prestamo_id)
    assert prestamo is not None
    mov_anterior = cuota.movimiento_id

    try:
        cuota.movimiento_id = None
        cuota.estado = EstadoCuotaPrestamo.PENDIENTE
        session.flush()
        _recalcular_estado_prestamo(session, prestamo)

        session.add(
            AuditoriaEvento(
                entidad="prestamo_cuotas",
                entidad_id=cuota.id,
                accion="DESCONCILIAR_CUOTA_PRESTAMO",
                detalle_json=json.dumps(
                    {"prestamo_id": prestamo.id, "movimiento_anterior": mov_anterior},
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return cuota
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def listar_prestamos_con_resumen(session: Session) -> list[ResumenPrestamo]:
    prestamos = list(
        session.scalars(
            select(Prestamo)
            .options(joinedload(Prestamo.entidad_financiera), joinedload(Prestamo.cuotas))
            .order_by(desc(Prestamo.fecha_inicio), desc(Prestamo.id))
        ).unique().all()
    )
    resumenes: list[ResumenPrestamo] = []
    for p in prestamos:
        pagadas = [
            c
            for c in p.cuotas
            if c.estado in {EstadoCuotaPrestamo.PAGADA, EstadoCuotaPrestamo.CONCILIADA}
        ]
        cap_amort = _q2(sum((Decimal(c.capital_amortizado) for c in pagadas), CERO))
        intereses = _q2(sum((Decimal(c.intereses) for c in pagadas), CERO))
        comisiones = _q2(sum((Decimal(c.comisiones) for c in pagadas), CERO))
        pendiente = max(CERO, _q2(Decimal(p.capital_inicial) - cap_amort))
        resumenes.append(
            ResumenPrestamo(
                prestamo=p,
                cuotas_registradas=len(p.cuotas),
                cuotas_pagadas=len(pagadas),
                capital_amortizado_acumulado=cap_amort,
                intereses_pagados_acumulados=intereses,
                comisiones_pagadas_acumuladas=comisiones,
                capital_pendiente_actual=pendiente,
            )
        )
    return resumenes


def listar_cuotas_prestamo(session: Session, *, prestamo_id: int) -> list[PrestamoCuota]:
    return list(
        session.scalars(
            select(PrestamoCuota)
            .options(joinedload(PrestamoCuota.movimiento))
            .where(PrestamoCuota.prestamo_id == prestamo_id)
            .order_by(PrestamoCuota.numero_cuota.asc())
        ).all()
    )


def listar_gastos_disponibles_para_cuotas(
    session: Session,
    *,
    limite: int = 200,
) -> list[MovimientoBancario]:
    usados = select(PrestamoCuota.movimiento_id).where(PrestamoCuota.movimiento_id.is_not(None))
    return list(
        session.scalars(
            select(MovimientoBancario)
            .where(
                MovimientoBancario.tipo_flujo == TipoFlujo.GASTO,
                MovimientoBancario.importe < CERO,
                MovimientoBancario.id.not_in(usados),
            )
            .order_by(desc(MovimientoBancario.fecha_operacion), desc(MovimientoBancario.id))
            .limit(limite)
        ).all()
    )


# =====================================================================
# SUBVENCIONES Y COBROS EFECTIVOS
# =====================================================================


def crear_subvencion(
    session: Session,
    *,
    codigo: str,
    nombre: str,
    contraparte_id: int,
    fecha_solicitud: date | None = None,
    fecha_concesion: date | None = None,
    importe_solicitado: Decimal | None = None,
    importe_concedido: Decimal | None = None,
    estado: EstadoSubvencion | None = None,
    condiciones: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> Subvencion:
    codigo_norm = codigo.strip().upper()
    nombre_limpio = nombre.strip()
    if not codigo_norm or not nombre_limpio:
        raise ValueError("El código y el nombre de la subvención son obligatorios.")

    sol = _q2(importe_solicitado) if importe_solicitado is not None else None
    conc = _q2(importe_concedido) if importe_concedido is not None else None
    if sol is not None and sol < CERO:
        raise ValueError("El importe solicitado no puede ser negativo.")
    if conc is not None and conc < CERO:
        raise ValueError("El importe concedido no puede ser negativo.")

    organismo = session.get(Contraparte, contraparte_id)
    if organismo is None or not organismo.activo:
        raise ValueError(f"El organismo contraparte id={contraparte_id} no existe o está inactivo.")
    if organismo.tipo_contraparte not in TIPOS_ORGANISMO_SUBVENCION:
        raise ValueError(
            "La contraparte de una subvención debe ser ORGANISMO_PUBLICO, ENTIDAD_FINANCIERA u OTRO."
        )

    dup = session.scalar(select(Subvencion.id).where(Subvencion.codigo == codigo_norm))
    if dup is not None:
        raise ValueError(f"Ya existe una subvención registrada con código {codigo_norm!r}.")

    estado_inicial = estado or (
        EstadoSubvencion.CONCEDIDA if (conc is not None and conc > CERO) else EstadoSubvencion.SOLICITADA
    )

    try:
        subv = Subvencion(
            codigo=codigo_norm,
            nombre=nombre_limpio,
            contraparte_id=organismo.id,
            fecha_solicitud=fecha_solicitud,
            fecha_concesion=fecha_concesion,
            importe_solicitado=sol,
            importe_concedido=conc,
            estado=estado_inicial,
            condiciones=condiciones.strip() if condiciones else None,
        )
        session.add(subv)
        session.flush()

        session.add(
            AuditoriaEvento(
                entidad="subvenciones",
                entidad_id=subv.id,
                accion="CREAR_SUBVENCION",
                detalle_json=json.dumps(
                    {
                        "codigo": subv.codigo,
                        "importe_concedido": f"{conc:.2f}" if conc is not None else None,
                        "estado": subv.estado.value,
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return subv
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def _importe_cobrado_subvencion(session: Session, subvencion_id: int) -> Decimal:
    total = session.scalar(
        select(func.coalesce(func.sum(SubvencionCobro.importe_cobrado), 0)).where(
            SubvencionCobro.subvencion_id == subvencion_id
        )
    )
    return _q2(Decimal(total or 0))


def registrar_cobro_subvencion(
    session: Session,
    *,
    subvencion_id: int,
    movimiento_id: int,
    importe_cobrado: Decimal | None = None,
    fecha_cobro: date | None = None,
    notas: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> SubvencionCobro:
    """Vincula un cobro real de subvención con su entrada bancaria (`INGRESO`)."""
    subv = session.get(Subvencion, subvencion_id)
    if subv is None:
        raise ValueError(f"No existe la subvención con id={subvencion_id}.")
    if subv.estado in {EstadoSubvencion.DENEGADA, EstadoSubvencion.RENUNCIADA}:
        raise ValueError("No se pueden registrar cobros en una subvención denegada o renunciada.")

    movimiento = session.get(MovimientoBancario, movimiento_id)
    if movimiento is None:
        raise ValueError(f"No existe el movimiento bancario con id={movimiento_id}.")
    if movimiento.tipo_flujo != TipoFlujo.INGRESO or Decimal(movimiento.importe) <= CERO:
        raise ValueError("El cobro de una subvención debe vincularse a un movimiento de INGRESO.")

    ya_usado = session.scalar(
        select(SubvencionCobro.id).where(SubvencionCobro.movimiento_id == movimiento.id)
    )
    if ya_usado is not None:
        raise ValueError("Ese movimiento bancario ya está asignado a un cobro de subvención.")

    importe = _q2(importe_cobrado if importe_cobrado is not None else Decimal(movimiento.importe))
    if importe <= CERO:
        raise ValueError("El importe cobrado debe ser mayor que cero.")
    if importe > _q2(Decimal(movimiento.importe)):
        raise ValueError(
            f"El importe cobrado ({importe:.2f} €) no puede superar el importe del movimiento "
            f"({Decimal(movimiento.importe):.2f} €)."
        )

    cobrado_actual = _importe_cobrado_subvencion(session, subv.id)
    nuevo_cobrado = _q2(cobrado_actual + importe)
    nuevo_estado = determinar_estado_subvencion(
        estado_actual=subv.estado,
        importe_concedido=Decimal(subv.importe_concedido) if subv.importe_concedido is not None else None,
        importe_cobrado=nuevo_cobrado,
    )

    try:
        cobro = SubvencionCobro(
            subvencion_id=subv.id,
            movimiento_id=movimiento.id,
            importe_cobrado=importe,
            fecha_cobro=fecha_cobro or movimiento.fecha_operacion,
            notas=notas.strip() if notas else None,
        )
        session.add(cobro)
        subv.estado = nuevo_estado
        if movimiento.contraparte_id is None:
            movimiento.contraparte_id = subv.contraparte_id
        session.flush()

        session.add(
            AuditoriaEvento(
                entidad="subvencion_cobros",
                entidad_id=cobro.id,
                accion="REGISTRAR_COBRO_SUBVENCION",
                detalle_json=json.dumps(
                    {
                        "subvencion_id": subv.id,
                        "codigo": subv.codigo,
                        "movimiento_id": movimiento.id,
                        "importe_cobrado": f"{importe:.2f}",
                        "nuevo_estado": subv.estado.value,
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return cobro
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def eliminar_cobro_subvencion(
    session: Session,
    *,
    cobro_id: int,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> None:
    cobro = session.get(SubvencionCobro, cobro_id)
    if cobro is None:
        raise ValueError(f"No existe el cobro de subvención con id={cobro_id}.")

    subv = session.get(Subvencion, cobro.subvencion_id)
    assert subv is not None

    try:
        session.delete(cobro)
        session.flush()

        restante = _importe_cobrado_subvencion(session, subv.id)
        subv.estado = determinar_estado_subvencion(
            estado_actual=subv.estado,
            importe_concedido=Decimal(subv.importe_concedido)
            if subv.importe_concedido is not None
            else None,
            importe_cobrado=restante,
        )

        session.add(
            AuditoriaEvento(
                entidad="subvencion_cobros",
                entidad_id=cobro_id,
                accion="ELIMINAR_COBRO_SUBVENCION",
                detalle_json=json.dumps(
                    {"subvencion_id": subv.id, "nuevo_estado": subv.estado.value},
                    ensure_ascii=False,
                ),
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


def listar_subvenciones_con_resumen(session: Session) -> list[ResumenSubvencion]:
    subvenciones = list(
        session.scalars(
            select(Subvencion)
            .options(joinedload(Subvencion.organismo), joinedload(Subvencion.cobros))
            .order_by(desc(Subvencion.fecha_concesion), desc(Subvencion.id))
        ).unique().all()
    )
    resumenes: list[ResumenSubvencion] = []
    for s in subvenciones:
        cobrado = _q2(sum((Decimal(c.importe_cobrado) for c in s.cobros), CERO))
        if s.importe_concedido is not None and s.estado not in {
            EstadoSubvencion.DENEGADA,
            EstadoSubvencion.RENUNCIADA,
        }:
            pendiente = max(CERO, _q2(Decimal(s.importe_concedido) - cobrado))
        else:
            pendiente = CERO
        resumenes.append(
            ResumenSubvencion(
                subvencion=s,
                importe_cobrado=cobrado,
                importe_pendiente_cobro=pendiente,
            )
        )
    return resumenes


def listar_cobros_subvencion(
    session: Session,
    *,
    subvencion_id: int | None = None,
) -> list[SubvencionCobro]:
    consulta = (
        select(SubvencionCobro)
        .options(joinedload(SubvencionCobro.subvencion), joinedload(SubvencionCobro.movimiento))
        .order_by(desc(SubvencionCobro.fecha_cobro), desc(SubvencionCobro.id))
    )
    if subvencion_id is not None:
        consulta = consulta.where(SubvencionCobro.subvencion_id == subvencion_id)
    return list(session.scalars(consulta).all())


def listar_ingresos_disponibles_para_subvenciones(
    session: Session,
    *,
    limite: int = 200,
) -> list[MovimientoBancario]:
    usados = select(SubvencionCobro.movimiento_id)
    return list(
        session.scalars(
            select(MovimientoBancario)
            .where(
                MovimientoBancario.tipo_flujo == TipoFlujo.INGRESO,
                MovimientoBancario.importe > CERO,
                MovimientoBancario.id.not_in(usados),
            )
            .order_by(desc(MovimientoBancario.fecha_operacion), desc(MovimientoBancario.id))
            .limit(limite)
        ).all()
    )
