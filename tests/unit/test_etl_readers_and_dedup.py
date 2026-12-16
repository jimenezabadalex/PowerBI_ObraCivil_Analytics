"""Pruebas unitarias de lectores CSV/Excel, deduplicación, discontinuidades y métricas."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest

from obra_civil.db.models.enums import FormatoImportacion, TipoFlujo
from obra_civil.etl.deduplication import (
    calcular_clave_natural_suave,
    evaluar_duplicados,
)
from obra_civil.etl.discontinuities import detectar_discontinuidades
from obra_civil.etl.readers import (
    PerfilImportacion,
    RegistroMovimientoCrudo,
    leer_archivo_movimientos,
)
from obra_civil.etl.validation import MetricasLote, validar_coherencia_metricas

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CSV_SINTETICO = PROJECT_ROOT / "data" / "synthetic" / "movimientos_sinteticos_demo.csv"


def test_leer_csv_sintetico_demo_sin_errores_ni_discontinuidades() -> None:
    lectura = leer_archivo_movimientos(CSV_SINTETICO)

    assert lectura.es_estructuralmente_valido is True
    assert lectura.formato == FormatoImportacion.CSV
    assert lectura.filas_totales == 10
    assert all(reg.es_valido for reg in lectura.registros)
    assert lectura.registros[0].importe == Decimal("4850.00")
    assert lectura.registros[1].importe == Decimal("-345.50")

    alertas = detectar_discontinuidades(lectura.registros)
    assert alertas == []


def test_leer_excel_sintetico_en_memoria_con_cabecera_en_fila_3() -> None:
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        # Simula 3 filas de cabecera bancaria previas al encabezado real (formato V1).
        df_dummy = pd.DataFrame([["Extracto Demo"], ["Cuenta Demo"], [""]])
        df_dummy.to_excel(writer, index=False, header=False, startrow=0)
        df_movs = pd.DataFrame(
            [
                {
                    "Fecha de la operación": "01/02/2026",
                    "Fecha valor": "01/02/2026",
                    "Concepto": "TRF. CLIENTE_FICTICIO_XLSX",
                    "Importe": 1250.5,
                    "Saldo": 5000.5,
                    "Nro. Apunte": "XLS-01",
                }
            ]
        )
        df_movs.to_excel(writer, index=False, startrow=3)

    buffer.seek(0)
    lectura = leer_archivo_movimientos(
        buffer,
        nombre_archivo="extracto_demo.xlsx",
        perfil=PerfilImportacion(formato=FormatoImportacion.XLSX, fila_cabecera=3),
    )

    assert lectura.es_estructuralmente_valido is True
    assert lectura.filas_totales == 1
    assert lectura.registros[0].es_valido is True
    assert lectura.registros[0].importe == Decimal("1250.50")
    assert lectura.registros[0].saldo == Decimal("5000.50")


def test_leer_csv_con_columnas_faltantes_y_filas_invalidas() -> None:
    csv_invalido = b"Fecha;Concepto\n01/01/2026;DEMO\n"
    lectura_err = leer_archivo_movimientos(csv_invalido, nombre_archivo="mal.csv")
    assert lectura_err.es_estructuralmente_valido is False
    assert "Faltan columnas obligatorias" in lectura_err.errores_estructura[0]

    csv_fila_mala = (
        "Fecha de la operación;Fecha valor;Concepto;Importe;Saldo;Nro. Apunte\n"
        "01/01/2026;01/01/2026;TRF. DEMO OK;100,00 €;100,00 €;A1\n"
        "fecha-mal;01/01/2026;;no-numero;100,00 €;A2\n"
    ).encode("utf-8")
    lectura_mixta = leer_archivo_movimientos(csv_fila_mala, nombre_archivo="mixto.csv")
    assert lectura_mixta.es_estructuralmente_valido is True
    assert lectura_mixta.registros[0].es_valido is True
    assert lectura_mixta.registros[1].es_valido is False
    assert len(lectura_mixta.registros[1].errores) == 3


def test_evaluar_duplicados_idempotencia_y_posibles_duplicados() -> None:
    reg1 = RegistroMovimientoCrudo(
        fila_origen=2,
        fecha_operacion=date(2026, 1, 5),
        fecha_valor=date(2026, 1, 5),
        nro_apunte=None,
        concepto_original="RCBO. ESTACION_DEMO",
        concepto_normalizado="RCBO ESTACION DEMO",
        contraparte_extraida="ESTACION_DEMO",
        importe=Decimal("-50.00"),
        saldo=Decimal("950.00"),
        tipo_flujo=TipoFlujo.GASTO,
    )
    # Mismo movimiento repetido dentro del mismo archivo (mismo día, sin apunte).
    reg2 = RegistroMovimientoCrudo(
        fila_origen=3,
        fecha_operacion=date(2026, 1, 5),
        fecha_valor=date(2026, 1, 5),
        nro_apunte=None,
        concepto_original="RCBO. ESTACION_DEMO",
        concepto_normalizado="RCBO ESTACION DEMO",
        contraparte_extraida="ESTACION_DEMO",
        importe=Decimal("-50.00"),
        saldo=Decimal("950.00"),
        tipo_flujo=TipoFlujo.GASTO,
    )

    primera = evaluar_duplicados(
        cuenta_codigo="CTA_DEMO",
        registros_validos=[reg1, reg2],
        hashes_existentes=set(),
    )
    assert primera[0].hash_deduplicacion != primera[1].hash_deduplicacion
    assert primera[0].posible_duplicado is False
    assert primera[1].posible_duplicado is True

    # Reimportación exacta: ambos hashes ya existen -> se marcan como existentes.
    hashes_guardados = {item.hash_deduplicacion for item in primera}
    segunda = evaluar_duplicados(
        cuenta_codigo="CTA_DEMO",
        registros_validos=[reg1, reg2],
        hashes_existentes=hashes_guardados,
    )
    assert all(item.ya_existe_en_bd for item in segunda)

    # Coincidencia suave con distinto apunte -> posible duplicado a revisar.
    reg_otro_apunte = RegistroMovimientoCrudo(
        fila_origen=4,
        fecha_operacion=date(2026, 1, 5),
        fecha_valor=date(2026, 1, 5),
        nro_apunte="AP-999",
        concepto_original="RCBO. ESTACION_DEMO",
        concepto_normalizado="RCBO ESTACION DEMO",
        contraparte_extraida="ESTACION_DEMO",
        importe=Decimal("-50.00"),
        saldo=Decimal("900.00"),
        tipo_flujo=TipoFlujo.GASTO,
    )
    claves_suaves = {calcular_clave_natural_suave(date(2026, 1, 5), Decimal("-50.00"), "RCBO ESTACION DEMO")}
    tercera = evaluar_duplicados(
        cuenta_codigo="CTA_DEMO",
        registros_validos=[reg_otro_apunte],
        hashes_existentes=hashes_guardados,
        claves_suaves_existentes=claves_suaves,
    )
    assert tercera[0].ya_existe_en_bd is False
    assert tercera[0].posible_duplicado is True


def test_detectar_discontinuidades_orden_descendente_saltos_y_huecos() -> None:
    lectura = leer_archivo_movimientos(CSV_SINTETICO)
    # Orden inverso (más reciente primero): no debe generar falsos positivos.
    alertas_desc = detectar_discontinuidades(list(reversed(lectura.registros)))
    assert alertas_desc == []

    # Salto de saldo histórico y hueco temporal (> 35 días).
    reg_salto = RegistroMovimientoCrudo(
        fila_origen=2,
        fecha_operacion=date(2026, 4, 15),
        fecha_valor=date(2026, 4, 15),
        nro_apunte="SIM-99",
        concepto_original="TRF. CLIENTE_DEMO",
        concepto_normalizado="TRF CLIENTE DEMO",
        contraparte_extraida="CLIENTE_DEMO",
        importe=Decimal("1000.00"),
        saldo=Decimal("20000.00"),  # Esperado: 15894.85 + 1000.00 = 16894.85
        tipo_flujo=TipoFlujo.INGRESO,
    )
    alertas = detectar_discontinuidades(
        [reg_salto],
        ultimo_movimiento_historico=(date(2026, 1, 30), Decimal("15894.85")),
        max_dias_hueco=35,
    )
    tipos = {alerta.tipo for alerta in alertas}
    assert tipos == {"HUECO_TEMPORAL", "SALTO_SALDO_HISTORICO"}


def test_metricas_lote_admite_movimientos_neutros() -> None:
    metricas = MetricasLote(
        total_filas=3,
        filas_validas=3,
        filas_con_errores=0,
        nuevos=3,
        existentes=0,
        posibles_duplicados=0,
        alertas_discontinuidad=0,
        ingresos=1,
        gastos=1,
        neutros=1,
        clasificados_auto=2,
        ambiguos=0,
        sin_clasificar=1,
        fecha_min=date(2026, 1, 1),
        fecha_max=date(2026, 1, 3),
    )
    validar_coherencia_metricas(metricas)
    assert metricas.porcentaje_clasificado == pytest.approx(66.67)
