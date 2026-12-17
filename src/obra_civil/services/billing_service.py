"""Servicio transaccional de contrapartes/clientes, facturación emitida y conciliación bancaria.

Mantiene estrictamente diferenciados:
- Facturación emitida (`facturas_emitidas`): ingresos devengados facturados.
- Cobros en banco (`movimientos_bancarios`): entradas efectivas de tesorería.
- Conciliaciones (`conciliaciones_facturas`): asignación N:M trazable entre ambos planos.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Sequence

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, joinedload

from obra_civil.db.models.auditoria import AuditoriaEvento
from obra_civil.db.models.enums import (
    EstadoFactura,
    LineaNegocio,
    OrigenAuditoria,
    TipoContraparte,
    TipoFlujo,
)
from obra_civil.db.models.facturacion import ConciliacionFactura, FacturaEmitida
from obra_civil.db.models.tesoreria import Contraparte, MovimientoBancario
from obra_civil.domain.facturacion import (
    CERO,
    DOS_DECIMALES,
    calcular_importes_factura,
    determinar_estado_factura,
)
from obra_civil.etl.normalization import normalizar_texto

TIPOS_CONTRAPARTE_FACTURABLE = frozenset({TipoContraparte.CLIENTE, TipoContraparte.MIXTO})


@dataclass(frozen=True)
class ResumenFactura:
    """Factura emitida junto con su importe cobrado (conciliado) y pendiente."""

    factura: FacturaEmitida
    importe_cobrado: Decimal
    importe_pendiente: Decimal


@dataclass(frozen=True)
class MovimientoCobroDisponible:
    """Movimiento bancario de entrada con su importe ya conciliado y saldo disponible."""

    movimiento: MovimientoBancario
    importe_conciliado: Decimal
    importe_disponible: Decimal


@dataclass(frozen=True)
class ResumenFacturacionGlobal:
    """Totales agregados separando explícitamente facturación emitida y cobros conciliados."""

    facturas_activas: int
    facturas_cobradas: int
    facturas_pendientes: int
    total_facturado: Decimal
    total_cobrado_conciliado: Decimal
    total_pendiente_cobro: Decimal


def _cuantizar(valor: Decimal) -> Decimal:
    return Decimal(valor).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)


def _normalizar_nif(nif_cif: str | None) -> str | None:
    if nif_cif is None:
        return None
    limpio = nif_cif.strip().upper().replace(" ", "").replace("-", "")
    return limpio or None


def _normalizar_nombre_contraparte(nombre: str) -> str:
    """Normaliza razón social unificando siglas societarias con o sin puntos (S.L. -> SL)."""
    base = normalizar_texto(nombre)
    if not base:
        return ""
    reemplazos = (
        (r"\bS\s+L\s+U\b", "SLU"),
        (r"\bS\s+L\s+L\b", "SLL"),
        (r"\bS\s+A\s+U\b", "SAU"),
        (r"\bS\s+L\b", "SL"),
        (r"\bS\s+A\b", "SA"),
        (r"\bC\s+B\b", "CB"),
        (r"\bS\s+C\b", "SC"),
    )
    resultado = base
    for patron, sustituto in reemplazos:
        resultado = re.sub(patron, sustituto, resultado)
    return resultado


def listar_contrapartes(
    session: Session,
    *,
    solo_activas: bool = False,
    tipos: Sequence[TipoContraparte] | None = None,
) -> list[Contraparte]:
    consulta = select(Contraparte).order_by(Contraparte.nombre.asc())
    if solo_activas:
        consulta = consulta.where(Contraparte.activo.is_(True))
    if tipos:
        consulta = consulta.where(Contraparte.tipo_contraparte.in_(list(tipos)))
    return list(session.scalars(consulta).all())


def crear_contraparte(
    session: Session,
    *,
    nombre: str,
    tipo_contraparte: TipoContraparte,
    nif_cif: str | None = None,
    alias_anonimo: str | None = None,
    notas: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> Contraparte:
    nombre_limpio = nombre.strip()
    nombre_norm = _normalizar_nombre_contraparte(nombre_limpio)
    if not nombre_limpio or not nombre_norm:
        raise ValueError("El nombre de la contraparte es obligatorio.")

    nif_norm = _normalizar_nif(nif_cif)

    dup_nombre = session.scalar(
        select(Contraparte.id).where(Contraparte.nombre_normalizado == nombre_norm)
    )
    if dup_nombre is not None:
        raise ValueError(f"Ya existe una contraparte registrada con nombre equivalente a {nombre_limpio!r}.")

    if nif_norm is not None:
        dup_nif = session.scalar(select(Contraparte.id).where(Contraparte.nif_cif == nif_norm))
        if dup_nif is not None:
            raise ValueError(f"Ya existe una contraparte registrada con NIF/CIF {nif_norm!r}.")

    try:
        contraparte = Contraparte(
            nombre=nombre_limpio,
            nombre_normalizado=nombre_norm,
            tipo_contraparte=tipo_contraparte,
            nif_cif=nif_norm,
            alias_anonimo=alias_anonimo.strip() if alias_anonimo and alias_anonimo.strip() else None,
            activo=True,
            notas=notas.strip() if notas and notas.strip() else None,
        )
        session.add(contraparte)
        session.flush()

        session.add(
            AuditoriaEvento(
                entidad="contrapartes",
                entidad_id=contraparte.id,
                accion="CREAR_CONTRAPARTE",
                detalle_json=json.dumps(
                    {
                        "nombre": contraparte.nombre,
                        "tipo": contraparte.tipo_contraparte.value,
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return contraparte
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def actualizar_contraparte(
    session: Session,
    *,
    contraparte_id: int,
    nombre: str | None = None,
    tipo_contraparte: TipoContraparte | None = None,
    nif_cif: str | None = None,
    alias_anonimo: str | None = None,
    activo: bool | None = None,
    notas: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> Contraparte:
    contraparte = session.get(Contraparte, contraparte_id)
    if contraparte is None:
        raise ValueError(f"No existe la contraparte con id={contraparte_id}.")

    if nombre is not None:
        nombre_limpio = nombre.strip()
        nombre_norm = normalizar_texto(nombre_limpio)
        if not nombre_limpio or not nombre_norm:
            raise ValueError("El nombre de la contraparte no puede quedar vacío.")
        otro = session.scalar(
            select(Contraparte.id).where(
                Contraparte.nombre_normalizado == nombre_norm,
                Contraparte.id != contraparte.id,
            )
        )
        if otro is not None:
            raise ValueError(f"Ya existe otra contraparte equivalente a {nombre_limpio!r}.")
        contraparte.nombre = nombre_limpio
        contraparte.nombre_normalizado = nombre_norm

    if nif_cif is not None:
        nif_norm = _normalizar_nif(nif_cif)
        if nif_norm is not None:
            otro_nif = session.scalar(
                select(Contraparte.id).where(
                    Contraparte.nif_cif == nif_norm,
                    Contraparte.id != contraparte.id,
                )
            )
            if otro_nif is not None:
                raise ValueError(f"Ya existe otra contraparte con NIF/CIF {nif_norm!r}.")
        contraparte.nif_cif = nif_norm

    try:
        if tipo_contraparte is not None:
            contraparte.tipo_contraparte = tipo_contraparte
        if alias_anonimo is not None:
            contraparte.alias_anonimo = alias_anonimo.strip() or None
        if activo is not None:
            contraparte.activo = activo
        if notas is not None:
            contraparte.notas = notas.strip() or None

        session.add(
            AuditoriaEvento(
                entidad="contrapartes",
                entidad_id=contraparte.id,
                accion="ACTUALIZAR_CONTRAPARTE",
                detalle_json=json.dumps(
                    {
                        "nombre": contraparte.nombre,
                        "tipo": contraparte.tipo_contraparte.value,
                        "activo": contraparte.activo,
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return contraparte
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def crear_factura_emitida(
    session: Session,
    *,
    numero_factura: str,
    contraparte_id: int,
    fecha_emision: date,
    base_imponible: Decimal,
    iva_porcentaje: Decimal = CERO,
    retencion_porcentaje: Decimal = CERO,
    fecha_vencimiento: date | None = None,
    linea_negocio: LineaNegocio = LineaNegocio.OBRA_CIVIL,
    notas: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> FacturaEmitida:
    numero_norm = numero_factura.strip().upper()
    if not numero_norm:
        raise ValueError("El número de factura es obligatorio.")

    if fecha_vencimiento is not None and fecha_vencimiento < fecha_emision:
        raise ValueError("La fecha de vencimiento no puede ser anterior a la fecha de emisión.")

    cliente = session.get(Contraparte, contraparte_id)
    if cliente is None or not cliente.activo:
        raise ValueError(f"La contraparte id={contraparte_id} no existe o está inactiva.")
    if cliente.tipo_contraparte not in TIPOS_CONTRAPARTE_FACTURABLE:
        raise ValueError(
            "Solo se pueden emitir facturas a contrapartes de tipo CLIENTE o MIXTO."
        )

    dup_numero = session.scalar(
        select(FacturaEmitida.id).where(FacturaEmitida.numero_factura == numero_norm)
    )
    if dup_numero is not None:
        raise ValueError(f"Ya existe una factura emitida con el número {numero_norm!r}.")

    calculo = calcular_importes_factura(
        base_imponible=base_imponible,
        iva_porcentaje=iva_porcentaje,
        retencion_porcentaje=retencion_porcentaje,
    )

    try:
        factura = FacturaEmitida(
            numero_factura=numero_norm,
            contraparte_id=cliente.id,
            fecha_emision=fecha_emision,
            fecha_vencimiento=fecha_vencimiento,
            linea_negocio=linea_negocio,
            base_imponible=calculo.base_imponible,
            iva_porcentaje=calculo.iva_porcentaje,
            iva_importe=calculo.iva_importe,
            retencion_porcentaje=calculo.retencion_porcentaje,
            retencion_importe=calculo.retencion_importe,
            total_factura=calculo.total_factura,
            estado=EstadoFactura.EMITIDA,
            notas=notas.strip() if notas and notas.strip() else None,
        )
        session.add(factura)
        session.flush()

        session.add(
            AuditoriaEvento(
                entidad="facturas_emitidas",
                entidad_id=factura.id,
                accion="CREAR_FACTURA",
                detalle_json=json.dumps(
                    {
                        "numero_factura": factura.numero_factura,
                        "contraparte_id": factura.contraparte_id,
                        "total_factura": f"{factura.total_factura:.2f}",
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return factura
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def anular_factura_emitida(
    session: Session,
    *,
    factura_id: int,
    motivo: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> FacturaEmitida:
    factura = session.get(FacturaEmitida, factura_id)
    if factura is None:
        raise ValueError(f"No existe la factura emitida con id={factura_id}.")
    if factura.estado == EstadoFactura.ANULADA:
        raise ValueError(f"La factura {factura.numero_factura} ya está anulada.")

    num_conciliaciones = session.scalar(
        select(func.count(ConciliacionFactura.id)).where(
            ConciliacionFactura.factura_id == factura.id
        )
    ) or 0
    if num_conciliaciones > 0:
        raise ValueError(
            "No se puede anular una factura que tiene cobros conciliados. "
            "Deshaga primero sus conciliaciones."
        )

    try:
        factura.estado = EstadoFactura.ANULADA
        if motivo and motivo.strip():
            nota_anulacion = f"[ANULADA] {motivo.strip()}"
            factura.notas = f"{factura.notas}\n{nota_anulacion}" if factura.notas else nota_anulacion

        session.add(
            AuditoriaEvento(
                entidad="facturas_emitidas",
                entidad_id=factura.id,
                accion="ANULAR_FACTURA",
                detalle_json=json.dumps(
                    {"numero_factura": factura.numero_factura, "motivo": motivo or ""},
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return factura
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def _importe_cobrado_factura(session: Session, factura_id: int) -> Decimal:
    total = session.scalar(
        select(func.coalesce(func.sum(ConciliacionFactura.importe_aplicado), 0)).where(
            ConciliacionFactura.factura_id == factura_id
        )
    )
    return _cuantizar(Decimal(total or 0))


def _importe_conciliado_movimiento(session: Session, movimiento_id: int) -> Decimal:
    total = session.scalar(
        select(func.coalesce(func.sum(ConciliacionFactura.importe_aplicado), 0)).where(
            ConciliacionFactura.movimiento_id == movimiento_id
        )
    )
    return _cuantizar(Decimal(total or 0))


def listar_facturas_con_resumen(
    session: Session,
    *,
    contraparte_id: int | None = None,
    estados: Sequence[EstadoFactura] | None = None,
    incluir_anuladas: bool = True,
) -> list[ResumenFactura]:
    consulta = (
        select(FacturaEmitida)
        .options(joinedload(FacturaEmitida.cliente))
        .order_by(desc(FacturaEmitida.fecha_emision), desc(FacturaEmitida.id))
    )
    if contraparte_id is not None:
        consulta = consulta.where(FacturaEmitida.contraparte_id == contraparte_id)
    if estados:
        consulta = consulta.where(FacturaEmitida.estado.in_(list(estados)))
    elif not incluir_anuladas:
        consulta = consulta.where(FacturaEmitida.estado != EstadoFactura.ANULADA)

    facturas = list(session.scalars(consulta).all())
    if not facturas:
        return []

    ids = [f.id for f in facturas]
    filas_suma = session.execute(
        select(
            ConciliacionFactura.factura_id,
            func.coalesce(func.sum(ConciliacionFactura.importe_aplicado), 0),
        )
        .where(ConciliacionFactura.factura_id.in_(ids))
        .group_by(ConciliacionFactura.factura_id)
    ).all()
    cobrados_por_factura = {fid: _cuantizar(Decimal(suma)) for fid, suma in filas_suma}

    resumenes: list[ResumenFactura] = []
    for factura in facturas:
        cobrado = cobrados_por_factura.get(factura.id, CERO)
        pendiente = (
            CERO
            if factura.estado == EstadoFactura.ANULADA
            else _cuantizar(Decimal(factura.total_factura) - cobrado)
        )
        resumenes.append(
            ResumenFactura(
                factura=factura,
                importe_cobrado=cobrado,
                importe_pendiente=pendiente,
            )
        )
    return resumenes


def obtener_resumen_facturacion(session: Session) -> ResumenFacturacionGlobal:
    """Resume facturación emitida (no anulada) frente a cobros efectivamente conciliados."""
    resumenes = listar_facturas_con_resumen(session, incluir_anuladas=False)
    total_facturado = sum((Decimal(r.factura.total_factura) for r in resumenes), CERO)
    total_cobrado = sum((r.importe_cobrado for r in resumenes), CERO)
    total_pendiente = sum((r.importe_pendiente for r in resumenes), CERO)
    cobradas = sum(1 for r in resumenes if r.factura.estado == EstadoFactura.COBRADA)
    pendientes = sum(1 for r in resumenes if r.importe_pendiente > CERO)

    return ResumenFacturacionGlobal(
        facturas_activas=len(resumenes),
        facturas_cobradas=cobradas,
        facturas_pendientes=pendientes,
        total_facturado=_cuantizar(total_facturado),
        total_cobrado_conciliado=_cuantizar(total_cobrado),
        total_pendiente_cobro=_cuantizar(total_pendiente),
    )


def listar_cobros_disponibles_para_conciliar(
    session: Session,
    *,
    cuenta_id: int | None = None,
    solo_con_disponible: bool = True,
    limite: int = 200,
) -> list[MovimientoCobroDisponible]:
    """Lista movimientos de entrada (`INGRESO`) indicando cuánto queda libre por conciliar."""
    consulta = (
        select(MovimientoBancario)
        .options(joinedload(MovimientoBancario.cuenta), joinedload(MovimientoBancario.categoria))
        .where(
            MovimientoBancario.tipo_flujo == TipoFlujo.INGRESO,
            MovimientoBancario.importe > CERO,
        )
        .order_by(desc(MovimientoBancario.fecha_operacion), desc(MovimientoBancario.id))
        .limit(limite)
    )
    if cuenta_id is not None:
        consulta = consulta.where(MovimientoBancario.cuenta_id == cuenta_id)

    movimientos = list(session.scalars(consulta).all())
    if not movimientos:
        return []

    ids = [m.id for m in movimientos]
    filas_suma = session.execute(
        select(
            ConciliacionFactura.movimiento_id,
            func.coalesce(func.sum(ConciliacionFactura.importe_aplicado), 0),
        )
        .where(ConciliacionFactura.movimiento_id.in_(ids))
        .group_by(ConciliacionFactura.movimiento_id)
    ).all()
    conciliados = {mid: _cuantizar(Decimal(suma)) for mid, suma in filas_suma}

    resultado: list[MovimientoCobroDisponible] = []
    for mov in movimientos:
        usado = conciliados.get(mov.id, CERO)
        disponible = _cuantizar(Decimal(mov.importe) - usado)
        if solo_con_disponible and disponible <= CERO:
            continue
        resultado.append(
            MovimientoCobroDisponible(
                movimiento=mov,
                importe_conciliado=usado,
                importe_disponible=disponible,
            )
        )
    return resultado


def listar_conciliaciones(
    session: Session,
    *,
    factura_id: int | None = None,
    movimiento_id: int | None = None,
    limite: int = 200,
) -> list[ConciliacionFactura]:
    consulta = (
        select(ConciliacionFactura)
        .options(
            joinedload(ConciliacionFactura.factura).joinedload(FacturaEmitida.cliente),
            joinedload(ConciliacionFactura.movimiento),
        )
        .order_by(desc(ConciliacionFactura.fecha_conciliacion), desc(ConciliacionFactura.id))
        .limit(limite)
    )
    if factura_id is not None:
        consulta = consulta.where(ConciliacionFactura.factura_id == factura_id)
    if movimiento_id is not None:
        consulta = consulta.where(ConciliacionFactura.movimiento_id == movimiento_id)
    return list(session.scalars(consulta).all())


def conciliar_factura_con_movimiento(
    session: Session,
    *,
    factura_id: int,
    movimiento_id: int,
    importe_aplicado: Decimal,
    fecha_conciliacion: date | None = None,
    notas: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> ConciliacionFactura:
    """Enlaza un cobro bancario con una factura emitida controlando saldos disponibles."""
    importe = _cuantizar(importe_aplicado)
    if importe <= CERO:
        raise ValueError("El importe aplicado en la conciliación debe ser mayor que cero.")

    factura = session.get(FacturaEmitida, factura_id)
    if factura is None:
        raise ValueError(f"No existe la factura emitida con id={factura_id}.")
    if factura.estado == EstadoFactura.ANULADA:
        raise ValueError("No se puede conciliar una factura anulada.")

    movimiento = session.get(MovimientoBancario, movimiento_id)
    if movimiento is None:
        raise ValueError(f"No existe el movimiento bancario con id={movimiento_id}.")
    if movimiento.tipo_flujo != TipoFlujo.INGRESO or Decimal(movimiento.importe) <= CERO:
        raise ValueError("Solo se pueden conciliar facturas emitidas con movimientos de INGRESO.")

    existente = session.scalar(
        select(ConciliacionFactura.id).where(
            ConciliacionFactura.factura_id == factura.id,
            ConciliacionFactura.movimiento_id == movimiento.id,
        )
    )
    if existente is not None:
        raise ValueError("Esta factura y este movimiento bancario ya están conciliados entre sí.")

    cobrado_actual = _importe_cobrado_factura(session, factura.id)
    pendiente_factura = _cuantizar(Decimal(factura.total_factura) - cobrado_actual)
    if importe > pendiente_factura:
        raise ValueError(
            f"El importe aplicado ({importe:.2f} €) supera el pendiente de la factura "
            f"({pendiente_factura:.2f} €)."
        )

    conciliado_mov = _importe_conciliado_movimiento(session, movimiento.id)
    disponible_mov = _cuantizar(Decimal(movimiento.importe) - conciliado_mov)
    if importe > disponible_mov:
        raise ValueError(
            f"El importe aplicado ({importe:.2f} €) supera el disponible del movimiento "
            f"bancario ({disponible_mov:.2f} €)."
        )

    try:
        conciliacion = ConciliacionFactura(
            factura_id=factura.id,
            movimiento_id=movimiento.id,
            importe_aplicado=importe,
            fecha_conciliacion=fecha_conciliacion or movimiento.fecha_operacion,
            notas=notas.strip() if notas and notas.strip() else None,
        )
        session.add(conciliacion)
        session.flush()

        nuevo_cobrado = _cuantizar(cobrado_actual + importe)
        factura.estado = determinar_estado_factura(
            total_factura=Decimal(factura.total_factura),
            total_cobrado=nuevo_cobrado,
        )
        # Si el movimiento aún no tiene contraparte vinculada, hereda la del cliente facturado.
        if movimiento.contraparte_id is None:
            movimiento.contraparte_id = factura.contraparte_id

        session.add(
            AuditoriaEvento(
                entidad="conciliaciones_facturas",
                entidad_id=conciliacion.id,
                accion="CONCILIAR_FACTURA",
                detalle_json=json.dumps(
                    {
                        "factura_id": factura.id,
                        "numero_factura": factura.numero_factura,
                        "movimiento_id": movimiento.id,
                        "importe_aplicado": f"{importe:.2f}",
                        "nuevo_estado_factura": factura.estado.value,
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return conciliacion
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def eliminar_conciliacion(
    session: Session,
    *,
    conciliacion_id: int,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> None:
    """Deshace una conciliación y recalcula el estado de cobro de la factura afectada."""
    conciliacion = session.get(ConciliacionFactura, conciliacion_id)
    if conciliacion is None:
        raise ValueError(f"No existe la conciliación con id={conciliacion_id}.")

    factura = session.get(FacturaEmitida, conciliacion.factura_id)
    assert factura is not None

    detalle = {
        "conciliacion_id": conciliacion.id,
        "factura_id": conciliacion.factura_id,
        "movimiento_id": conciliacion.movimiento_id,
        "importe_aplicado": f"{Decimal(conciliacion.importe_aplicado):.2f}",
    }

    try:
        session.delete(conciliacion)
        session.flush()

        cobrado_restante = _importe_cobrado_factura(session, factura.id)
        factura.estado = determinar_estado_factura(
            total_factura=Decimal(factura.total_factura),
            total_cobrado=cobrado_restante,
            anulada=(factura.estado == EstadoFactura.ANULADA),
        )
        detalle["nuevo_estado_factura"] = factura.estado.value

        session.add(
            AuditoriaEvento(
                entidad="conciliaciones_facturas",
                entidad_id=conciliacion_id,
                accion="ELIMINAR_CONCILIACION",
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
