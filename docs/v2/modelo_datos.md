# Modelo de Datos MySQL — V2

> **Estado:** Propuesta de diseño (Fase 0 — Preparación). Se implementará mediante modelos SQLAlchemy y migraciones Alembic en la Fase 1 una vez validado por el supervisor.

## 1. Principios de diseño

- **Motor y codificación:** MySQL 8.0, motor `InnoDB`, conjunto de caracteres `utf8mb4` (`utf8mb4_unicode_ci`).
- **Precisión monetaria:** Todos los importes monetarios utilizan `DECIMAL(14,2)`; tipos de interés `DECIMAL(6,4)`; tipos impositivos/porcentajes `DECIMAL(5,2)`. Nunca `FLOAT` ni `DOUBLE`.
- **Integridad referencial:** Claves primarias autoincrementales (`BIGINT UNSIGNED`), claves foráneas explícitas, restricciones `UNIQUE` y `CHECK`.
- **Separación financiera estricta (según `GEMINI.md` §12):**
  - **Tesorería vs. Facturación:** `movimientos_bancarios` refleja cobros y pagos en banco; `facturas_emitidas` refleja facturación devengada; `conciliaciones_facturas` enlaza ambos planos.
  - **Préstamos:** `prestamo_cuotas` desglosa obligatoriamente `capital_amortizado`, `intereses` y `comisiones`, diferenciando la cuota total de la amortización de capital.
  - **Subvenciones:** `subvenciones` registra el importe concedido y `subvencion_cobros` vincula los cobros efectivos recibidos en cuenta.
  - **Estimaciones fiscales:** `estimaciones_fiscales` se marca explícitamente como estimación (`es_estimacion = TRUE`) y documenta supuestos/notas sin sustituir declaraciones oficiales.

## 2. Diagrama Entidad-Relación (ERD)

```mermaid
erDiagram
    CUENTAS_BANCARIAS ||--o{ LOTES_IMPORTACION : recibe
    CUENTAS_BANCARIAS ||--o{ MOVIMIENTOS_BANCARIOS : contiene
    LOTES_IMPORTACION ||--o{ MOVIMIENTOS_BANCARIOS : origina

    CATEGORIAS ||--o{ REGLAS_CLASIFICACION : define
    CATEGORIAS ||--o{ MOVIMIENTOS_BANCARIOS : clasifica
    REGLAS_CLASIFICACION ||--o{ MOVIMIENTOS_BANCARIOS : aplica

    CONTRAPARTES ||--o{ MOVIMIENTOS_BANCARIOS : participa
    CONTRAPARTES ||--o{ FACTURAS_EMITIDAS : cliente
    CONTRAPARTES ||--o{ PRESTAMOS : entidad_financiera
    CONTRAPARTES ||--o{ SUBVENCIONES : organismo

    FACTURAS_EMITIDAS ||--o{ CONCILIACIONES_FACTURAS : concilia
    MOVIMIENTOS_BANCARIOS ||--o{ CONCILIACIONES_FACTURAS : aplica_a

    PRESTAMOS ||--o{ PRESTAMO_CUOTAS : calendario
    MOVIMIENTOS_BANCARIOS ||--o| PRESTAMO_CUOTAS : paga

    SUBVENCIONES ||--o{ SUBVENCION_COBROS : cobra
    MOVIMIENTOS_BANCARIOS ||--o{ SUBVENCION_COBROS : ingresa

    ESTIMACIONES_FISCALES ||--o{ ESTIMACION_FISCAL_MOVIMIENTOS : relaciona
    MOVIMIENTOS_BANCARIOS ||--o{ ESTIMACION_FISCAL_MOVIMIENTOS : paga_o_devuelve
```

## 3. Definición de tablas principales

### 3.1 `cuentas_bancarias`
Permite operar con una o varias cuentas bancarias sin mezclar saldos ni numeraciones de apunte.

