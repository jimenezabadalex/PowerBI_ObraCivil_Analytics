from pathlib import Path
import pandas as pd


# =========================
# CONFIGURACIÓN
# =========================

INPUT_FILE = Path(
    "data/raw/movimientos_bancarios_2025_2026.xlsx"
)

OUTPUT_DIR = Path("output")
OUTPUT_FILE = OUTPUT_DIR / "conceptos_unicos.csv"

CONCEPTO_COLUMN = "Concepto"


# =========================
# CREAR CARPETA OUTPUT
# =========================

OUTPUT_DIR.mkdir(exist_ok=True)


# =========================
# CARGAR EXCEL
# =========================
df = pd.read_excel(
    INPUT_FILE,
    header=3
)
# =========================
# LIMPIEZA BÁSICA
# =========================

conceptos = (
    df[CONCEPTO_COLUMN]
    .dropna()
    .astype(str)
    .str.strip()
)


# =========================
# AGRUPAR CONCEPTOS
# =========================

resultado = (
    conceptos
    .value_counts()
    .reset_index()
)

resultado.columns = [
    "Concepto",
    "Frecuencia"
]


# =========================
# ORDENAR
# =========================

resultado = resultado.sort_values(
    by="Frecuencia",
    ascending=False
)


# =========================
# EXPORTAR CSV
# =========================

resultado.to_csv(
    OUTPUT_FILE,
    index=False,
    encoding="utf-8-sig"
)


# =========================
# RESUMEN
# =========================

print("=" * 50)
print("EXTRACCIÓN COMPLETADA")
print("=" * 50)
print(f"Movimientos analizados: {len(df)}")
print(f"Conceptos únicos: {len(resultado)}")
print("")
print(f"Archivo generado:")
print(OUTPUT_FILE)
print("=" * 50)