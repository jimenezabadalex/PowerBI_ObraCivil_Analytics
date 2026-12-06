import re
import unicodedata

import pandas as pd


def convertir_a_numero(serie):
    """
    Convierte valores monetarios españoles en números.

    Ejemplos:
        '-864,77 €'   -> -864.77
        '1.366,82 €'  -> 1366.82
        '12.732,17 €' -> 12732.17
    """

    texto = (
        serie
        .astype(str)
        .str.strip()
        .str.replace("\xa0", "", regex=False)
        .str.replace("€", "", regex=False)
        .str.replace(" ", "", regex=False)
        .str.replace(".", "", regex=False)
        .str.replace(",", ".", regex=False)
    )

    return pd.to_numeric(
        texto,
        errors="coerce",
    )


def convertir_a_fecha(serie):
    """
    Convierte fechas al formato temporal de Pandas.
    Los valores incorrectos se transforman en NaT.
    """

    return pd.to_datetime(
        serie,
        errors="coerce",
        dayfirst=True,
    )


def normalizar_texto(texto):
    """
    Convierte textos diferentes en una forma comparable.

    Ejemplo:
        'TRF. José  García, S.L.'
        ->
        'TRF JOSE GARCIA S L'
    """

    if pd.isna(texto):
        return ""

    texto = str(texto).upper().strip()

    # Separar letras y signos diacríticos.
    texto = unicodedata.normalize("NFD", texto)

    # Eliminar tildes y otros signos diacríticos.
    texto = "".join(
        caracter
        for caracter in texto
        if unicodedata.category(caracter) != "Mn"
    )

    # Sustituir puntuación por espacios.
    texto = re.sub(
        r"[^A-Z0-9]+",
        " ",
        texto,
    )

    # Convertir múltiples espacios en uno.
    texto = re.sub(
        r"\s+",
        " ",
        texto,
    ).strip()

    return texto


def obtener_contraparte(concepto):
    """
    Elimina prefijos bancarios habituales para obtener
    una contraparte más legible.

    La contraparte puede ser un cliente, proveedor,
    persona, organismo público o entidad financiera.
    """

    if pd.isna(concepto):
        return "NO_IDENTIFICADO"

    texto = str(concepto).strip()
    texto_normalizado = texto.upper()

    prefijos = [
        "RCBO.",
        "RCBO ",
        "TRF.",
        "TRF ",
        "TRANSF.",
        "TRANSF ",
    ]

    for prefijo in prefijos:
        if texto_normalizado.startswith(prefijo):
            texto = texto[len(prefijo):].strip()
            break

    return texto