| Columna | Tipo | Restricciones / Descripción |
| :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | PK, autoincremental |
| `codigo` | `VARCHAR(32)` | `UNIQUE NOT NULL` (ej. `CTA_PRINCIPAL`) |
| `nombre` | `VARCHAR(120)` | `NOT NULL` |
| `entidad` | `VARCHAR(120)` | `NOT NULL` |
| `iban_enmascarado` | `VARCHAR(34)` | Opcional, formato enmascarado si aplica |
| `moneda` | `CHAR(3)` | `NOT NULL DEFAULT 'EUR'` |
| `activa` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` |
| `created_at` / `updated_at` | `DATETIME` | Auditoría |

### 3.2 `lotes_importacion`
Registra cada carga incremental de archivo CSV/Excel y sus métricas de control de calidad.

| Columna | Tipo | Restricciones / Descripción |
| :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | PK |
| `cuenta_id` | `BIGINT UNSIGNED` | FK → `cuentas_bancarias.id` |
| `nombre_archivo` | `VARCHAR(255)` | `NOT NULL` |
| `hash_archivo` | `CHAR(64)` | SHA-256 del contenido importado |
| `formato` | `ENUM('CSV','XLSX')` | `NOT NULL` |
| `estado` | `ENUM('BORRADOR','CONFIRMADO','CANCELADO','ERROR')` | `NOT NULL` |
| `filas_totales` | `INT UNSIGNED` | `NOT NULL DEFAULT 0` |
| `filas_nuevas` | `INT UNSIGNED` | `NOT NULL DEFAULT 0` |
| `filas_duplicadas` | `INT UNSIGNED` | `NOT NULL DEFAULT 0` |
| `alertas_discontinuidad` | `INT UNSIGNED` | `NOT NULL DEFAULT 0` |
| `fecha_min_movimiento` | `DATE` | Rango temporal del lote |
| `fecha_max_movimiento` | `DATE` | Rango temporal del lote |
| `observaciones` | `TEXT` | Resumen de incidencias detectadas |
| `created_at` | `DATETIME` | `NOT NULL` |

### 3.3 `categorias`
Catálogo maestro de categorías analíticas (inicializable con la taxonomía de `docs/Category_Model.md` y ampliable en V2 para distinguir ingresos operativos de obra civil/agricultura, subvenciones y financiación).

| Columna | Tipo | Restricciones / Descripción |
| :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | PK |
| `codigo` | `VARCHAR(64)` | `UNIQUE NOT NULL` |
| `nombre` | `VARCHAR(120)` | `UNIQUE NOT NULL` |
| `naturaleza` | `ENUM('OPERATIVO','FISCAL','FINANCIERO','ADMINISTRATIVO','NO_OPERATIVO')` | `NOT NULL` |
| `direccion_esperada` | `ENUM('INGRESO','GASTO','AMBOS')` | `NOT NULL` |
| `es_ingreso_operativo` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` |
| `activa` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` |
| `descripcion` | `TEXT` | Opcional |
| `created_at` / `updated_at` | `DATETIME` | Auditoría |

### 3.4 `reglas_clasificacion`
Cumple todos los atributos obligatorios de `GEMINI.md` §11.

| Columna | Tipo | Restricciones / Descripción |
| :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | PK |
| `categoria_id` | `BIGINT UNSIGNED` | FK → `categorias.id`, `NOT NULL` |
| `patron` | `VARCHAR(255)` | `NOT NULL` (patrón o palabra clave original) |
| `patron_normalizado` | `VARCHAR(255)` | `NOT NULL` (versión normalizada para comparación) |
| `tipo_coincidencia` | `ENUM('CONTIENE','EMPIEZA_POR','EXACTA','REGEX')` | `NOT NULL DEFAULT 'CONTIENE'` |
| `direccion_movimiento` | `ENUM('INGRESO','GASTO','AMBOS')` | `NOT NULL DEFAULT 'AMBOS'` |
| `prioridad` | `INT` | `NOT NULL DEFAULT 100` (menor número = mayor prioridad) |
| `activa` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` |
| `created_at` | `DATETIME` | `NOT NULL` |
| `updated_at` | `DATETIME` | `NOT NULL` |

> **Regla de ambigüedad:** Si un movimiento coincide con dos o más reglas activas de distinta categoría dentro del mismo nivel de prioridad (o según política configurada), no se asigna automáticamente y pasa a `AMBIGUO` para revisión manual.

### 3.5 `contrapartes`
Unifica clientes, proveedores, organismos públicos y entidades financieras.

