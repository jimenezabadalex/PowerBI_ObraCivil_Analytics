"""Enumeraciones de dominio para el modelo relacional V2."""

from __future__ import annotations

import enum


class FormatoImportacion(str, enum.Enum):
    CSV = "CSV"
    XLSX = "XLSX"


class EstadoLoteImportacion(str, enum.Enum):
    BORRADOR = "BORRADOR"
    CONFIRMADO = "CONFIRMADO"
    CANCELADO = "CANCELADO"
    ERROR = "ERROR"


class NaturalezaCategoria(str, enum.Enum):
    OPERATIVO = "OPERATIVO"
    FISCAL = "FISCAL"
    FINANCIERO = "FINANCIERO"
    ADMINISTRATIVO = "ADMINISTRATIVO"
    NO_OPERATIVO = "NO_OPERATIVO"


class DireccionMovimiento(str, enum.Enum):
    INGRESO = "INGRESO"
    GASTO = "GASTO"
    AMBOS = "AMBOS"


class TipoCoincidenciaRegla(str, enum.Enum):
    CONTIENE = "CONTIENE"
    EMPIEZA_POR = "EMPIEZA_POR"
    EXACTA = "EXACTA"
    REGEX = "REGEX"


class TipoContraparte(str, enum.Enum):
    CLIENTE = "CLIENTE"
    PROVEEDOR = "PROVEEDOR"
    MIXTO = "MIXTO"
    ORGANISMO_PUBLICO = "ORGANISMO_PUBLICO"
    ENTIDAD_FINANCIERA = "ENTIDAD_FINANCIERA"
    OTRO = "OTRO"


class TipoFlujo(str, enum.Enum):
    INGRESO = "INGRESO"
    GASTO = "GASTO"
    NEUTRO = "NEUTRO"


class EstadoClasificacion(str, enum.Enum):
    AUTO = "AUTO"
    AMBIGUO = "AMBIGUO"
    SIN_CLASIFICAR = "SIN_CLASIFICAR"
    REVISADO_MANUAL = "REVISADO_MANUAL"


class LineaNegocio(str, enum.Enum):
    OBRA_CIVIL = "OBRA_CIVIL"
    AGRICOLA = "AGRICOLA"
    OTROS = "OTROS"


class EstadoFactura(str, enum.Enum):
    EMITIDA = "EMITIDA"
    PARCIALMENTE_COBRADA = "PARCIALMENTE_COBRADA"
    COBRADA = "COBRADA"
    ANULADA = "ANULADA"


class EstadoPrestamo(str, enum.Enum):
    ACTIVO = "ACTIVO"
    AMORTIZADO = "AMORTIZADO"
    CANCELADO = "CANCELADO"


class EstadoCuotaPrestamo(str, enum.Enum):
    PENDIENTE = "PENDIENTE"
    PAGADA = "PAGADA"
    CONCILIADA = "CONCILIADA"


class EstadoSubvencion(str, enum.Enum):
    SOLICITADA = "SOLICITADA"
    CONCEDIDA = "CONCEDIDA"
    PARCIALMENTE_COBRADA = "PARCIALMENTE_COBRADA"
    COBRADA = "COBRADA"
    DENEGADA = "DENEGADA"
    RENUNCIADA = "RENUNCIADA"


class PeriodoFiscal(str, enum.Enum):
    T1 = "T1"
    T2 = "T2"
    T3 = "T3"
    T4 = "T4"
    ANUAL = "ANUAL"


class EstadoEstimacionFiscal(str, enum.Enum):
    ESTIMACION_BORRADOR = "ESTIMACION_BORRADOR"
    ESTIMACION_VALIDADA = "ESTIMACION_VALIDADA"
    CONTRASTADA_ASESORIA = "CONTRASTADA_ASESORIA"


class OrigenAuditoria(str, enum.Enum):
    STREAMLIT = "STREAMLIT"
    ETL = "ETL"
    CLI = "CLI"
