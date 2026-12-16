"""Carga inicial idempotente (seed) del catálogo maestro de categorías V2.

Alineado con `docs/Category_Model.md` y ampliado para la V2 diferenciando
ingresos operativos (obra civil / agrícola) de subvenciones y financiación.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from obra_civil.db.models.enums import DireccionMovimiento, NaturalezaCategoria
from obra_civil.db.models.tesoreria import Categoria


@dataclass(frozen=True)
class DefinicionCategoria:
    codigo: str
    nombre: str
    naturaleza: NaturalezaCategoria
    direccion_esperada: DireccionMovimiento
    es_ingreso_operativo: bool
    descripcion: str


CATEGORIAS_INICIALES: tuple[DefinicionCategoria, ...] = (
    DefinicionCategoria(
        codigo="FISCALIDAD",
        nombre="Fiscalidad",
        naturaleza=NaturalezaCategoria.FISCAL,
        direccion_esperada=DireccionMovimiento.AMBOS,
        es_ingreso_operativo=False,
        descripcion="Pagos y devoluciones tributarias con administraciones públicas.",
    ),
    DefinicionCategoria(
        codigo="SEGURIDAD_SOCIAL",
        nombre="Seguridad Social",
        naturaleza=NaturalezaCategoria.FISCAL,
        direccion_esperada=DireccionMovimiento.GASTO,
        es_ingreso_operativo=False,
        descripcion="Cotizaciones y obligaciones laborales ante la Seguridad Social.",
    ),
    DefinicionCategoria(
        codigo="PERSONAL_ADMINISTRACION",
        nombre="Personal y Administración",
        naturaleza=NaturalezaCategoria.ADMINISTRATIVO,
        direccion_esperada=DireccionMovimiento.GASTO,
        es_ingreso_operativo=False,
        descripcion="Nóminas, administradores, autónomos y costes internos de gestión.",
    ),
    DefinicionCategoria(
        codigo="ASESORIA_SERVICIOS_PROF",
        nombre="Asesoría y Servicios Profesionales",
        naturaleza=NaturalezaCategoria.ADMINISTRATIVO,
        direccion_esperada=DireccionMovimiento.GASTO,
        es_ingreso_operativo=False,
        descripcion="Asesoramiento fiscal, laboral, contable o jurídico externo.",
    ),
    DefinicionCategoria(
        codigo="FINANCIACION_MAQUINARIA",
        nombre="Financiación de Maquinaria",
        naturaleza=NaturalezaCategoria.FINANCIERO,
        direccion_esperada=DireccionMovimiento.GASTO,
        es_ingreso_operativo=False,
        descripcion="Cuotas de préstamos, leasing o financiación de maquinaria y activos.",
    ),
    DefinicionCategoria(
        codigo="ALQUILER_VEHICULOS",
        nombre="Alquiler de Vehículos",
        naturaleza=NaturalezaCategoria.OPERATIVO,
        direccion_esperada=DireccionMovimiento.GASTO,
        es_ingreso_operativo=False,
        descripcion="Alquiler de vehículos, equipos o medios auxiliares de obra.",
    ),
    DefinicionCategoria(
        codigo="MANTENIMIENTO_REPARACIONES",
        nombre="Mantenimiento y Reparaciones",
        naturaleza=NaturalezaCategoria.OPERATIVO,
        direccion_esperada=DireccionMovimiento.GASTO,
        es_ingreso_operativo=False,
        descripcion="Talleres, mecanizados y mantenimiento de maquinaria y vehículos.",
    ),
    DefinicionCategoria(
        codigo="COMBUSTIBLE",
        nombre="Combustible",
        naturaleza=NaturalezaCategoria.OPERATIVO,
        direccion_esperada=DireccionMovimiento.GASTO,
        es_ingreso_operativo=False,
        descripcion="Carburantes y estaciones de servicio para maquinaria y flota.",
    ),
    DefinicionCategoria(
        codigo="SUMINISTROS_MATERIALES",
        nombre="Suministros y Materiales",
        naturaleza=NaturalezaCategoria.OPERATIVO,
        direccion_esperada=DireccionMovimiento.GASTO,
        es_ingreso_operativo=False,
        descripcion="Materiales, repuestos, ferretería industrial y consumibles de obra.",
    ),
    DefinicionCategoria(
        codigo="SEGUROS",
        nombre="Seguros",
        naturaleza=NaturalezaCategoria.ADMINISTRATIVO,
        direccion_esperada=DireccionMovimiento.GASTO,
        es_ingreso_operativo=False,
        descripcion="Pólizas de responsabilidad civil, maquinaria, vehículos y empresa.",
    ),
    DefinicionCategoria(
        codigo="PRL_COORDINACION",
        nombre="PRL y Coordinación Empresarial",
        naturaleza=NaturalezaCategoria.OPERATIVO,
        direccion_esperada=DireccionMovimiento.GASTO,
        es_ingreso_operativo=False,
        descripcion="Prevención de riesgos laborales y plataformas de coordinación en obra.",
    ),
    DefinicionCategoria(
        codigo="TARJETAS_GASTOS_BANCARIOS",
        nombre="Tarjetas y Gastos Bancarios",
        naturaleza=NaturalezaCategoria.FINANCIERO,
        direccion_esperada=DireccionMovimiento.GASTO,
        es_ingreso_operativo=False,
        descripcion="Comisiones bancarias, mantenimiento de cuentas y liquidaciones de tarjetas.",
    ),
    DefinicionCategoria(
        codigo="LOGISTICA_TRANSPORTE",
        nombre="Logística y Transporte",
        naturaleza=NaturalezaCategoria.OPERATIVO,
        direccion_esperada=DireccionMovimiento.GASTO,
        es_ingreso_operativo=False,
        descripcion="Transporte de maquinaria pesada, góndolas y portes.",
    ),
    DefinicionCategoria(
        codigo="INGRESOS_OBRA_CIVIL",
        nombre="Ingresos Obra Civil",
        naturaleza=NaturalezaCategoria.OPERATIVO,
        direccion_esperada=DireccionMovimiento.INGRESO,
        es_ingreso_operativo=True,
        descripcion="Cobros operativos por excavaciones, movimiento de tierras y obra civil.",
    ),
    DefinicionCategoria(
        codigo="INGRESOS_AGRICOLAS",
        nombre="Ingresos Servicios Agrícolas",
        naturaleza=NaturalezaCategoria.OPERATIVO,
        direccion_esperada=DireccionMovimiento.INGRESO,
        es_ingreso_operativo=True,
        descripcion="Cobros operativos por trabajos y preparación de terrenos agrícolas.",
    ),
    DefinicionCategoria(
        codigo="INGRESOS_CLIENTES_GENERAL",
        nombre="Ingresos de Clientes (General)",
        naturaleza=NaturalezaCategoria.OPERATIVO,
        direccion_esperada=DireccionMovimiento.INGRESO,
        es_ingreso_operativo=True,
        descripcion="Cobros de clientes pendientes de desagregar por línea de negocio.",
    ),
    DefinicionCategoria(
        codigo="SUBVENCIONES_COBRADAS",
        nombre="Subvenciones Cobradas",
        naturaleza=NaturalezaCategoria.NO_OPERATIVO,
        direccion_esperada=DireccionMovimiento.INGRESO,
        es_ingreso_operativo=False,
        descripcion="Entradas bancarias efectivas procedentes de subvenciones públicas.",
    ),
    DefinicionCategoria(
        codigo="FINANCIACION_RECIBIDA",
        nombre="Financiación y Préstamos Recibidos",
        naturaleza=NaturalezaCategoria.FINANCIERO,
        direccion_esperada=DireccionMovimiento.INGRESO,
        es_ingreso_operativo=False,
        descripcion="Disposición de préstamos o líneas de financiación (no es ingreso operativo).",
    ),
    DefinicionCategoria(
        codigo="OTROS",
        nombre="Otros",
        naturaleza=NaturalezaCategoria.NO_OPERATIVO,
        direccion_esperada=DireccionMovimiento.AMBOS,
        es_ingreso_operativo=False,
        descripcion="Categoría residual para partidas excepcionales o pendientes de clasificación.",
    ),
)


def cargar_categorias_iniciales(session: Session) -> dict[str, int]:
    """Inserta las categorías base que no existan aún sin sobrescribir las existentes.

    No realiza `commit()` para respetar la gestión transaccional del llamador.
    """
    codigos_existentes = set(session.scalars(select(Categoria.codigo)).all())
    insertadas = 0

    for definicion in CATEGORIAS_INICIALES:
        if definicion.codigo in codigos_existentes:
            continue

        session.add(
            Categoria(
                codigo=definicion.codigo,
                nombre=definicion.nombre,
                naturaleza=definicion.naturaleza,
                direccion_esperada=definicion.direccion_esperada,
                es_ingreso_operativo=definicion.es_ingreso_operativo,
                activa=True,
                descripcion=definicion.descripcion,
            )
        )
        insertadas += 1

    session.flush()
    return {
        "insertadas": insertadas,
        "existentes": len(CATEGORIAS_INICIALES) - insertadas,
    }
