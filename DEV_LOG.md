# Registro de desarrollo V2

## Fase actual
Fase 4 - Contrapartes/Clientes, Facturación Emitida y Conciliación Bancaria (completada y validada)

## Rama activa
`v2` (sin `git push` todavía; `main` intacta en V1)

## Estado
Cerrada; preparada para iniciar Fase 5

## Tareas completadas

### Fase 0 — Preparación (commit `933b1c9`)
- Análisis arquitectónico de la V1, rama única `v2`, refuerzo de `.gitignore`, retirada de `output/*.csv` del índice Git (conservados en disco), entorno `.venv` (`Python 3.11.9`), andamiaje modular, diseño V2 (`docs/v2/`), dataset sintético y 11 pruebas base.

### Fase 1 — Modelo ORM MySQL, Migraciones Alembic y Seed (commit `6b58d1b`)
- 15 modelos ORM SQLAlchemy 2.0 (`DECIMAL(14,2)`, `InnoDB`, `utf8mb4_unicode_ci`, `FK`, `UNIQUE`, `CHECK`), migración inicial reversible `0001_esquema_inicial_v2.py` y seed idempotente de 19 categorías.

### Fase 2 — ETL Incremental y Motor de Clasificación (commit `8aaff69`)
- Núcleo ETL puro (`normalization`, `readers`, `deduplication`, `discontinuities`, `validation`), motor de clasificación priorizado con ambigüedad y sin fallback ciego de ingresos, y servicios transaccionales `import_service` y `classification_service`.

### Fase 3 — Interfaz Streamlit Multipágina y Gestión de Catálogo (commit `d2f6f7e`)
- `catalog_service.py`, componentes UI (`db_context.py`, `ui_helpers.py`) y 4 vistas Streamlit desacopladas (`Home.py` y páginas 1–3).

### Fase 4 — Contrapartes/Clientes, Facturación Emitida y Conciliación Bancaria
- Dominio puro de facturación (`src/obra_civil/domain/facturacion.py`): cálculo exacto en `Decimal(14,2)` de base, IVA, retención y total sin asumir tipos impositivos fijos, y determinación de estado (`EMITIDA`, `PARCIALMENTE_COBRADA`, `COBRADA`, `ANULADA`).
- Servicio transaccional auditado (`src/obra_civil/services/billing_service.py`):
  - CRUD de `Contraparte` con normalización de NIF/CIF y unificación de siglas societarias (`S.L.`/`SL`, `S.A.`/`SA`, `S.L.U.`/`SLU`, `C.B.`/`CB`, `S.C.`/`SC`).
  - Alta y anulación controlada de `FacturaEmitida` (solo clientes/mixto; bloquea anulación si hay conciliaciones activas).
  - Conciliación bancaria N:M (`conciliar_factura_con_movimiento` y `eliminar_conciliacion`) con control de saldos disponibles, bloqueo de sobreconciliación y rechazo de movimientos de gasto.
  - Resumen global diferenciando explícitamente **Total facturado (devengo)** vs. **Cobrado conciliado (caja)** vs. **Pendiente de cobro**.
- Interfaz Streamlit (`app/pages/4_Clientes_y_Facturacion.py`) y actualización de `app/Home.py`, verificada sin SQL directo mediante prueba AST y `AppTest`.
- Pruebas unitarias en `tests/unit/test_billing_domain.py`, `tests/unit/test_billing_service.py` y ampliación de `tests/unit/test_streamlit_pages.py`.

## Tareas pendientes
- Validación y autorización del commit de Fase 4 en la rama `v2`.
- Planificación y aprobación de la **Fase 5** (control de préstamos separando capital e intereses, control de subvenciones concedidas vs. cobradas y estimaciones fiscales orientativas).
- Validación en vivo contra `MySQL80` (`alembic upgrade head` + `RUN_MYSQL_INTEGRATION_TESTS=1`) cuando el servicio esté iniciado y `.env` configurado.

## Decisiones técnicas
- Normalización de siglas societarias españolas (`S.L.` → `SL`) en contrapartes para evitar duplicados de la misma razón social por diferencias de puntuación.
- Nunca asumir tipos de IVA o retención por defecto: se solicitan explícitamente en cada factura (por defecto `0.00 %`).
- Al conciliar un cobro que carezca de `contraparte_id`, se vincula automáticamente la contraparte de la factura sin sobrescribir asignaciones previas.

## Pruebas realizadas
- `.venv\Scripts\python.exe -m pytest`: **78 passed, 1 skipped, 0 warnings** (`4.15s`):
  - `test_billing_domain.py`: 4 passed.
  - `test_billing_service.py`: 2 passed (CRUD contrapartes/duplicados, facturación, cobros parciales, cobro agrupado entre dos facturas, bloqueo de gastos/anulación y reversión).
  - `test_streamlit_pages.py`: 7 passed (verificación AST de 5 vistas UI + `AppTest` sobre `Home.py` y páginas 1–4).
  - Regresión completa Fases 0–3 en verde.
  - `test_mysql_migrations.py`: 1 skipped (requiere `RUN_MYSQL_INTEGRATION_TESTS=1`).
- **No ejecutadas todavía:** conexión y migración real contra `MySQL80` (servicio `Stopped` y sin `.env`).

## Incidencias
- Detectado y resuelto durante las pruebas: duplicados potenciales de contrapartes por puntuación en siglas societarias (`S.L.` vs `SL`).

## Último commit
- `feat(v2): implementar gestion de clientes, facturacion emitida y conciliacion bancaria` (rama `v2`).
