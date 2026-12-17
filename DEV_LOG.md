# Registro de desarrollo V2

## Fase actual
Fase 5 - Control de Préstamos, Subvenciones y Estimaciones Fiscales (completada y validada)

## Rama activa
`v2` (sin `git push` todavía; `main` intacta en V1)

## Estado
Cerrada; preparada para iniciar Fase 6 (última fase)

## Tareas completadas

### Fase 0 — Preparación (commit `933b1c9`)
- Análisis arquitectónico de la V1, rama única `v2`, refuerzo de `.gitignore`, retirada de `output/*.csv` del índice Git (conservados en disco), entorno `.venv` (`Python 3.11.9`), andamiaje modular, diseño V2 (`docs/v2/`), dataset sintético y 11 pruebas base.

### Fase 1 — Modelo ORM MySQL, Migraciones Alembic y Seed (commit `6b58d1b`)
- 15 modelos ORM SQLAlchemy 2.0 (`DECIMAL(14,2)`, `InnoDB`, `utf8mb4_unicode_ci`, `FK`, `UNIQUE`, `CHECK`), migración inicial reversible `0001_esquema_inicial_v2.py` y seed idempotente de 19 categorías.

### Fase 2 — ETL Incremental y Motor de Clasificación (commit `8aaff69`)
- Núcleo ETL puro (`normalization`, `readers`, `deduplication`, `discontinuities`, `validation`), motor de clasificación priorizado con ambigüedad y sin fallback ciego de ingresos, y servicios transaccionales `import_service` y `classification_service`.

### Fase 3 — Interfaz Streamlit Multipágina y Gestión de Catálogo (commit `d2f6f7e`)
- `catalog_service.py`, componentes UI (`db_context.py`, `ui_helpers.py`) y 4 vistas Streamlit desacopladas (`Home.py` y páginas 1–3).

### Fase 4 — Contrapartes/Clientes, Facturación Emitida y Conciliación Bancaria (commit `014e460`)
- Dominio puro `facturacion.py`, servicio transaccional `billing_service.py`, página `4_Clientes_y_Facturacion.py` y pruebas unitarias/`AppTest`.

### Fase 5 — Control de Préstamos, Subvenciones y Estimaciones Fiscales
- Dominio puro (`src/obra_civil/domain/financiacion.py`): validación de desglose de cuota (`cuota_total == capital_amortizado + intereses + comisiones`), generador de cuadro francés en `Decimal` con cuadre exacto a `0.00` en última cuota y cálculo de estado de subvenciones (concedida vs. cobrada).
- Servicio de préstamos y subvenciones (`src/obra_civil/services/financing_service.py`):
  - Alta de préstamos (con generación opcional de cuadro francés), registro manual de cuotas, conciliación exclusiva con movimientos de `GASTO`, desconciliación y transición automática a `AMORTIZADO`.
  - Alta de subvenciones, cobros efectivos exclusivos con movimientos de `INGRESO` (sin superar concedido ni movimiento), reversión y resumen concedido vs. cobrado.
- Servicio de estimaciones fiscales (`src/obra_civil/services/tax_service.py`):
  - Registro obligatorio con `es_estimacion = True` y `supuestos_calculo` documentados, vinculación de pagos/devoluciones bancarias por ejercicio/trimestre/modelo y cálculo de desviación estimado vs. caja.
- Interfaz Streamlit (`app/pages/5_Prestamos_y_Subvenciones.py` y `app/pages/6_Estimaciones_Fiscales.py` con banner permanente de carácter orientativo) y actualización de `app/Home.py`.
- Pruebas en `tests/unit/test_financing_domain.py`, `tests/unit/test_financing_and_tax_services.py` y ampliación de `tests/unit/test_streamlit_pages.py` a las 7 vistas UI.

## Tareas pendientes
- Validación y autorización del commit de Fase 5 en la rama `v2`.
- Planificación y aprobación de la **Fase 6** (vistas SQL estables `vw_bi_*` en MySQL mediante migración Alembic `0002`, exportador analítico controlado y contrato de integración Power BI V2).
- Validación en vivo contra `MySQL80` (`alembic upgrade head` + `RUN_MYSQL_INTEGRATION_TESTS=1`) cuando el servicio esté iniciado y `.env` configurado.

## Decisiones técnicas
- Ajuste de `CHECK` de `prestamo_cuotas` a `ROUND(cuota_total, 2) = ROUND(capital_amortizado + intereses + comisiones, 2)` en modelo y migración `0001` para evitar falsos negativos por aritmética float interna de SQLite en pruebas (manteniendo igualdad exacta en `Decimal` en Python y MySQL).
- En estimaciones fiscales se exige siempre documentación explícita de `supuestos_calculo` y se mantiene `es_estimacion = True` de forma inmutable.

## Pruebas realizadas
- `.venv\Scripts\python.exe -m pytest`: **89 passed, 1 skipped, 0 warnings** (`5.14s`):
  - `test_financing_domain.py`: 6 passed (desglose de cuota, `sumar_meses`, cuadro francés 0 % / 4,5 % / 6,25 % cuadrando exactamente a `0.00` y estados de subvención).
  - `test_financing_and_tax_services.py`: 3 passed (préstamos + conciliación con `GASTO` + rechazo con `INGRESO`, subvenciones concedidas vs. cobro parcial con `INGRESO` + rechazo con `GASTO`, estimaciones fiscales con supuestos obligatorios y enlace a pago `SIM-0007`).
  - `test_streamlit_pages.py`: 9 passed (verificación AST de cero SQL directo en las 7 vistas UI + `AppTest` sobre `Home.py` y páginas 1–6).
  - Regresión completa Fases 0–4 en verde.
  - `test_mysql_migrations.py`: 1 skipped (requiere `RUN_MYSQL_INTEGRATION_TESTS=1`).
- **No ejecutadas todavía:** conexión y migración real contra `MySQL80` (servicio `Stopped` y sin `.env`).

## Incidencias
- Resuelta incompatibilidad de coma flotante interna de SQLite (`985.07 + 36.73 = 1021.8000000000001`) en el `CHECK` de `prestamo_cuotas` usando `ROUND(..., 2)`.

## Último commit
- `feat(v2): implementar control de prestamos, subvenciones y estimaciones fiscales` (rama `v2`).