| Columna | Tipo | Restricciones / Descripción |
| :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | PK |
| `nombre` | `VARCHAR(180)` | `NOT NULL` |
| `nombre_normalizado` | `VARCHAR(180)` | `UNIQUE NOT NULL` |
| `tipo_contraparte` | `ENUM('CLIENTE','PROVEEDOR','MIXTO','ORGANISMO_PUBLICO','ENTIDAD_FINANCIERA','OTRO')` | `NOT NULL` |
| `nif_cif` | `VARCHAR(32)` | Opcional, `UNIQUE` si no es nulo |
| `alias_anonimo` | `VARCHAR(64)` | Opcional para exportación anonimizada |
| `activo` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` |
| `notas` | `TEXT` | Opcional |
| `created_at` / `updated_at` | `DATETIME` | Auditoría |

### 3.6 `movimientos_bancarios`
Tabla central de hechos de tesorería.

| Columna | Tipo | Restricciones / Descripción |
| :--- | :--- | :--- |
| `id` | `BIGINT UNSIGNED` | PK |
| `cuenta_id` | `BIGINT UNSIGNED` | FK → `cuentas_bancarias.id`, `NOT NULL` |
| `lote_id` | `BIGINT UNSIGNED` | FK → `lotes_importacion.id`, `NOT NULL` |
| `fecha_operacion` | `DATE` | `NOT NULL`, indexada |
| `fecha_valor` | `DATE` | `NOT NULL` |
| `nro_apunte` | `VARCHAR(64)` | Opcional (cuando el banco lo facilita) |
| `concepto_original` | `VARCHAR(500)` | `NOT NULL` |
| `concepto_normalizado` | `VARCHAR(500)` | `NOT NULL` |
| `contraparte_extraida` | `VARCHAR(255)` | Texto crudo tras limpiar prefijos bancarios |
| `importe` | `DECIMAL(14,2)` | `NOT NULL` (positivo = entrada, negativo = salida) |
| `saldo` | `DECIMAL(14,2)` | `NULL` permitido solo si el extracto no lo incluye |
| `tipo_flujo` | `ENUM('INGRESO','GASTO','NEUTRO')` | `NOT NULL` |
| `hash_deduplicacion` | `CHAR(64)` | `UNIQUE NOT NULL` (cuenta + fecha + importe + saldo + concepto normalizado + apunte/secuencia) |
| `categoria_id` | `BIGINT UNSIGNED` | FK → `categorias.id`, `NULL` si pendiente |
| `regla_aplicada_id` | `BIGINT UNSIGNED` | FK → `reglas_clasificacion.id`, `NULL` |
| `contraparte_id` | `BIGINT UNSIGNED` | FK → `contrapartes.id`, `NULL` |
| `estado_clasificacion` | `ENUM('AUTO','AMBIGUO','SIN_CLASIFICAR','REVISADO_MANUAL')` | `NOT NULL` |
| `revisado_manual` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` (bloquea sobrescritura automática) |
| `revisado_at` | `DATETIME` | `NULL` |
| `notas` | `TEXT` | Observaciones de revisión manual |
| `created_at` / `updated_at` | `DATETIME` | Auditoría |

### 3.7 Facturación emitida y conciliación (`facturas_emitidas`, `conciliaciones_facturas`)
- **`facturas_emitidas`:** `id`, `numero_factura` (`UNIQUE`), `contraparte_id` (FK cliente), `fecha_emision`, `fecha_vencimiento`, `linea_negocio` (`ENUM('OBRA_CIVIL','AGRICOLA','OTROS')`), `base_imponible DECIMAL(14,2)`, `iva_porcentaje DECIMAL(5,2)`, `iva_importe DECIMAL(14,2)`, `retencion_porcentaje DECIMAL(5,2)`, `retencion_importe DECIMAL(14,2)`, `total_factura DECIMAL(14,2)`, `estado` (`ENUM('EMITIDA','PARCIALMENTE_COBRADA','COBRADA','ANULADA')`), `notas`, auditoría.
- **`conciliaciones_facturas`:** `id`, `factura_id` (FK), `movimiento_id` (FK), `importe_aplicado DECIMAL(14,2)` (`CHECK > 0`), `fecha_conciliacion`, `notas`. Permite cobros parciales o un único cobro que liquida varias facturas.

