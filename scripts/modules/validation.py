def calcular_metricas(df):
    total = len(df)

    metricas = {
        "total": total,
        "clasificados": (df["Categoria"] != "SIN_CLASIFICAR").sum(),
        "sin_clasificar": (df["Categoria"] == "SIN_CLASIFICAR").sum(),
        "ingresos": (df["Tipo"] == "Ingreso").sum(),
        "gastos": (df["Tipo"] == "Gasto").sum(),
        "ingresos_clientes": (
            df["Categoria"] == "Ingresos Clientes"
        ).sum(),
        "importes_invalidos": df["Importe"].isna().sum(),
        "saldos_invalidos": df["Saldo"].isna().sum(),
        "fechas_invalidas": df["Fecha de la operación"].isna().sum(),
    }

    metricas["porcentaje_clasificado"] = (
        metricas["clasificados"] / total * 100
        if total
        else 0
    )

    return metricas


def validar_coherencia(metricas):
    if metricas["ingresos"] + metricas["gastos"] != metricas["total"]:
        raise ValueError(
            "Ingresos + gastos no coincide con el total de movimientos."
        )


def mostrar_resumen(metricas, output_file, pending_file):
    print("\n" + "=" * 50)
    print("ENRIQUECIMIENTO COMPLETADO")
    print("=" * 50)

    print(f"Movimientos:       {metricas['total']}")
    print(f"Clasificados:      {metricas['clasificados']}")
    print(f"Sin clasificar:    {metricas['sin_clasificar']}")
    print(f"Ingresos:          {metricas['ingresos']}")
    print(f"Gastos:            {metricas['gastos']}")
    print(f"Ingresos clientes: {metricas['ingresos_clientes']}")
    print(
        f"Clasificación:     "
        f"{metricas['porcentaje_clasificado']:.2f}%"
    )

    print("\nCONTROL DE CALIDAD")
    print(f"Importes inválidos: {metricas['importes_invalidos']}")
    print(f"Saldos inválidos:   {metricas['saldos_invalidos']}")
    print(f"Fechas inválidas:   {metricas['fechas_invalidas']}")

    print("\nArchivos:")
    print(output_file)
    print(pending_file)