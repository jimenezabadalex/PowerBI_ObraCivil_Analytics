import json

import pandas as pd


def preparar_directorios(*directorios):
    """
    Crea los directorios que no existan.
    """

    for directorio in directorios:
        directorio.mkdir(
            parents=True,
            exist_ok=True,
        )


def cargar_movimientos(
    input_file,
    header_row,
):
    """
    Carga el Excel bancario y limpia los nombres
    de las columnas.
    """

    if not input_file.exists():
        raise FileNotFoundError(
            f"No se encuentra el archivo de entrada: {input_file}"
        )

    dataframe = pd.read_excel(
        input_file,
        header=header_row,
    )

    dataframe.columns = (
        dataframe.columns
        .astype(str)
        .str.strip()
    )

    return dataframe


def comprobar_columnas(
    dataframe,
    columnas_obligatorias,
):
    """
    Comprueba que el Excel contiene todas las columnas
    necesarias para ejecutar el proceso.
    """

    columnas_faltantes = [
        columna
        for columna in columnas_obligatorias
        if columna not in dataframe.columns
    ]

    if columnas_faltantes:
        raise ValueError(
            "Faltan columnas obligatorias: "
            + ", ".join(columnas_faltantes)
        )


def cargar_reglas(rules_file):
    """
    Carga el archivo JSON de categorías.
    """

    if not rules_file.exists():
        raise FileNotFoundError(
            f"No se encuentra el archivo de reglas: {rules_file}"
        )

    with open(
        rules_file,
        "r",
        encoding="utf-8",
    ) as archivo:
        return json.load(archivo)


def exportar_dataset(
    dataframe,
    output_file,
):
    """
    Exporta el dataset enriquecido.
    """

    dataframe.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig",
        date_format="%Y-%m-%d",
    )


def exportar_pendientes(
    dataframe,
    pending_file,
):
    """
    Exporta únicamente los conceptos que todavía
    no han podido clasificarse.
    """

    pendientes = (
        dataframe.loc[
            dataframe["Categoria"] == "SIN_CLASIFICAR",
            ["Concepto"],
        ]
        .dropna()
        .drop_duplicates()
        .sort_values("Concepto")
    )

    pendientes.to_csv(
        pending_file,
        index=False,
        header=False,
        encoding="utf-8-sig",
    )