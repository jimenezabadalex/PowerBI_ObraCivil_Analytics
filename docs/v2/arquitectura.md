# Arquitectura V2 — Gestión y Analítica Financiera

> **Estado:** Diseño inicial (Fase 0 — Preparación). Pendiente de validación por el supervisor antes de implementar migraciones y lógica de negocio en Fase 1.

## 1. Objetivos arquitectónicos

La V2 evoluciona el proyecto desde un pipeline batch basado en ficheros locales (`Excel → CSV → Power BI`) hacia una plataforma modular de gestión y analítica financiera con:

- **Persistencia relacional en MySQL 8.0** como fuente única de verdad.
- **Aplicación operativa en Streamlit** desacoplada de la lógica de negocio.
- **ETL incremental, idempotente y auditable** con control de duplicados y discontinuidades.
- **Motor de clasificación por reglas versionables** con prioridad, detección de ambigüedades y cola de revisión manual protegida.
- **Separación estricta de conceptos financieros** (tesorería vs. facturación, capital vs. intereses de préstamos, subvenciones concedidas vs. cobradas y estimaciones fiscales vs. declaraciones oficiales).
- **Integración estable con Power BI** mediante vistas SQL dedicadas.

## 2. Coexistencia con la V1

La V1 permanece **congelada y operativa** en `scripts/` para preservar estabilidad y compatibilidad:

- No se modifican `scripts/enrich_transactions.py`, `scripts/modules/*` ni `powerbi/Financial_Analytics_PUBLIC.pbix`.
- Todo el desarrollo V2 reside en `src/obra_civil/`, `app/`, `migrations/`, `tests/`, `data/synthetic/` y `docs/v2/`.
- Las utilidades validadas de la V1 (como normalización textual y extracción base de contrapartes) se adaptan en `src/obra_civil/` incorporando `Decimal`, pruebas unitarias y reglas de negocio V2.

## 3. Arquitectura en capas

```mermaid
flowchart TB
    subgraph UI["Capa de Presentación (app/)"]
        ST["Streamlit Multipágina"]
    end

    subgraph SVC["Capa de Servicios (src/obra_civil/services/)"]
        S_IMP["Servicio de Importación Incremental"]
        S_CLS["Servicio de Clasificación y Revisión"]
        S_FIN["Servicios de Facturación, Préstamos, Subvenciones y Fiscalidad"]
    end

    subgraph CORE["Núcleo Puro / Dominio (src/obra_civil/)"]
        ETL["etl/: Lectores CSV/Excel, Decimal, Deduplicación, Discontinuidades"]
        CLS["classification/: Motor de Reglas y Ambigüedades"]
        DOM["domain/: Reglas Financieras y Cálculos"]
    end

    subgraph DATA["Persistencia y Migraciones"]
        ORM["db/: SQLAlchemy 2.0 + Repositorios"]
        ALB["migrations/: Alembic"]
        MYSQL[("MySQL 8.0 (InnoDB, DECIMAL)")]
    end

    subgraph BI["Capa Analítica (src/obra_civil/bi/)"]
        VIEWS["Vistas SQL (vw_bi_*)"]
        PBI["Power BI Desktop / Service"]
    end

    ST --> S_IMP
    ST --> S_CLS
    ST --> S_FIN
    S_IMP --> ETL
    S_IMP --> CLS
    S_CLS --> CLS
    S_FIN --> DOM
    S_IMP --> ORM
    S_CLS --> ORM
    S_FIN --> ORM
    ORM --> MYSQL
    ALB --> MYSQL
    MYSQL --> VIEWS
    VIEWS --> PBI
```

### Reglas de separación de responsabilidades

1. **`app/` (Streamlit):** Solo renderiza formularios, vistas previas, tablas y filtros. Prohibido escribir SQL directo o lógica ETL en la interfaz.
2. **`src/obra_civil/services/`:** Orquesta casos de uso, límites transaccionales (`commit`/`rollback`) y auditoría.
3. **`src/obra_civil/etl/`, `classification/` y `domain/`:** Código puro, determinista y completamente verificable con `pytest` sin necesidad de base de datos ni interfaz.
4. **`src/obra_civil/db/`:** Única capa que interactúa con SQLAlchemy y MySQL, siempre con consultas parametrizadas.
5. **`src/obra_civil/config/`:** Centraliza configuración a partir de variables de entorno y archivo `.env` local (nunca versionado).

## 4. Flujo del ETL incremental

Cada importación desde archivo bancario (CSV como fuente principal; Excel opcional) seguirá estrictamente este ciclo:

```mermaid
flowchart LR
    A["1. Validar formato y columnas"] --> B["2. Normalizar fechas, Decimal y texto"]
    B --> C["3. Calcular huella de deduplicación"]
    C --> D["4. Cruzar contra MySQL (existentes vs. nuevos)"]
    D --> E["5. Detectar posibles duplicados y discontinuidades"]
    E --> F["6. Vista previa y alertas en Streamlit"]
    F --> G{"7. Confirmación del usuario"}
    G -- Sí --> H["8. Transacción: insertar lote + movimientos + auditoría"]
    G -- No --> I["Cancelar sin escribir en BD"]
```

### Garantías del proceso

- **Idempotencia:** Reimportar el mismo archivo no genera duplicados gracias a la huella única (`hash_deduplicacion`) y a la comprobación previa.
- **Detección de discontinuidades:** Se valida la continuidad de saldo (`saldo_anterior + importe == saldo_actual`) y posibles huecos temporales respecto al último movimiento registrado en la cuenta.
- **Protección de revisiones manuales:** Ninguna reejecución de reglas automáticas modifica registros marcados con `revisado_manual = TRUE`.
- **Gestión de ambigüedades:** Si un movimiento coincide con más de una regla activa con igual prioridad efectiva o conflicto de categoría, pasa al estado `AMBIGUO` para resolución manual.

## 5. Seguridad y privacidad

- **Credenciales fuera del código:** `.env` ignorado por Git; solo se versiona `.env.example` con valores ficticios.
- **Aislamiento de datos reales:** Desarrollo y pruebas se ejecutan exclusivamente contra bases de datos de desarrollo vacías y archivos en `data/synthetic/`.
- **Salidas locales protegidas:** `data/raw/*`, `data/processed/*`, `config/categorias.json`, `scripts/private/`, `output/*.csv` y `*.sql` quedan excluidos de publicaciones.

## 6. Hoja de ruta incremental

| Fase | Alcance principal |
| :--- | :--- |
| **Fase 0** | Análisis V1, rama dedicada, entorno `.venv`, andamiaje modular, diseño BD y pruebas base. |
| **Fase 1** | Modelos SQLAlchemy, migración inicial Alembic en MySQL de desarrollo y pruebas de integridad. |
| **Fase 2** | Motor ETL incremental (CSV/Excel, `Decimal`, deduplicación, discontinuidades) y motor de reglas con ambigüedad. |
| **Fase 3** | Interfaz Streamlit de importación con vista previa, revisión manual y CRUD de categorías/reglas. |
| **Fase 4** | Gestión de contrapartes/clientes, facturación emitida y conciliación bancaria. |
| **Fase 5** | Control de préstamos (capital/intereses), subvenciones (concedidas/cobradas) y estimaciones fiscales. |
| **Fase 6** | Vistas SQL estables e integración con Power BI V2 + pruebas de regresión completas. |
