# Registro de desarrollo V2

## Fase actual
Fase 0 - Preparación (completada y validada)

## Rama activa
`v2/fase-0-preparacion`

## Estado
Cerrada; preparada para iniciar Fase 1

## Tareas completadas
- Análisis arquitectónico de la V1 y detección de componentes reutilizables, dependencias y riesgos.
- Creación de la rama de trabajo `v2/fase-0-preparacion` sin modificar `main` ni el código V1 (`scripts/`).
- Refuerzo de `.gitignore` para proteger salidas locales (`output/*.csv`), volcados SQL, secretos de Streamlit y cachés de pruebas, permitiendo `.env.example`.
- Retirada de `output/conceptos_pendientes.csv` y `output/conceptos_unicos.csv` del índice de Git (manteniendo los archivos en disco local).
- Verificación de entorno local (`Python 3.11.9` y `MySQL Server 8.0` instalado).
- Creación del entorno virtual `.venv` e instalación del stack aprobado (`pandas`, `openpyxl`, `SQLAlchemy`, `PyMySQL`, `cryptography`, `alembic`, `python-dotenv`, `streamlit`, `pytest`) más el paquete editable `obra-civil-analytics`.
- Creación del andamiaje modular V2 (`src/obra_civil/`, `app/`, `migrations/`, `tests/`, `.streamlit/`, `data/synthetic/`).
- Documentación técnica de diseño V2 validada por el supervisor en `docs/v2/arquitectura.md` y `docs/v2/modelo_datos.md`.
- Creación del dataset sintético ficticio `data/synthetic/movimientos_sinteticos_demo.csv` y suite base `tests/unit/test_config.py`.
- Ejecución de verificación base (`pytest`: 11/11 pruebas en verde; `alembic 1.20.1`; `py_compile` correcto en `app/Home.py` y `migrations/env.py`).

## Tareas pendientes
- Arranque del servicio `MySQL80`, creación de la base de datos de desarrollo vacía (`obra_civil_dev`) y configuración local de `.env` para validar conectividad antes de ejecutar migraciones.
- Inicio de la Fase 1 (modelos SQLAlchemy, migración inicial Alembic y pruebas de integridad) tras aprobación del plan.

## Decisiones técnicas
- Coexistencia limpia: `scripts/` (V1) congelado sin modificaciones; V2 en paquete `src/obra_civil/` y capa de presentación `app/`.
- MySQL 8.0 (`InnoDB`, `utf8mb4`, `DECIMAL(14,2)`) como persistencia principal con SQLAlchemy 2.0, PyMySQL (+ `cryptography`) y migraciones Alembic.
- Streamlit desacoplado de lógica de negocio y SQL; credenciales exclusivamente vía variables de entorno/`.env`.
- Datos sintéticos claramente identificados (`SIM-*`, `*_FICTICIO_*`, `*_DEMO_*`) para desarrollo y pruebas.

## Pruebas realizadas
- `pytest` (`tests/unit/test_config.py`): **11 passed** (configuración por entorno, validación de errores, enmascaramiento de contraseñas en `repr`, convenciones ORM y validación del CSV sintético).
- `alembic --version`: verificado (`1.20.1`).
- `py_compile`: verificado en `app/Home.py` y `migrations/env.py`.
- **No ejecutadas todavía:** prueba de conexión real a MySQL (`SELECT 1`), ya que el servicio `MySQL80` está detenido y aún no se ha creado la BD de desarrollo ni el archivo `.env` local; arranque interactivo del servidor Streamlit.

## Incidencias
- El servicio local `MySQL80` se encuentra detenido; no se ha iniciado ni consultado ninguna instancia existente para preservar la seguridad de posibles bases de datos previas.
- Se mantiene intacta la modificación local preexistente en `powerbi/Financial_Analytics_PUBLIC.pbix`.

## Último commit
- `chore(v2): completar fase 0 de preparación, entorno y diseño de arquitectura/BD` (rama `v2/fase-0-preparacion`).
