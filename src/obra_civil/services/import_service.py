"""Servicio transaccional de importación incremental en dos fases (vista previa -> confirmación).

Implementa el flujo obligatorio de GEMINI.md §11:
1. Validar archivo.
2. Identificar movimientos existentes.
3. Detectar movimientos nuevos.
4. Detectar posibles duplicados.
5. Detectar discontinuidades.
6. Devolver resultados de vista previa sin escribir en BD.
7. Permitir confirmar explícitamente la importación.
8. Registrar el lote importado y su evento de auditoría en transacción atómica.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from obra_civil.classification.engine import (
    ResultadoClasificacion,
    clasificar_movimiento,
)
from obra_civil.db.models.auditoria import AuditoriaEvento
from obra_civil.db.models.enums import (
    EstadoClasificacion,
    EstadoLoteImportacion,
    FormatoImportacion,
    OrigenAuditoria,
    TipoFlujo,
)
from obra_civil.db.models.tesoreria import (
    CuentaBancaria,
    LoteImportacion,
    MovimientoBancario,
)
from obra_civil.etl.deduplication import (
    calcular_clave_natural_suave,
    evaluar_duplicados,
)
from obra_civil.etl.discontinuities import AlertaDiscontinuidad, detectar_discontinuidades
from obra_civil.etl.readers import (
    PerfilImportacion,
    RegistroMovimientoCrudo,
    leer_archivo_movimientos,
)
from obra_civil.etl.validation import MetricasLote, validar_coherencia_metricas
from obra_civil.services.classification_service import cargar_reglas_activas


@dataclass(frozen=True)
class MovimientoPrevisualizado:
    """Fila válida lista para mostrarse en vista previa antes de confirmar la carga."""

    registro: RegistroMovimientoCrudo
    hash_deduplicacion: str
    ya_existe_en_bd: bool
    posible_duplicado: bool
    motivo_duplicado: str | None
    clasificacion: ResultadoClasificacion | None


@dataclass
class VistaPreviaImportacion:
    """Resultado completo y sin efectos secundarios de analizar un extracto bancario."""

    cuenta_id: int
    cuenta_codigo: str
    nombre_archivo: str
    hash_archivo: str
    formato: FormatoImportacion
    errores_estructura: list[str] = field(default_factory=list)
    filas_invalidas: list[RegistroMovimientoCrudo] = field(default_factory=list)
    movimientos: list[MovimientoPrevisualizado] = field(default_factory=list)
    alertas_discontinuidad: list[AlertaDiscontinuidad] = field(default_factory=list)
    metricas: MetricasLote | None = None
    archivo_ya_importado_antes: bool = False

    @property
    def puede_confirmarse(self) -> bool:
        return (
            len(self.errores_estructura) == 0
            and self.metricas is not None
            and self.metricas.nuevos > 0
        )


@dataclass(frozen=True)
class ResultadoConfirmacionImportacion:
    """Resumen persistido tras confirmar una importación incremental."""

    lote_id: int
    estado: EstadoLoteImportacion
    insertados: int
    omitidos_existentes: int
    alertas_discontinuidad: int


def _obtener_ultimo_movimiento_historico(
    session: Session,
    cuenta_id: int,
) -> tuple[date, Decimal | None] | None:
    fila = session.execute(
        select(MovimientoBancario.fecha_operacion, MovimientoBancario.saldo)
        .where(MovimientoBancario.cuenta_id == cuenta_id)
        .order_by(desc(MovimientoBancario.fecha_operacion), desc(MovimientoBancario.id))
        .limit(1)
    ).first()
    if fila is None:
        return None
    return (fila[0], fila[1])


def previsualizar_importacion(
    session: Session,
    *,
    cuenta_id: int,
    fuente: Path | bytes | BinaryIO,
    nombre_archivo: str | None = None,
    perfil: PerfilImportacion | None = None,
    max_dias_hueco: int = 35,
) -> VistaPreviaImportacion:
    """Analiza un extracto bancario contra el estado actual de MySQL sin escribir en BD."""
    cuenta = session.get(CuentaBancaria, cuenta_id)
    if cuenta is None or not cuenta.activa:
        raise ValueError(f"La cuenta bancaria id={cuenta_id} no existe o está inactiva.")

    lectura = leer_archivo_movimientos(fuente, nombre_archivo=nombre_archivo, perfil=perfil)

    archivo_previo = session.scalar(
        select(LoteImportacion.id)
        .where(
            LoteImportacion.cuenta_id == cuenta.id,
            LoteImportacion.hash_archivo == lectura.hash_archivo,
            LoteImportacion.estado == EstadoLoteImportacion.CONFIRMADO,
        )
        .limit(1)
    )

    if not lectura.es_estructuralmente_valido:
        metricas_vacias = MetricasLote(
            total_filas=0,
            filas_validas=0,
            filas_con_errores=0,
            nuevos=0,
            existentes=0,
            posibles_duplicados=0,
            alertas_discontinuidad=0,
            ingresos=0,
            gastos=0,
            neutros=0,
            clasificados_auto=0,
            ambiguos=0,
            sin_clasificar=0,
            fecha_min=None,
            fecha_max=None,
        )
        return VistaPreviaImportacion(
            cuenta_id=cuenta.id,
            cuenta_codigo=cuenta.codigo,
            nombre_archivo=lectura.nombre_archivo,
            hash_archivo=lectura.hash_archivo,
            formato=lectura.formato,
            errores_estructura=list(lectura.errores_estructura),
            metricas=metricas_vacias,
            archivo_ya_importado_antes=archivo_previo is not None,
        )

    validos = [reg for reg in lectura.registros if reg.es_valido]
    invalidos = [reg for reg in lectura.registros if not reg.es_valido]

    existentes_rows = session.execute(
        select(
            MovimientoBancario.hash_deduplicacion,
            MovimientoBancario.fecha_operacion,
            MovimientoBancario.importe,
            MovimientoBancario.concepto_normalizado,
        ).where(MovimientoBancario.cuenta_id == cuenta.id)
    ).all()

    hashes_existentes = {row[0] for row in existentes_rows}
    claves_suaves_existentes = {
        calcular_clave_natural_suave(row[1], row[2], row[3]) for row in existentes_rows
    }

    evaluados = evaluar_duplicados(
        cuenta_codigo=cuenta.codigo,
        registros_validos=validos,
        hashes_existentes=hashes_existentes,
        claves_suaves_existentes=claves_suaves_existentes,
    )

    reglas_activas = cargar_reglas_activas(session)
    movimientos_prev: list[MovimientoPrevisualizado] = []

    conteo_auto = 0
    conteo_ambiguos = 0
    conteo_sin = 0

    for item in evaluados:
        clasif: ResultadoClasificacion | None = None
        if not item.ya_existe_en_bd:
            assert item.registro.tipo_flujo is not None
            clasif = clasificar_movimiento(
                concepto_original=item.registro.concepto_original,
                concepto_normalizado=item.registro.concepto_normalizado,
                tipo_flujo=item.registro.tipo_flujo,
                reglas=reglas_activas,
            )
            if clasif.estado == EstadoClasificacion.AUTO:
                conteo_auto += 1
            elif clasif.estado == EstadoClasificacion.AMBIGUO:
                conteo_ambiguos += 1
            else:
                conteo_sin += 1

        movimientos_prev.append(
            MovimientoPrevisualizado(
                registro=item.registro,
                hash_deduplicacion=item.hash_deduplicacion,
                ya_existe_en_bd=item.ya_existe_en_bd,
                posible_duplicado=item.posible_duplicado,
                motivo_duplicado=item.motivo_duplicado,
                clasificacion=clasif,
            )
        )

    registros_nuevos = [m.registro for m in movimientos_prev if not m.ya_existe_en_bd]
    ultimo_historico = _obtener_ultimo_movimiento_historico(session, cuenta.id)
    alertas = detectar_discontinuidades(
        registros_nuevos,
        ultimo_movimiento_historico=ultimo_historico,
        max_dias_hueco=max_dias_hueco,
    )

    fechas_validas = [r.fecha_operacion for r in validos if r.fecha_operacion is not None]
    nuevos = sum(1 for m in movimientos_prev if not m.ya_existe_en_bd)
    existentes = sum(1 for m in movimientos_prev if m.ya_existe_en_bd)
    posibles_dup = sum(1 for m in movimientos_prev if m.posible_duplicado)

    metricas = MetricasLote(
        total_filas=lectura.filas_totales,
        filas_validas=len(validos),
        filas_con_errores=len(invalidos),
        nuevos=nuevos,
        existentes=existentes,
        posibles_duplicados=posibles_dup,
        alertas_discontinuidad=len(alertas),
        ingresos=sum(1 for r in validos if r.tipo_flujo == TipoFlujo.INGRESO),
        gastos=sum(1 for r in validos if r.tipo_flujo == TipoFlujo.GASTO),
        neutros=sum(1 for r in validos if r.tipo_flujo == TipoFlujo.NEUTRO),
        clasificados_auto=conteo_auto,
        ambiguos=conteo_ambiguos,
        sin_clasificar=conteo_sin,
        fecha_min=min(fechas_validas) if fechas_validas else None,
        fecha_max=max(fechas_validas) if fechas_validas else None,
    )
    validar_coherencia_metricas(metricas)

    return VistaPreviaImportacion(
        cuenta_id=cuenta.id,
        cuenta_codigo=cuenta.codigo,
        nombre_archivo=lectura.nombre_archivo,
        hash_archivo=lectura.hash_archivo,
        formato=lectura.formato,
        filas_invalidas=invalidos,
        movimientos=movimientos_prev,
        alertas_discontinuidad=alertas,
        metricas=metricas,
        archivo_ya_importado_antes=archivo_previo is not None,
    )


def confirmar_importacion(
    session: Session,
    vista_previa: VistaPreviaImportacion,
    *,
    origen: OrigenAuditoria = OrigenAuditoria.ETL,
    permitir_con_errores_fila: bool = False,
    observaciones: str | None = None,
    auto_commit: bool = True,
) -> ResultadoConfirmacionImportacion:
    """Persiste atómicamente el lote confirmado, los movimientos nuevos y la auditoría."""
    if vista_previa.errores_estructura:
        raise ValueError(
            "No se puede confirmar un archivo con errores estructurales: "
            + "; ".join(vista_previa.errores_estructura)
        )

    if vista_previa.filas_invalidas and not permitir_con_errores_fila:
        raise ValueError(
            f"El archivo contiene {len(vista_previa.filas_invalidas)} fila(s) inválida(s). "
            "Corrija el extracto o autorice explícitamente la importación parcial."
        )

    assert vista_previa.metricas is not None

    # Doble verificación contra BD dentro de la transacción para garantizar idempotencia estricta.
    hashes_candidatos = [
        m.hash_deduplicacion for m in vista_previa.movimientos if not m.ya_existe_en_bd
    ]
    hashes_ya_en_bd: set[str] = set()
    if hashes_candidatos:
        hashes_ya_en_bd = set(
            session.scalars(
                select(MovimientoBancario.hash_deduplicacion).where(
                    MovimientoBancario.hash_deduplicacion.in_(hashes_candidatos)
                )
            ).all()
        )

    a_insertar = [
        m
        for m in vista_previa.movimientos
        if not m.ya_existe_en_bd and m.hash_deduplicacion not in hashes_ya_en_bd
    ]
    omitidos = len(vista_previa.movimientos) - len(a_insertar)

    resumen_obs_partes = []
    if observaciones:
        resumen_obs_partes.append(observaciones.strip())
    if vista_previa.alertas_discontinuidad:
        resumen_obs_partes.append(
            f"Alertas de discontinuidad: {len(vista_previa.alertas_discontinuidad)}."
        )
    if vista_previa.filas_invalidas:
        resumen_obs_partes.append(
            f"Filas inválidas omitidas: {len(vista_previa.filas_invalidas)}."
        )

    try:
        lote = LoteImportacion(
            cuenta_id=vista_previa.cuenta_id,
            nombre_archivo=vista_previa.nombre_archivo,
            hash_archivo=vista_previa.hash_archivo,
            formato=vista_previa.formato,
            estado=EstadoLoteImportacion.CONFIRMADO,
            filas_totales=vista_previa.metricas.total_filas,
            filas_nuevas=len(a_insertar),
            filas_duplicadas=omitidos,
            alertas_discontinuidad=len(vista_previa.alertas_discontinuidad),
            fecha_min_movimiento=vista_previa.metricas.fecha_min,
            fecha_max_movimiento=vista_previa.metricas.fecha_max,
            observaciones=" ".join(resumen_obs_partes) or None,
        )
        session.add(lote)
        session.flush()

        for item in a_insertar:
            reg = item.registro
            clasif = item.clasificacion
            assert reg.fecha_operacion is not None
            assert reg.fecha_valor is not None
            assert reg.importe is not None
            assert reg.tipo_flujo is not None

            session.add(
                MovimientoBancario(
                    cuenta_id=vista_previa.cuenta_id,
                    lote_id=lote.id,
                    fecha_operacion=reg.fecha_operacion,
                    fecha_valor=reg.fecha_valor,
                    nro_apunte=reg.nro_apunte,
                    concepto_original=reg.concepto_original,
                    concepto_normalizado=reg.concepto_normalizado,
                    contraparte_extraida=reg.contraparte_extraida,
                    importe=reg.importe,
                    saldo=reg.saldo,
                    tipo_flujo=reg.tipo_flujo,
                    hash_deduplicacion=item.hash_deduplicacion,
                    categoria_id=clasif.categoria_id if clasif else None,
                    regla_aplicada_id=clasif.regla_aplicada_id if clasif else None,
                    estado_clasificacion=(
                        clasif.estado if clasif else EstadoClasificacion.SIN_CLASIFICAR
                    ),
                    revisado_manual=False,
                    notas=item.motivo_duplicado,
                )
            )

        session.add(
            AuditoriaEvento(
                entidad="lotes_importacion",
                entidad_id=lote.id,
                accion="IMPORTACION_CONFIRMADA",
                detalle_json=json.dumps(
                    {
                        "cuenta_id": vista_previa.cuenta_id,
                        "nombre_archivo": vista_previa.nombre_archivo,
                        "hash_archivo": vista_previa.hash_archivo,
                        "insertados": len(a_insertar),
                        "omitidos_existentes": omitidos,
                        "alertas_discontinuidad": len(vista_previa.alertas_discontinuidad),
                    },
                    ensure_ascii=False,
                ),
                origen=origen,
            )
        )

        session.flush()
        if auto_commit:
            session.commit()

        return ResultadoConfirmacionImportacion(
            lote_id=lote.id,
            estado=lote.estado,
            insertados=len(a_insertar),
            omitidos_existentes=omitidos,
            alertas_discontinuidad=len(vista_previa.alertas_discontinuidad),
        )
    except Exception:
        if auto_commit:
            session.rollback()
        raise
