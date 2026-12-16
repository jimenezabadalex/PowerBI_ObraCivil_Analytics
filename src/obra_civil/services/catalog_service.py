"""Servicios CRUD auditados de cuentas, categorías, reglas y consultas de tesorería.

Actúa como frontera exclusiva de datos para la interfaz Streamlit y procesos CLI,
evitando consultas SQL directas en la capa de presentación.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from typing import Sequence

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, joinedload

from obra_civil.classification.engine import (
    ResultadoClasificacion,
    clasificar_movimiento,
    validar_patron_regla,
)
from obra_civil.db.models.auditoria import AuditoriaEvento
from obra_civil.db.models.enums import (
    DireccionMovimiento,
    EstadoClasificacion,
    EstadoLoteImportacion,
    NaturalezaCategoria,
    OrigenAuditoria,
    TipoCoincidenciaRegla,
    TipoFlujo,
)
from obra_civil.db.models.tesoreria import (
    Categoria,
    CuentaBancaria,
    LoteImportacion,
    MovimientoBancario,
    ReglaClasificacion,
)
from obra_civil.db.seeds import cargar_categorias_iniciales
from obra_civil.etl.normalization import normalizar_texto
from obra_civil.services.classification_service import cargar_reglas_activas


@dataclass(frozen=True)
class ResumenGeneralSistema:
    """Indicadores operativos rápidos para la portada de la aplicación."""

    cuentas_activas: int
    categorias_activas: int
    reglas_activas: int
    total_movimientos: int
    pendientes_revision: int
    lotes_confirmados: int


def obtener_resumen_sistema(session: Session) -> ResumenGeneralSistema:
    """Devuelve conteos agregados actuales del sistema sin exponer datos sensibles."""
    cuentas_activas = session.scalar(
        select(func.count(CuentaBancaria.id)).where(CuentaBancaria.activa.is_(True))
    ) or 0
    categorias_activas = session.scalar(
        select(func.count(Categoria.id)).where(Categoria.activa.is_(True))
    ) or 0
    reglas_activas = session.scalar(
        select(func.count(ReglaClasificacion.id)).where(ReglaClasificacion.activa.is_(True))
    ) or 0
    total_movimientos = session.scalar(select(func.count(MovimientoBancario.id))) or 0
    pendientes_revision = session.scalar(
        select(func.count(MovimientoBancario.id)).where(
            MovimientoBancario.estado_clasificacion.in_(
                [EstadoClasificacion.SIN_CLASIFICAR, EstadoClasificacion.AMBIGUO]
            )
        )
    ) or 0
    lotes_confirmados = session.scalar(
        select(func.count(LoteImportacion.id)).where(
            LoteImportacion.estado == EstadoLoteImportacion.CONFIRMADO
        )
    ) or 0

    return ResumenGeneralSistema(
        cuentas_activas=int(cuentas_activas),
        categorias_activas=int(categorias_activas),
        reglas_activas=int(reglas_activas),
        total_movimientos=int(total_movimientos),
        pendientes_revision=int(pendientes_revision),
        lotes_confirmados=int(lotes_confirmados),
    )


def listar_cuentas(
    session: Session,
    *,
    solo_activas: bool = False,
) -> list[CuentaBancaria]:
    consulta = select(CuentaBancaria).order_by(CuentaBancaria.codigo.asc())
    if solo_activas:
        consulta = consulta.where(CuentaBancaria.activa.is_(True))
    return list(session.scalars(consulta).all())


def crear_cuenta_bancaria(
    session: Session,
    *,
    codigo: str,
    nombre: str,
    entidad: str,
    iban_enmascarado: str | None = None,
    moneda: str = "EUR",
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> CuentaBancaria:
    codigo_norm = codigo.strip().upper()
    nombre_limpio = nombre.strip()
    entidad_limpia = entidad.strip()
    moneda_norm = moneda.strip().upper()

    if not codigo_norm or not nombre_limpio or not entidad_limpia:
        raise ValueError("Código, nombre y entidad de la cuenta bancaria son obligatorios.")
    if len(moneda_norm) != 3:
        raise ValueError("La moneda debe tener código ISO de 3 letras (ej. EUR).")

    existente = session.scalar(
        select(CuentaBancaria.id).where(CuentaBancaria.codigo == codigo_norm)
    )
    if existente is not None:
        raise ValueError(f"Ya existe una cuenta bancaria con el código {codigo_norm!r}.")

    try:
        cuenta = CuentaBancaria(
            codigo=codigo_norm,
            nombre=nombre_limpio,
            entidad=entidad_limpia,
            iban_enmascarado=iban_enmascarado.strip() if iban_enmascarado else None,
            moneda=moneda_norm,
            activa=True,
        )
        session.add(cuenta)
        session.flush()

        session.add(
            AuditoriaEvento(
                entidad="cuentas_bancarias",
                entidad_id=cuenta.id,
                accion="CREAR_CUENTA",
                detalle_json=json.dumps({"codigo": cuenta.codigo, "entidad": cuenta.entidad}),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return cuenta
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def listar_categorias(
    session: Session,
    *,
    solo_activas: bool = False,
) -> list[Categoria]:
    consulta = select(Categoria).order_by(Categoria.nombre.asc())
    if solo_activas:
        consulta = consulta.where(Categoria.activa.is_(True))
    return list(session.scalars(consulta).all())


def inicializar_categorias_base(
    session: Session,
    *,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> dict[str, int]:
    """Ejecuta el seed idempotente de categorías y registra el evento en auditoría."""
    try:
        resultado = cargar_categorias_iniciales(session)
        if resultado["insertadas"] > 0:
            session.add(
                AuditoriaEvento(
                    entidad="categorias",
                    entidad_id=None,
                    accion="SEED_CATEGORIAS_INICIALES",
                    detalle_json=json.dumps(resultado),
                    origen=origen,
                )
            )
        session.flush()
        if auto_commit:
            session.commit()
        return resultado
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def crear_categoria(
    session: Session,
    *,
    codigo: str,
    nombre: str,
    naturaleza: NaturalezaCategoria,
    direccion_esperada: DireccionMovimiento,
    es_ingreso_operativo: bool = False,
    descripcion: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> Categoria:
    codigo_norm = codigo.strip().upper().replace(" ", "_")
    nombre_limpio = nombre.strip()
    if not codigo_norm or not nombre_limpio:
        raise ValueError("El código y el nombre de la categoría son obligatorios.")

    if es_ingreso_operativo and direccion_esperada == DireccionMovimiento.GASTO:
        raise ValueError("Una categoría exclusiva de GASTO no puede marcarse como ingreso operativo.")

    dup_codigo = session.scalar(select(Categoria.id).where(Categoria.codigo == codigo_norm))
    if dup_codigo is not None:
        raise ValueError(f"Ya existe una categoría con código {codigo_norm!r}.")

    dup_nombre = session.scalar(select(Categoria.id).where(Categoria.nombre == nombre_limpio))
    if dup_nombre is not None:
        raise ValueError(f"Ya existe una categoría con nombre {nombre_limpio!r}.")

    try:
        categoria = Categoria(
            codigo=codigo_norm,
            nombre=nombre_limpio,
            naturaleza=naturaleza,
            direccion_esperada=direccion_esperada,
            es_ingreso_operativo=es_ingreso_operativo,
            activa=True,
            descripcion=descripcion.strip() if descripcion else None,
        )
        session.add(categoria)
        session.flush()

        session.add(
            AuditoriaEvento(
                entidad="categorias",
                entidad_id=categoria.id,
                accion="CREAR_CATEGORIA",
                detalle_json=json.dumps(
                    {
                        "codigo": categoria.codigo,
                        "nombre": categoria.nombre,
                        "naturaleza": categoria.naturaleza.value,
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return categoria
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def actualizar_categoria(
    session: Session,
    *,
    categoria_id: int,
    nombre: str | None = None,
    naturaleza: NaturalezaCategoria | None = None,
    direccion_esperada: DireccionMovimiento | None = None,
    es_ingreso_operativo: bool | None = None,
    activa: bool | None = None,
    descripcion: str | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> Categoria:
    categoria = session.get(Categoria, categoria_id)
    if categoria is None:
        raise ValueError(f"No existe la categoría con id={categoria_id}.")

    nueva_direccion = direccion_esperada or categoria.direccion_esperada
    nuevo_es_ing_op = (
        categoria.es_ingreso_operativo if es_ingreso_operativo is None else es_ingreso_operativo
    )
    if nuevo_es_ing_op and nueva_direccion == DireccionMovimiento.GASTO:
        raise ValueError("Una categoría exclusiva de GASTO no puede marcarse como ingreso operativo.")

    if nombre is not None:
        nombre_limpio = nombre.strip()
        if not nombre_limpio:
            raise ValueError("El nombre de la categoría no puede quedar vacío.")
        otro = session.scalar(
            select(Categoria.id).where(
                Categoria.nombre == nombre_limpio,
                Categoria.id != categoria.id,
            )
        )
        if otro is not None:
            raise ValueError(f"Ya existe otra categoría con nombre {nombre_limpio!r}.")
        categoria.nombre = nombre_limpio

    try:
        if naturaleza is not None:
            categoria.naturaleza = naturaleza
        if direccion_esperada is not None:
            categoria.direccion_esperada = direccion_esperada
        if es_ingreso_operativo is not None:
            categoria.es_ingreso_operativo = es_ingreso_operativo
        if activa is not None:
            categoria.activa = activa
        if descripcion is not None:
            categoria.descripcion = descripcion.strip() or None

        session.add(
            AuditoriaEvento(
                entidad="categorias",
                entidad_id=categoria.id,
                accion="ACTUALIZAR_CATEGORIA",
                detalle_json=json.dumps(
                    {
                        "nombre": categoria.nombre,
                        "activa": categoria.activa,
                        "naturaleza": categoria.naturaleza.value,
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return categoria
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def listar_reglas(
    session: Session,
    *,
    solo_activas: bool = False,
    categoria_id: int | None = None,
) -> list[ReglaClasificacion]:
    consulta = (
        select(ReglaClasificacion)
        .options(joinedload(ReglaClasificacion.categoria))
        .order_by(ReglaClasificacion.prioridad.asc(), ReglaClasificacion.id.asc())
    )
    if solo_activas:
        consulta = consulta.where(ReglaClasificacion.activa.is_(True))
    if categoria_id is not None:
        consulta = consulta.where(ReglaClasificacion.categoria_id == categoria_id)
    return list(session.scalars(consulta).all())


def crear_regla(
    session: Session,
    *,
    categoria_id: int,
    patron: str,
    tipo_coincidencia: TipoCoincidenciaRegla = TipoCoincidenciaRegla.CONTIENE,
    direccion_movimiento: DireccionMovimiento = DireccionMovimiento.AMBOS,
    prioridad: int = 100,
    activa: bool = True,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> ReglaClasificacion:
    categoria = session.get(Categoria, categoria_id)
    if categoria is None or not categoria.activa:
        raise ValueError(f"La categoría id={categoria_id} no existe o está inactiva.")

    patron_normalizado = validar_patron_regla(patron, tipo_coincidencia)

    try:
        regla = ReglaClasificacion(
            categoria_id=categoria_id,
            patron=patron.strip(),
            patron_normalizado=patron_normalizado,
            tipo_coincidencia=tipo_coincidencia,
            direccion_movimiento=direccion_movimiento,
            prioridad=prioridad,
            activa=activa,
        )
        session.add(regla)
        session.flush()

        session.add(
            AuditoriaEvento(
                entidad="reglas_clasificacion",
                entidad_id=regla.id,
                accion="CREAR_REGLA",
                detalle_json=json.dumps(
                    {
                        "categoria_id": regla.categoria_id,
                        "patron": regla.patron,
                        "tipo_coincidencia": regla.tipo_coincidencia.value,
                        "prioridad": regla.prioridad,
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return regla
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def actualizar_regla(
    session: Session,
    *,
    regla_id: int,
    categoria_id: int | None = None,
    patron: str | None = None,
    tipo_coincidencia: TipoCoincidenciaRegla | None = None,
    direccion_movimiento: DireccionMovimiento | None = None,
    prioridad: int | None = None,
    activa: bool | None = None,
    origen: OrigenAuditoria = OrigenAuditoria.STREAMLIT,
    auto_commit: bool = True,
) -> ReglaClasificacion:
    regla = session.get(ReglaClasificacion, regla_id)
    if regla is None:
        raise ValueError(f"No existe la regla con id={regla_id}.")

    if categoria_id is not None:
        categoria = session.get(Categoria, categoria_id)
        if categoria is None or not categoria.activa:
            raise ValueError(f"La categoría id={categoria_id} no existe o está inactiva.")
        regla.categoria_id = categoria_id

    nuevo_tipo = tipo_coincidencia or regla.tipo_coincidencia
    nuevo_patron = regla.patron if patron is None else patron.strip()
    if patron is not None or tipo_coincidencia is not None:
        regla.patron_normalizado = validar_patron_regla(nuevo_patron, nuevo_tipo)
        regla.patron = nuevo_patron
        regla.tipo_coincidencia = nuevo_tipo

    try:
        if direccion_movimiento is not None:
            regla.direccion_movimiento = direccion_movimiento
        if prioridad is not None:
            regla.prioridad = prioridad
        if activa is not None:
            regla.activa = activa

        session.add(
            AuditoriaEvento(
                entidad="reglas_clasificacion",
                entidad_id=regla.id,
                accion="ACTUALIZAR_REGLA",
                detalle_json=json.dumps(
                    {
                        "categoria_id": regla.categoria_id,
                        "patron": regla.patron,
                        "prioridad": regla.prioridad,
                        "activa": regla.activa,
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )
        session.flush()
        if auto_commit:
            session.commit()
        return regla
    except Exception:
        if auto_commit:
            session.rollback()
        raise


def probar_reglas_sobre_concepto(
    session: Session,
    *,
    concepto: str,
    tipo_flujo: TipoFlujo,
) -> ResultadoClasificacion:
    """Evalúa un concepto de prueba contra las reglas activas actuales sin escribir en BD."""
    reglas = cargar_reglas_activas(session)
    return clasificar_movimiento(
        concepto_original=concepto,
        concepto_normalizado=normalizar_texto(concepto),
        tipo_flujo=tipo_flujo,
        reglas=reglas,
    )


def listar_lotes_recientes(
    session: Session,
    *,
    cuenta_id: int | None = None,
    limite: int = 20,
) -> list[LoteImportacion]:
    consulta = (
        select(LoteImportacion)
        .options(joinedload(LoteImportacion.cuenta))
        .order_by(desc(LoteImportacion.created_at), desc(LoteImportacion.id))
        .limit(limite)
    )
    if cuenta_id is not None:
        consulta = consulta.where(LoteImportacion.cuenta_id == cuenta_id)
    return list(session.scalars(consulta).all())


def listar_movimientos(
    session: Session,
    *,
    cuenta_id: int | None = None,
    estados: Sequence[EstadoClasificacion] | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    texto_busqueda: str | None = None,
    limite: int = 200,
) -> list[MovimientoBancario]:
    consulta = (
        select(MovimientoBancario)
        .options(
            joinedload(MovimientoBancario.categoria),
            joinedload(MovimientoBancario.cuenta),
            joinedload(MovimientoBancario.contraparte),
        )
        .order_by(desc(MovimientoBancario.fecha_operacion), desc(MovimientoBancario.id))
        .limit(limite)
    )
    if cuenta_id is not None:
        consulta = consulta.where(MovimientoBancario.cuenta_id == cuenta_id)
    if estados:
        consulta = consulta.where(MovimientoBancario.estado_clasificacion.in_(list(estados)))
    if fecha_desde is not None:
        consulta = consulta.where(MovimientoBancario.fecha_operacion >= fecha_desde)
    if fecha_hasta is not None:
        consulta = consulta.where(MovimientoBancario.fecha_operacion <= fecha_hasta)
    if texto_busqueda and texto_busqueda.strip():
        patron_like = f"%{normalizar_texto(texto_busqueda)}%"
        consulta = consulta.where(MovimientoBancario.concepto_normalizado.like(patron_like))

    return list(session.scalars(consulta).all())
