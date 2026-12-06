import pandas as pd

from modules.normalization import normalizar_texto


def preparar_reglas(categorias):
    """
    Normaliza una sola vez todas las palabras clave.

    Esto evita repetir la normalización para cada fila
    del dataset.
    """

    reglas_normalizadas = {}

    for categoria, keywords in categorias.items():
        reglas_normalizadas[categoria] = [
            normalizar_texto(keyword)
            for keyword in keywords
            if normalizar_texto(keyword)
        ]

    return reglas_normalizadas


def obtener_tipo(importe):
    """
    Clasifica el movimiento por el signo del importe.
    """

    if pd.isna(importe):
        return "DESCONOCIDO"

    if importe > 0:
        return "Ingreso"

    if importe < 0:
        return "Gasto"

    return "Neutro"


def obtener_categoria(
    concepto,
    importe,
    reglas_normalizadas,
):
    """
    Orden de prioridad:

    1. Aplicar las reglas explícitas del JSON.
    2. Si no hay coincidencia y el importe es positivo,
       clasificarlo como Ingresos Clientes.
    3. Si no hay coincidencia y es un gasto,
       marcarlo como SIN_CLASIFICAR.
    """

    concepto_normalizado = normalizar_texto(concepto)

    for categoria, keywords in reglas_normalizadas.items():
        for keyword in keywords:
            if keyword in concepto_normalizado:
                return categoria

    if pd.notna(importe) and importe > 0:
        return "Ingresos Clientes"

    return "SIN_CLASIFICAR"