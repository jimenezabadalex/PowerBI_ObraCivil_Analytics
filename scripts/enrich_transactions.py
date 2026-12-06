from modules.classification import (
    obtener_categoria,
    obtener_tipo,
    preparar_reglas,
)
from modules.data_io import (
    cargar_movimientos,
    cargar_reglas,
    comprobar_columnas,
    exportar_dataset,
    exportar_pendientes,
    preparar_directorios,
)
from modules.normalization import (
    convertir_a_fecha,
    convertir_a_numero,
    obtener_contraparte,
)
from modules.settings import (
    COLUMNAS_FINALES,
    COLUMNAS_OBLIGATORIAS,
    EXCEL_HEADER_ROW,
    INPUT_FILE,
    OUTPUT_DIR,
    OUTPUT_FILE,
    PENDING_FILE,
    PROCESSED_DIR,
    RULES_FILE,
)
from modules.validation import (
    calcular_metricas,
    mostrar_resumen,
    validar_coherencia,
)


def main():
    """
    Coordina el proceso completo de enriquecimiento.
    """

    # 1. Preparar carpetas.
    preparar_directorios(
        PROCESSED_DIR,
        OUTPUT_DIR,
    )

    # 2. Cargar movimientos.
    dataframe = cargar_movimientos(
        INPUT_FILE,
        EXCEL_HEADER_ROW,
    )

    # 3. Validar estructura.
    comprobar_columnas(
        dataframe,
        COLUMNAS_OBLIGATORIAS,
    )

    # 4. Normalizar importes y fechas.
    dataframe["Importe"] = convertir_a_numero(
        dataframe["Importe"]
    )

    dataframe["Saldo"] = convertir_a_numero(
        dataframe["Saldo"]
    )

    dataframe["Fecha de la operación"] = convertir_a_fecha(
        dataframe["Fecha de la operación"]
    )

    dataframe["Fecha valor"] = convertir_a_fecha(
        dataframe["Fecha valor"]
    )

    # 5. Cargar y preparar reglas.
    categorias = cargar_reglas(
        RULES_FILE
    )

    reglas_normalizadas = preparar_reglas(
        categorias
    )

    # 6. Enriquecer movimientos.
    dataframe["Tipo"] = dataframe["Importe"].apply(
        obtener_tipo
    )

    dataframe["Categoria"] = dataframe.apply(
        lambda fila: obtener_categoria(
            fila["Concepto"],
            fila["Importe"],
            reglas_normalizadas,
        ),
        axis=1,
    )

    dataframe["Contraparte"] = dataframe["Concepto"].apply(
        obtener_contraparte
    )

    # 7. Seleccionar columnas finales.
    dataframe_final = dataframe[
        COLUMNAS_FINALES
    ].copy()

    # 8. Exportar resultados.
    exportar_dataset(
        dataframe_final,
        OUTPUT_FILE,
    )

    exportar_pendientes(
        dataframe_final,
        PENDING_FILE,
    )

    # 9. Validar resultados.
    metricas = calcular_metricas(
        dataframe_final
    )

    validar_coherencia(
        metricas
    )

    mostrar_resumen(
        metricas,
        OUTPUT_FILE,
        PENDING_FILE,
    )


if __name__ == "__main__":
    main()