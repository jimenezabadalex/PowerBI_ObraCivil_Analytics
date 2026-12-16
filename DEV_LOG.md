# Registro de desarrollo V2

## Fase actual
Fase 2 - ETL Incremental y Motor de Clasificación (completada y validada)

## Rama activa
`v2`

## Estado
Cerrada; preparada para iniciar Fase 3

## Tareas completadas

### Fase 0 — Preparación (commit `933b1c9`)
- Análisis arquitectónico de la V1, creación de rama V2 (renombrada a `v2`), refuerzo de `.gitignore`, retirada de `output/*.csv` del índice Git, entorno `.venv` (`Python 3.11.9`), andamiaje modular, diseño V2 (`docs/v2/`) y 11 pruebas unitarias base.

### Fase 1 — Modelo ORM MySQL, Migraciones Alembic y Seed (commit `6b58d1b`)
- Enumeraciones de dominio y 15 modelos ORM SQLAlchemy 2.0 (`DECIMAL(14,2)`, `InnoDB`, `utf8mb4_unicode_ci`, `FK`, `UNIQUE`, `CHECK`).
- Migración inicial reversible `migrations/versions/0001_esquema_inicial_v2.py` y seed idempotente de 19 categorías (`src/obra_civil/db/seeds.py`).
- Verificación DDL MySQL 8.0 offline y pruebas de integridad en memoria.

### Fase 2 — ETL Incremental y Motor de Clasificación
- Núcleo ETL puro (`src/obra_civil/etl/`):
  - `normalization.py`: normalización textual NFD, parseo seguro de moneda española/internacional/numérica a `Decimal(14,2)` sin corrupción de decimales, parseo determinista de fechas y extracción configurable de contraparte.
  - `readers.py`: lectores CSV y Excel desde ruta o memoria (`BytesIO`) con autodetección de separador/codificación, validación de columnas obligatorias y reporte de errores por fila.
  - `deduplication.py`: huellas SHA-256 deterministas con índice de ocurrencia y diferenciación entre movimiento ya existente en BD y posible duplicado a revisar.
  - `discontinuities.py`: detección de saltos de saldo (internos e históricos) y huecos temporales soportando extractos ascendentes y descendentes.
  - `validation.py`: `MetricasLote` estructurado y comprobación de invariantes incluyendo movimientos `NEUTRO`.
- Motor de clasificación puro (`src/obra_civil/classification/engine.py`):
  - Evaluación priorizada por `prioridad`, `activa`, `direccion_movimiento` y `tipo_coincidencia` (`CONTIENE`, `EMPIEZA_POR`, `EXACTA`, `REGEX`).
  - Detección de ambigüedad (`AMBIGUO`) cuando empatan categorías distintas en la mejor prioridad; eliminación del fallback ciego de ingresos positivos (`SIN_CLASIFICAR`).
- Servicios transaccionales (`src/obra_civil/services/`):
  - `import_service.py`: `previsualizar_importacion` (solo lectura) y `confirmar_importacion` (transacción atómica con lote, movimientos y auditoría).
  - `classification_service.py`: `reclasificar_automaticos` (protegiendo siempre `revisado_manual = True`) y `aplicar_revision_manual` con auditoría de estado anterior/posterior.
- Pruebas unitarias e integrales con datos sintéticos (`tests/unit/test_etl_*.py`, `test_classification_engine.py`, `test_import_and_classification_services.py`).

## Tareas pendientes
- Validación y autorización del commit de Fase 2 en la rama `v2`.
- Cuando se arranque `MySQL80` y se configure `.env` sobre `obra_civil_dev` vacío, validar `alembic upgrade head` y la integración MySQL.
- Planificación y aprobación de la **Fase 3** (interfaz Streamlit multipágina: importación con vista previa/confirmación, cola de revisión manual y gestión de categorías/reglas).

## Decisiones técnicas
- Parseo monetario estricto a `Decimal(14,2)` respetando tipos numéricos nativos y formatos españoles/anglosajones.
- Deduplicación idempotente por `hash_deduplicacion` SHA-256 con contador de ocurrencia en el mismo lote para no perder operaciones idénticas legítimas y alertar como posible duplicado.
- Separación total entre vista previa sin escritura (`previsualizar_importacion`) y confirmación transaccional (`confirmar_importacion`).
- Protección estricta de `revisado_manual = True` en toda reclasificación automática.

## Pruebas realizadas
- `.venv\Scripts\python.exe -m pytest`: **61 passed, 1 skipped, 0 warnings** (`2.47s`).
  - `test_config.py`: 11 passed.
  - `test_models_schema.py`: 10 passed.
  - `test_etl_normalization.py`: 25 passed.
  - `test_etl_readers_and_dedup.py`: 6 passed.
  - `test_classification_engine.py`: 6 passed.
  - `test_import_and_classification_services.py`: 2 passed (flujo completo preview → confirm → reimportación idempotente → carga incremental con discontinuidad + protección de revisión manual frente a reclasificación).
  - `test_mysql_migrations.py`: 1 skipped (requiere `RUN_MYSQL_INTEGRATION_TESTS=1`).
- **No ejecutada todavía:** prueba en vivo contra `MySQL80` (servicio `Stopped` y sin `.env` local).

## Incidencias
- Ninguna en la Fase 2.

## Último commit
- `feat(v2): implementar ETL incremental con Decimal, deduplicacion y motor de clasificacion` (rama `v2`).
