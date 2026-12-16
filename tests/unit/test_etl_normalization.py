"""Pruebas unitarias de normalización de texto, fechas e importes Decimal."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest

from obra_civil.db.models.enums import TipoFlujo
from obra_civil.etl.normalization import (
    determinar_tipo_flujo,
    extraer_contraparte,
    normalizar_texto,
    parsear_decimal,
    parsear_fecha,
)


def test_normalizar_texto_elimina_tildes_y_puntuacion() -> None:
    assert normalizar_texto("TRF. José  García, S.L.") == "TRF JOSE GARCIA S L"
    assert normalizar_texto("  camión/excavación #01 ") == "CAMION EXCAVACION 01"
    assert normalizar_texto(None) == ""
    assert normalizar_texto(float("nan")) == ""


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("-864,77 €", Decimal("-864.77")),
        ("1.366,82 €", Decimal("1366.82")),
        ("12.732,17 €", Decimal("12732.17")),
        ("1,234.56 EUR", Decimal("1234.56")),
        ("-864.77", Decimal("-864.77")),  # No debe corromperse multiplicando por 100
        (-864.77, Decimal("-864.77")),  # Float nativo preservado con exactitud
        (1500, Decimal("1500.00")),
        (Decimal("0"), Decimal("0.00")),
        ("0,00 €", Decimal("0.00")),
        ("1.234.567", Decimal("1234567.00")),
    ],
)
def test_parsear_decimal_formatos_validos(entrada: object, esperado: Decimal) -> None:
    resultado = parsear_decimal(entrada)
    assert isinstance(resultado, Decimal)
    assert resultado == esperado


@pytest.mark.parametrize("entrada", [None, "", "   ", "abc", True, False, float("nan")])
def test_parsear_decimal_invalidos(entrada: object) -> None:
    assert parsear_decimal(entrada) is None


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("02/01/2026", date(2026, 1, 2)),
        ("2026-01-02", date(2026, 1, 2)),
        ("15-03-2026", date(2026, 3, 15)),
        (date(2026, 5, 1), date(2026, 5, 1)),
        (datetime(2026, 5, 1, 12, 30), date(2026, 5, 1)),
    ],
)
def test_parsear_fecha_formatos_validos(entrada: object, esperado: date) -> None:
    assert parsear_fecha(entrada) == esperado


def test_parsear_fecha_invalidas() -> None:
    assert parsear_fecha("fecha-invalida") is None
    assert parsear_fecha(None) is None
    assert parsear_fecha("") is None


def test_extraer_contraparte_elimina_prefijos() -> None:
    assert extraer_contraparte("TRF. CLIENTE_FICTICIO_01") == "CLIENTE_FICTICIO_01"
    assert extraer_contraparte("RCBO. TALLER_DEMO") == "TALLER_DEMO"
    assert extraer_contraparte("CARGO AGENCIA_TRIBUTARIA_DEMO") == "AGENCIA_TRIBUTARIA_DEMO"
    assert extraer_contraparte("COMISION BANCO_DEMO") == "COMISION BANCO_DEMO"
    assert extraer_contraparte(None) == "NO_IDENTIFICADO"
    assert extraer_contraparte("   ") == "NO_IDENTIFICADO"


def test_determinar_tipo_flujo() -> None:
    assert determinar_tipo_flujo(Decimal("10.00")) == TipoFlujo.INGRESO
    assert determinar_tipo_flujo(Decimal("-10.00")) == TipoFlujo.GASTO
    assert determinar_tipo_flujo(Decimal("0.00")) == TipoFlujo.NEUTRO
    assert determinar_tipo_flujo(None) is None
