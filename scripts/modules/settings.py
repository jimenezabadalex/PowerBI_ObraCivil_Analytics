from pathlib import Path


# La raíz se obtiene desde la ubicación real del proyecto.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "movimientos_bancarios_2025_2026.xlsx"
)

RULES_FILE = (
    PROJECT_ROOT
    / "config"
    / "categorias.json"
)

PROCESSED_DIR = (
    PROJECT_ROOT
    / "data"
    / "processed"
)

OUTPUT_DIR = (
    PROJECT_ROOT
    / "output"
)

OUTPUT_FILE = (
    PROCESSED_DIR
    / "movimientos_enriquecidos.csv"
)

PENDING_FILE = (
    OUTPUT_DIR
    / "conceptos_pendientes.csv"
)

# El Excel contiene tres filas anteriores a la cabecera real.
EXCEL_HEADER_ROW = 3

COLUMNAS_OBLIGATORIAS = [
    "Fecha de la operación",
    "Fecha valor",
    "Concepto",
    "Importe",
    "Saldo",
    "Nro. Apunte",
]

COLUMNAS_FINALES = [
    "Fecha de la operación",
    "Fecha valor",
    "Concepto",
    "Contraparte",
    "Categoria",
    "Tipo",
    "Importe",
    "Saldo",
    "Nro. Apunte",
]