### 3.8 Control de préstamos (`prestamos`, `prestamo_cuotas`)
- **`prestamos`:** `id`, `codigo` (`UNIQUE`), `nombre`, `contraparte_id` (FK entidad financiera), `activo_financiado` (p. ej. maquinaria), `fecha_inicio`, `fecha_fin`, `capital_inicial DECIMAL(14,2)`, `tipo_interes_anual DECIMAL(6,4)`, `num_cuotas`, `estado` (`ENUM('ACTIVO','AMORTIZADO','CANCELADO')`), `notas`, auditoría.
- **`prestamo_cuotas`:** `id`, `prestamo_id` (FK), `numero_cuota`, `fecha_vencimiento`, `cuota_total DECIMAL(14,2)`, `capital_amortizado DECIMAL(14,2)`, `intereses DECIMAL(14,2)`, `comisiones DECIMAL(14,2) DEFAULT 0.00`, `capital_pendiente_tras_cuota DECIMAL(14,2)`, `movimiento_id` (FK opcional `UNIQUE` hacia `movimientos_bancarios.id`), `estado` (`ENUM('PENDIENTE','PAGADA','CONCILIADA')`). Restricción lógica: `cuota_total = capital_amortizado + intereses + comisiones`.

### 3.9 Control de subvenciones (`subvenciones`, `subvencion_cobros`)
- **`subvenciones`:** `id`, `codigo` (`UNIQUE`), `nombre`, `contraparte_id` (FK organismo concedente), `fecha_solicitud`, `fecha_concesion`, `importe_solicitado DECIMAL(14,2)`, `importe_concedido DECIMAL(14,2)`, `estado` (`ENUM('SOLICITADA','CONCEDIDA','PARCIALMENTE_COBRADA','COBRADA','DENEGADA','RENUNCIADA')`), `condiciones`, auditoría.
- **`subvencion_cobros`:** `id`, `subvencion_id` (FK), `movimiento_id` (FK `UNIQUE`), `importe_cobrado DECIMAL(14,2)`, `fecha_cobro`, `notas`. Distingue en todo momento el importe concedido del cobrado en caja.

### 3.10 Estimaciones fiscales (`estimaciones_fiscales`, `estimacion_fiscal_movimientos`)
- **`estimaciones_fiscales`:** `id`, `ejercicio SMALLINT`, `periodo` (`ENUM('T1','T2','T3','T4','ANUAL')`), `modelo_fiscal` (`VARCHAR(32)`, ej. `303`, `111`, `200`), `es_estimacion BOOLEAN NOT NULL DEFAULT TRUE`, `base_calculo_estimada DECIMAL(14,2)`, `cuota_estimada DECIMAL(14,2)`, `supuestos_calculo TEXT NOT NULL`, `estado` (`ENUM('ESTIMACION_BORRADOR','ESTIMACION_VALIDADA','CONTRASTADA_ASESORIA')`), auditoría.
- **`estimacion_fiscal_movimientos`:** `id`, `estimacion_id` (FK), `movimiento_id` (FK), `importe_asignado DECIMAL(14,2)`, `notas`. Relaciona pagos o devoluciones bancarias reales con la estimación del periodo tributario correspondiente (resolviendo la limitación documentada en la V1 sobre fecha bancaria vs. periodo fiscal).

### 3.11 `auditoria_eventos`
Registro inmutable de operaciones relevantes (`entidad`, `entidad_id`, `accion`, `detalle_json`, `origen` (`STREAMLIT`/`ETL`/`CLI`), `created_at`).

## 4. Vistas analíticas previstas para Power BI

Para desacoplar los informes de cambios internos del esquema y preservar la compatibilidad conceptual con la V1, Power BI consumirá vistas SQL dedicadas:

- `vw_bi_movimientos`: proyección estable de movimientos con fecha, tipo de flujo, categoría, naturaleza, indicador `es_ingreso_operativo`, contraparte, importe, saldo y estado de clasificación.
- `vw_bi_dim_categoria`: dimensión de categorías con naturaleza y clasificación operativa.
- `vw_bi_dim_contraparte`: dimensión de contrapartes con tipo y alias anónimo opcional.
- `vw_bi_facturacion_vs_cobros`: comparativa explícita entre facturación emitida y cobros conciliados.
- `vw_bi_prestamos_resumen`: capital pendiente, capital amortizado acumulado e intereses pagados.
- `vw_bi_subvenciones_resumen`: importe concedido frente a importe cobrado y pendiente de cobro.
- `vw_bi_fiscalidad_estimada`: visión etiquetada explícitamente como estimación orientativa junto al flujo de caja fiscal.
