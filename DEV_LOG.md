# Registro de desarrollo V2

## Fase actual
Fase 3 - Interfaz Streamlit Multipágina y Servicios de Catálogo (completada y guardada en commit)

## Rama activa
`v2` (sin `git push` todavía; `main` intacta en V1)

## Estado
Pausado al cierre de la Fase 3 — listo para continuar mañana

## Punto exacto de reanudación (próxima sesión)
1. **Prueba de la app Streamlit** (pendiente de prueba visual por el supervisor):
   - Modo demo rápido (SQLite temporal `dev_demo.sqlite`, ignorado por Git):
     `$env:APP_ENV="test"; $env:OBRA_CIVIL_TEST_DB_URL="sqlite:///dev_demo.sqlite"; .venv\Scripts\streamlit.exe run app/Home.py`
   - O contra MySQL 8.0 real (`Start-Service MySQL80` → crear BD vacía `obra_civil_dev` → copiar `.env.example` a `.env` → `.venv\Scripts\python.exe -m alembic upgrade head` → `.venv\Scripts\streamlit.exe run app/Home.py`).
2. **Siguiente fase pendiente de planificar y aprobar:** **Fase 4** — Gestión de contrapartes/clientes, facturación emitida y conciliación bancaria (servicios, interfaz Streamlit y pruebas).
3. **Pendientes administrativos Git:**
   - Decidir cuándo hacer `git push -u origin v2`.
   - Decidir qué hacer con la modificación local preexistente en `powerbi/Financial_Analytics_PUBLIC.pbix`.

## Tareas completadas

### Fase 0 — Preparación (commit `933b1c9`)
- Análisis arquitectónico de la V1, rama única `v2`, refuerzo de `.gitignore`, retirada de `output/*.csv` del índice Git (conservados en disco), entorno `.venv` (`Python 3.11.9`), andamiaje modular, diseño V2 (`docs/v2/arquitectura.md` y `docs/v2/modelo_datos.md`), dataset sintético y 11 pruebas base.

### Fase 1 — Modelo ORM MySQL, Migraciones Alembic y Seed (commit `6b58d1b`)
- Enumeraciones de dominio y 15 modelos ORM SQLAlchemy 2.0 (`DECIMAL(14,2)`, `InnoDB`, `utf8mb4_unicode_ci`, `FK`, `UNIQUE`, `CHECK`), migración inicial reversible `0001_esquema_inicial_v2.py` y seed idempotente de 19 categorías.

### Fase 2 — ETL Incremental y Motor de Clasificación (commit `8aaff69`)
- Núcleo ETL puro (`normalization`, `readers`, `deduplication`, `discontinuities`, `validation`), motor de clasificación priorizado con control de ambigüedad y sin fallback ciego de ingresos, y servicios transaccionales `import_service` y `classification_service`.

### Fase 3 — Interfaz Streamlit Multipágina y Gestión de Catálogo
- Servicio de catálogo y consultas (`src/obra_civil/services/catalog_service.py`).
- Componentes UI (`app/components/db_context.py`, `app/components/ui_helpers.py`) y 4 vistas desacopladas de SQL directo (`app/Home.py`, `app/pages/1_Importacion_Bancaria.py`, `app/pages/2_Revision_Clasificacion.py`, `app/pages/3_Categorias_y_Reglas.py`).
- Pruebas CRUD (`tests/unit/test_catalog_service.py`) y pruebas `AppTest` + verificación AST (`tests/unit/test_streamlit_pages.py`).

## Pruebas realizadas
- `.venv\Scripts\python.exe -m pytest`: **71 passed, 1 skipped, 0 warnings** (`6.04s`).
- **Pendiente de ejecutar:** prueba de integración contra el servidor real `MySQL80` (`RUN_MYSQL_INTEGRATION_TESTS=1`) cuando el servicio esté iniciado y `.env` configurado.

## Incidencias
- Ninguna activa.

## Último commit
- `feat(v2): implementar interfaz Streamlit multipagina y servicios de catalogo` (rama `v2`).
