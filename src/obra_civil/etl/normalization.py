"""Normalización determinista de textos, fechas, importes Decimal y contrapartes.

Reutiliza y evoluciona las reglas validadas de la V1 eliminando la pérdida de
precisión de `float` y protegiendo frente a la corrupción de separadores decimales.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Sequence

import pandas as pd

from obra_civil.db.models.enums import TipoFlujo

DOS_DECIMALES = Decimal("0.01")

PREFIJOS_BANCARIOS_DEFECTO: tuple[str, ...] = (
    "TRANSFERENCIA ",
    "TRANSF.",
    "TRANSF ",
    "TRF.",
    "TRF ",
    "RCBO.",
    "RCBO ",
    "RECIBO ",
    "CARGO ",
    "ABONO ",
    "ADEUDO ",
)

FORMATOS_FECHA_EXPLICITOS: tuple[str, ...] = (
    "%d/%m/%Y",
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%Y/%m/%d",
    "%d/%m/%y",
)


def normalizar_texto(texto: object) -> str:
    """Convierte textos bancarios heterogéneos en una forma comparable estable.

    Ejemplo:
        'TRF. José  García, S.L.' -> 'TRF JOSE GARCIA S L'
    """
    if texto is None or pd.isna(texto):
        return ""

    cadena = str(texto).upper().strip()
    cadena = unicodedata.normalize("NFD", cadena)
    cadena = "".join(
        caracter
        for caracter in cadena
        if unicodedata.category(caracter) != "Mn"
    )
    cadena = re.sub(r"[^A-Z0-9]+", " ", cadena)
    cadena = re.sub(r"\s+", " ", cadena).strip()
    return cadena


def parsear_decimal(valor: object) -> Decimal | None:
    """Convierte importes monetarios españoles, internacionales o numéricos a `Decimal(14,2)`.

    Reglas de parseo seguro:
    - Valores `Decimal`, `int` o `float` nativos preservan su separador decimal
      (evita el fallo de V1 al aplicar `.replace('.', '')` sobre números ya parseados).
    - Cadenas con punto y coma (p. ej. `1.366,82 €` o `1,366.82`): el último
      separador se interpreta como decimal y el otro como separador de miles.
    - Cadenas solo con coma (`-864,77 €`): la coma se interpreta como decimal,
      salvo que aparezcan múltiples comas (separadores de miles).
    - Cadenas solo con punto (`-864.77`): un único punto se interpreta como decimal;
      múltiples puntos (`1.234.567`) se eliminan como separadores de miles.
    """
    if valor is None or isinstance(valor, bool):
        return None

    if isinstance(valor, Decimal):
        if valor.is_nan() or valor.is_infinite():
            return None
        return valor.quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)

    if isinstance(valor, (int, float)):
        if pd.isna(valor):
            return None
        try:
            return Decimal(str(valor)).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)
        except InvalidOperation:
            return None

    if pd.isna(valor):
        return None

    texto = (
        str(valor)
        .strip()
        .replace("\xa0", "")
        .replace("€", "")
        .replace("EUR", "")
        .replace("eur", "")
        .replace(" ", "")
    )
    if not texto:
        return None

    tiene_coma = "," in texto
    tiene_punto = "." in texto

    if tiene_coma and tiene_punto:
        if texto.rfind(",") > texto.rfind("."):
            # Formato español: 12.732,17 -> 12732.17
            texto = texto.replace(".", "").replace(",", ".")
        else:
            # Formato anglosajón: 12,732.17 -> 12732.17
            texto = texto.replace(",", "")
    elif tiene_coma:
        if texto.count(",") == 1:
            texto = texto.replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif tiene_punto:
        if texto.count(".") > 1:
            texto = texto.replace(".", "")

    try:
        numero = Decimal(texto)
    except InvalidOperation:
        return None

    if numero.is_nan() or numero.is_infinite():
        return None

    return numero.quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)


def parsear_fecha(valor: object, *, dayfirst: bool = True) -> date | None:
    """Convierte un valor de fecha a `datetime.date` de forma determinista."""
    if valor is None or isinstance(valor, bool):
        return None

    if isinstance(valor, datetime):
        if pd.isna(valor):
            return None
        return valor.date()

    if isinstance(valor, date):
        return valor

    if pd.isna(valor):
        return None

    texto = str(valor).strip()
    if not texto:
        return None

    # Intenta formatos explícitos para evitar ambigüedad mes/día y avisos de pandas.
    for formato in FORMATOS_FECHA_EXPLICITOS:
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue

    fecha_pd = pd.to_datetime(texto, errors="coerce", dayfirst=dayfirst)
    if pd.isna(fecha_pd):
        return None
    return fecha_pd.date()


def extraer_contraparte(
    concepto: object,
    *,
    prefijos: Sequence[str] = PREFIJOS_BANCARIOS_DEFECTO,
) -> str:
    """Elimina prefijos bancarios habituales para extraer la contraparte legible."""
    if concepto is None or pd.isna(concepto):
        return "NO_IDENTIFICADO"

    texto = str(concepto).strip()
    if not texto:
        return "NO_IDENTIFICADO"

    texto_upper = texto.upper()
    for prefijo in prefijos:
        if texto_upper.startswith(prefijo.upper()):
            limpio = texto[len(prefijo):].strip()
            return limpio if limpio else "NO_IDENTIFICADO"

    return texto


def determinar_tipo_flujo(importe: Decimal | None) -> TipoFlujo | None:
    """Determina el sentido de tesorería a partir del signo del importe Decimal."""
    if importe is None:
        return None
    if importe > Decimal("0.00"):
        return TipoFlujo.INGRESO
    if importe < Decimal("0.00"):
        return TipoFlujo.GASTO
    return TipoFlujo.NEUTRO
