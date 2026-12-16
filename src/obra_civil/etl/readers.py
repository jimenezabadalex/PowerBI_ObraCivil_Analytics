"""Lectores parametrizables de extractos bancarios CSV y Excel para la V2.

Aceptan tanto rutas en disco como flujos binarios en memoria (`BytesIO` o archivos
subidos desde Streamlit) sin acoplar la lógica ETL a la interfaz ni a rutas fijas.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import pandas as pd

from obra_civil.db.models.enums import FormatoImportacion, TipoFlujo
from obra_civil.etl.normalization import (
    determinar_tipo_flujo,
    extraer_contraparte,
    normalizar_texto,
    parsear_decimal,
    parsear_fecha,
)

COLUMNAS_OBLIGATORIAS_DEFECTO: tuple[str, ...] = (
    "Fecha de la operación",
    "Fecha valor",
    "Concepto",
    "Importe",
)


@dataclass(frozen=True)
class PerfilImportacion:
    """Define el formato y mapeo de columnas de un extracto bancario."""

    formato: FormatoImportacion = FormatoImportacion.CSV
    separador: str | None = None  # None activa autodetección entre ';' y ','
    codificacion: str = "utf-8-sig"
    fila_cabecera: int = 0
    col_fecha_operacion: str = "Fecha de la operación"
    col_fecha_valor: str = "Fecha valor"
    col_concepto: str = "Concepto"
    col_importe: str = "Importe"
    col_saldo: str | None = "Saldo"
    col_nro_apunte: str | None = "Nro. Apunte"
    dayfirst: bool = True

    @property
    def columnas_obligatorias(self) -> tuple[str, ...]:
        return (
            self.col_fecha_operacion,
            self.col_fecha_valor,
            self.col_concepto,
            self.col_importe,
        )


@dataclass(frozen=True)
class RegistroMovimientoCrudo:
    """Representación normalizada de una fila leída antes de persistir en MySQL."""

    fila_origen: int
    fecha_operacion: date | None
    fecha_valor: date | None
    nro_apunte: str | None
    concepto_original: str
    concepto_normalizado: str
    contraparte_extraida: str
    importe: Decimal | None
    saldo: Decimal | None
    tipo_flujo: TipoFlujo | None
    errores: tuple[str, ...] = ()

    @property
    def es_valido(self) -> bool:
        return len(self.errores) == 0


@dataclass
class ResultadoLectura:
    """Resultado completo de la lectura y validación inicial de un archivo bancario."""

    nombre_archivo: str
    hash_archivo: str
    formato: FormatoImportacion
    registros: list[RegistroMovimientoCrudo] = field(default_factory=list)
    errores_estructura: list[str] = field(default_factory=list)

    @property
    def filas_totales(self) -> int:
        return len(self.registros)

    @property
    def es_estructuralmente_valido(self) -> bool:
        return len(self.errores_estructura) == 0


def _leer_bytes(
    fuente: Path | bytes | BinaryIO,
    nombre_archivo: str | None,
) -> tuple[bytes, str]:
    """Extrae el contenido binario y el nombre lógico del archivo de entrada."""
    if isinstance(fuente, Path):
        if not fuente.exists():
            raise FileNotFoundError(f"No se encuentra el archivo de entrada: {fuente}")
        return fuente.read_bytes(), nombre_archivo or fuente.name

    if isinstance(fuente, (bytes, bytearray)):
        return bytes(fuente), nombre_archivo or "archivo_en_memoria.csv"

    posicion_inicial = fuente.tell() if hasattr(fuente, "tell") else None
    contenido = fuente.read()
    if posicion_inicial is not None and hasattr(fuente, "seek"):
        fuente.seek(posicion_inicial)

    if isinstance(contenido, str):
        contenido = contenido.encode("utf-8")

    nombre = nombre_archivo or getattr(fuente, "name", "archivo_en_memoria.csv")
    return bytes(contenido), Path(str(nombre)).name


def _inferir_formato(nombre_archivo: str) -> FormatoImportacion:
    extension = Path(nombre_archivo).suffix.lower()
    if extension in {".xlsx", ".xls"}:
        return FormatoImportacion.XLSX
    return FormatoImportacion.CSV


def _detectar_separador_csv(muestra: str) -> str:
    primera_linea = next((linea for linea in muestra.splitlines() if linea.strip()), "")
    if primera_linea.count(";") >= primera_linea.count(","):
        return ";"
    return ","


def _cargar_dataframe(contenido: bytes, perfil: PerfilImportacion) -> pd.DataFrame:
    if perfil.formato == FormatoImportacion.XLSX:
        return pd.read_excel(BytesIO(contenido), header=perfil.fila_cabecera, dtype=object)

    # Intenta la codificación configurada y cae a latin-1 si el banco exportó en ANSI/Windows-1252.
    codificaciones = [perfil.codificacion]
    if perfil.codificacion.lower() not in {"latin-1", "cp1252"}:
        codificaciones.append("cp1252")

    ultimo_error: Exception | None = None
    for codificacion in codificaciones:
        try:
            texto_muestra = contenido[:4096].decode(codificacion)
            separador = perfil.separador or _detectar_separador_csv(texto_muestra)
            return pd.read_csv(
                BytesIO(contenido),
                sep=separador,
                encoding=codificacion,
                header=perfil.fila_cabecera,
                dtype=object,
            )
        except UnicodeDecodeError as exc:
            ultimo_error = exc

    raise ValueError(f"No se pudo decodificar el archivo CSV: {ultimo_error}")


def leer_archivo_movimientos(
    fuente: Path | bytes | BinaryIO,
    *,
    nombre_archivo: str | None = None,
    perfil: PerfilImportacion | None = None,
) -> ResultadoLectura:
    """Valida la estructura de un CSV/Excel y normaliza cada fila sin modificar la BD."""
    contenido, nombre = _leer_bytes(fuente, nombre_archivo)
    hash_archivo = hashlib.sha256(contenido).hexdigest()

    if perfil is None:
        formato_inferido = _inferir_formato(nombre)
        perfil = PerfilImportacion(
            formato=formato_inferido,
            fila_cabecera=3 if formato_inferido == FormatoImportacion.XLSX else 0,
        )

    if not contenido.strip():
        return ResultadoLectura(
            nombre_archivo=nombre,
            hash_archivo=hash_archivo,
            formato=perfil.formato,
            errores_estructura=["El archivo de entrada está vacío."],
        )

    dataframe = _cargar_dataframe(contenido, perfil)
    dataframe.columns = dataframe.columns.astype(str).str.strip()

    faltantes = [
        columna for columna in perfil.columnas_obligatorias if columna not in dataframe.columns
    ]
    if faltantes:
        return ResultadoLectura(
            nombre_archivo=nombre,
            hash_archivo=hash_archivo,
            formato=perfil.formato,
            errores_estructura=[
                "Faltan columnas obligatorias: " + ", ".join(faltantes),
            ],
        )

    # Descarta filas completamente vacías frecuentes al final de exportaciones Excel/CSV.
    dataframe = dataframe.dropna(how="all")

    registros: list[RegistroMovimientoCrudo] = []
    tiene_saldo = perfil.col_saldo is not None and perfil.col_saldo in dataframe.columns
    tiene_apunte = perfil.col_nro_apunte is not None and perfil.col_nro_apunte in dataframe.columns

    for idx, fila in dataframe.iterrows():
        errores: list[str] = []
        fila_origen = int(idx) + perfil.fila_cabecera + 2  # Número de fila legible (base 1 + cabecera)

        fecha_op = parsear_fecha(fila[perfil.col_fecha_operacion], dayfirst=perfil.dayfirst)
        if fecha_op is None:
            errores.append("Fecha de la operación inválida o vacía.")

        fecha_val = parsear_fecha(fila[perfil.col_fecha_valor], dayfirst=perfil.dayfirst)
        if fecha_val is None:
            # Si falta fecha valor pero existe fecha operación, se señala como error explícito.
            errores.append("Fecha valor inválida o vacía.")

        raw_concepto = fila[perfil.col_concepto]
        concepto_original = "" if pd.isna(raw_concepto) else str(raw_concepto).strip()
        if not concepto_original:
            errores.append("Concepto vacío.")

        importe = parsear_decimal(fila[perfil.col_importe])
        if importe is None:
            errores.append("Importe inválido o vacío.")

        saldo: Decimal | None = None
        if tiene_saldo:
            raw_saldo = fila[perfil.col_saldo]
            if not pd.isna(raw_saldo) and str(raw_saldo).strip() != "":
                saldo = parsear_decimal(raw_saldo)
                if saldo is None:
                    errores.append("Saldo con formato numérico inválido.")

        nro_apunte: str | None = None
        if tiene_apunte:
            raw_apunte = fila[perfil.col_nro_apunte]
            if not pd.isna(raw_apunte):
                apunte_limpio = str(raw_apunte).strip()
                nro_apunte = apunte_limpio or None

        registros.append(
            RegistroMovimientoCrudo(
                fila_origen=fila_origen,
                fecha_operacion=fecha_op,
                fecha_valor=fecha_val,
                nro_apunte=nro_apunte,
                concepto_original=concepto_original,
                concepto_normalizado=normalizar_texto(concepto_original),
                contraparte_extraida=extraer_contraparte(concepto_original),
                importe=importe,
                saldo=saldo,
                tipo_flujo=determinar_tipo_flujo(importe),
                errores=tuple(errores),
            )
        )

    return ResultadoLectura(
        nombre_archivo=nombre,
        hash_archivo=hash_archivo,
        formato=perfil.formato,
        registros=registros,
    )
