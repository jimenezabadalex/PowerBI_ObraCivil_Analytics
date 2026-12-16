# Registro de desarrollo V2

## Fase actual
Fase 1 - Modelo ORM MySQL, Migraciones Alembic y Pruebas de Integridad (completada y validada)

## Rama activa
`v2` (renombrada desde `v2/fase-0-preparacion`)

## Estado
Cerrada; preparada para iniciar Fase 2 (pendiente de prueba real contra MySQL80 cuando el servicio y `.env` estén activos)

## Tareas completadas

### Fase 0 — Preparación (commit `933b1c9`)
- Análisis arquitectónico de la V1 y detección de componentes reutilizables, dependencias y riesgos.
- Creación de la rama V2 (posteriormente renombrada a `v2`) sin modificar `main` ni el código V1 (`scripts/`).
- Refuerzo de `.gitignore` y retirada de `output/conceptos_pendientes.csv` y `output/conceptos_unicos.csv` del índice de Git (conservados en disco).
- Entorno virtual `.venv` (`Python 3.11.9`) e instalación del stack aprobado y paquete editable `obra-civil-analytics`.
- Andamiaje modular V2, diseño documentado en `docs/v2/arquitectura.md` y `docs/v2/modelo_datos.md`, dataset sintético y 11 pruebas unitarias base.

### Fase 1 — Modelo de datos ORM, migraciones y seed
- Implementación de las enumeraciones de dominio (`src/obra_civil/db/models/enums.py`) y tipos portables con `DECIMAL(14,2)` / `DECIMAL(6,4)` / `DECIMAL(5,2)` y `BIGINT UNSIGNED` (`src/obra_civil/db/models/common.py`).
- Implementación de las 15 tablas ORM SQLAlchemy 2.0 en `src/obra_civil/db/models/`:
  - Tesorería: `cuentas_bancarias`, `lotes_importacion`, `categorias`, `reglas_clasificacion`, `contrapartes`, `movimientos_bancarios`.
  - Facturación y conciliación: `facturas_emitidas`, `conciliaciones_facturas`.
  - Financiación y subvenciones: `prestamos`, `prestamo_cuotas`, `subvenciones`, `subvencion_cobros`.
  - Estimaciones fiscales y auditoría: `estimaciones_fiscales`, `estimacion_fiscal_movimientos`, `auditoria_eventos`.
- Registro de modelos en `migrations/env.py` y creación de la migración inicial reversible `migrations/versions/0001_esquema_inicial_v2.py` (`upgrade` y `downgrade`).
- Implementación del seed idempotente de 19 categorías base (`src/obra_civil/db/seeds.py`) diferenciando ingresos operativos de subvenciones y financiación recibida.
- Creación de `tests/unit/test_models_schema.py` y `tests/integration/test_mysql_migrations.py`.

## Tareas pendientes
- Revisión y autorización del commit de Fase 1 en la rama `v2`.
- Cuando se arranque `MySQL80`, se cree la BD vacía `obra_civil_dev` y se configure `.env`, ejecutar `alembic upgrade head` y la prueba de integración `RUN_MYSQL_INTEGRATION_TESTS=1`.
- Presentación y aprobación del plan de **Fase 2** (ETL incremental CSV/Excel con `Decimal`, huella de deduplicación, detección de discontinuidades y motor de clasificación con prioridad/ambigüedad).

## Decisiones técnicas
- Rama única `v2` para todo el desarrollo V2, manteniendo `main` congelada en V1.
- Uso explícito de `DECIMAL(14,2)`, `InnoDB` y `utf8mb4_unicode_ci` en las 15 tablas, con restricciones `CHECK` a nivel de BD (desglose de cuota de préstamo, importes positivos en conciliación/cobros y `es_estimacion = 1` en estimaciones fiscales).
- Variantes SQLAlchemy para claves autoincrementales (`BIGINT UNSIGNED` en MySQL 8.0, `INTEGER` en SQLite en memoria) para permitir pruebas unitarias rápidas sin perder fidelidad DDL en MySQL.

## Pruebas realizadas
- `.venv\Scripts\python.exe -m pytest`: **21 passed, 1 skipped, 0 warnings** (`1.20s`):
  - `tests/unit/test_config.py`: 11 pruebas en verde.
  - `tests/unit/test_models_schema.py`: 10 pruebas en verde (15 tablas registradas, cero `Float` y todas las columnas monetarias en `DECIMAL(14,2)`, `InnoDB`/`utf8mb4`, `UNIQUE` de `hash_deduplicacion`, `CHECK` de desglose de cuota de préstamo, conciliaciones/subvenciones, `CHECK` de `es_estimacion = 1`, idempotencia del seed de 19 categorías, generación DDL MySQL offline `upgrade`/`downgrade` sin doble prefijo `ck_` y ejecución real `upgrade`/`downgrade` en SQLite temporal).
  - `tests/integration/test_mysql_migrations.py`: 1 prueba omitida por defecto (`SKIPPED`, requiere `RUN_MYSQL_INTEGRATION_TESTS=1`).
- **No ejecutada todavía:** `alembic upgrade head` y `SELECT 1` contra el servidor real `MySQL80` (servicio actualmente `Stopped` y sin `.env` local).

## Incidencias
- Corregidos en el ciclo de pruebas: uso explícito de `DECIMAL` frente al alias `NUMERIC` en DDL MySQL, eliminación de doble prefijo `ck_` en `CheckConstraint` de la migración y `path_separator = os` en `alembic.ini` para eliminar advertencias de deprecación.

## Último commit
- `feat(v2): implementar modelos ORM MySQL, migracion inicial Alembic y seed de categorias` (rama `v2`).
