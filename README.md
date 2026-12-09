# Financial Analytics | Power BI + Python

> Proyecto personal de portfolio orientado a **Data Analytics y Business Intelligence**, desarrollado a partir de un caso de uso financiero en una pequeña empresa del sector de obra civil, excavaciones y movimiento de tierras.

El objetivo del proyecto es transformar movimientos bancarios sin una estructura analítica suficiente en información financiera comprensible, trazable y útil para el seguimiento de la tesorería.

La solución combina un proceso **ETL desarrollado en Python/pandas**, técnicas de anonimización y un modelo analítico en **Power BI** con medidas DAX, análisis de costes, contrapartes, fiscalidad y navegación hasta el detalle de las operaciones.

---

## 📊 Vista general


`*Se ha eliminado un vínculo potencialmente inseguro*`

La primera página proporciona una visión ejecutiva de la tesorería mediante indicadores de ingresos, gastos, resultado de caja, saldo, ratios financieros y evolución temporal.

---

# 🎯 Problema de negocio

El punto de partida es un conjunto de movimientos bancarios de una pequeña empresa cuya actividad incluye trabajos vinculados a obra civil, excavaciones y movimiento de tierras.

La información bancaria permite conocer las operaciones realizadas, pero por sí sola dificulta responder rápidamente preguntas como:

- ¿Cuánto dinero está entrando y saliendo?
- ¿Cuál es el resultado de caja?
- ¿Cómo evoluciona la tesorería?
- ¿Qué categorías concentran el gasto?
- ¿Qué contrapartes concentran mayor volumen económico?
- ¿Con qué contrapartes se realizan más operaciones?
- ¿Qué peso tienen los movimientos fiscales?
- ¿Cuándo se concentran los principales pagos fiscales?
- ¿Qué operaciones concretas explican un determinado coste?

El proyecto aborda este problema mediante un flujo de transformación, clasificación y análisis que convierte los movimientos bancarios en un modelo preparado para exploración financiera.

> **Alcance:** esta solución analiza tesorería y movimientos bancarios. No pretende sustituir un sistema contable, un ERP ni determinar por sí misma la situación contable o fiscal oficial de una empresa.

---

# 💡 Solución propuesta

La solución se divide en dos grandes bloques.

## 1. Preparación y transformación de datos

Un pipeline ETL desarrollado con **Python y pandas** se encarga de preparar los datos antes de que lleguen a Power BI.

El proceso incluye:

1. Lectura del fichero bancario.
2. Conversión y validación de fechas, importes y saldos.
3. Normalización de conceptos.
4. Aplicación de reglas de categorización.
5. Separación lógica entre entradas y salidas.
6. Controles de calidad.
7. Preparación de un dataset analítico.
8. Anonimización para su utilización en un portfolio público.

## 2. Análisis en Power BI

El dataset transformado alimenta un modelo de Power BI basado en una tabla principal de movimientos y diferentes dimensiones analíticas.

Sobre este modelo se han desarrollado:

- relaciones entre tablas;
- medidas DAX;
- KPIs financieros;
- filtros temporales;
- análisis de costes;
- análisis de contrapartes;
- análisis fiscal desde la perspectiva de tesorería;
- interacciones entre visualizaciones;
- drillthrough hasta el nivel transaccional.

---

# 🏗️ Arquitectura

> **ELEMENTO RECOMENDADO:** añadir aquí un diagrama sencillo de arquitectura.

Puede crearse posteriormente como imagen:

```text
docs/images/architecture.png
```

El diagrama debería representar:

```text
CSV bancario original
        ↓
Python + pandas
        ↓
Limpieza y normalización
        ↓
Reglas de categorización
        ↓
Control de calidad
        ↓
Anonimización
        ↓
Dataset público
        ↓
Power BI
        ↓
Modelo + DAX + Dashboard
```

No es imprescindible para la primera publicación. Si el tiempo es limitado, puede mantenerse esta representación textual y añadir el diagrama posteriormente.

---

# ⚙️ Pipeline ETL

El proyecto utiliza Python para separar la preparación de datos de la capa de visualización.

Entre las principales responsabilidades del proceso ETL se encuentran:

### Extracción

- Lectura del fichero de movimientos.
- Validación inicial de las columnas necesarias.

### Transformación

- Conversión de fechas.
- Conversión de importes y saldos.
- Normalización de texto.
- Tratamiento de espacios, puntuación y variaciones textuales.
- Preparación de conceptos para su clasificación.

### Categorización

Las reglas permiten asignar los movimientos a categorías de análisis que posteriormente se utilizan en Power BI.

Algunas de las categorías empleadas en la versión actual son:

- Financiación de maquinaria.
- Alquiler de vehículos.
- Suministros y materiales.
- Personal y administración.
- Combustible.
- Fiscalidad.
- Mantenimiento y reparaciones.
- Seguros.
- Servicios profesionales.
- PRL y coordinación empresarial.
- Logística y transporte.
- Gastos bancarios.

Las reglas privadas que podrían revelar información real no forman parte del repositorio público.

### Control de calidad

El pipeline incluye comprobaciones destinadas a detectar problemas durante la transformación y clasificación de los movimientos antes de utilizar los datos en Power BI.

---

# 🔐 Privacidad y anonimización

La privacidad de los datos financieros es una parte central del diseño del proyecto.

El repositorio público **no contiene el CSV bancario original**.

Para construir una versión adecuada para portfolio se aplica una estrategia de anonimización que incluye:

- seudonimización estable de contrapartes;
- sustitución de conceptos sensibles;
- utilización de importes preparados para la versión pública;
- recalculo de saldos de la versión pública;
- eliminación de identificadores bancarios innecesarios;
- exclusión de reglas privadas;
- separación entre archivos públicos y configuración privada.

Ejemplos de identificadores utilizados en el dataset público:

```text
CLIENTE_003
PROVEEDOR_018
COBRO_CLIENTE_003
PAGO_PROVEEDOR_018
```

El objetivo es conservar las relaciones analíticas necesarias para demostrar el proyecto sin publicar información financiera identificable del caso original.

Para más información:

**`docs/Data_Privacy_and_Anonymization.md`**

---

# 🧩 Modelo de datos

La solución utiliza una estructura dimensional sencilla alrededor de la tabla principal de movimientos.

Principales tablas:

```text
Movimientos
DimFecha
DimCategoria
DimContraparte
```

### Movimientos

Contiene las operaciones utilizadas como hechos del modelo.

Entre los campos utilizados para el análisis se encuentran:

- fecha de operación;
- tipo;
- categoría;
- contraparte;
- concepto anonimizado;
- importe;
- saldo.

### DimFecha

Permite analizar los movimientos mediante:

- año;
- trimestre;
- mes;
- fecha.

### DimCategoria

Permite analizar y filtrar los movimientos según su categoría financiera.

### DimContraparte

Permite agrupar y analizar las operaciones según la contraparte anonimizada.

> **CAPTURA OPCIONAL:** añadir aquí una captura limpia de la vista Modelo de Power BI.

Ruta recomendada:

```text
docs/images/data_model.png
```

---

# 📐 Principales métricas DAX

El modelo incluye medidas destinadas a responder preguntas financieras y operativas.

Entre otras:

- Ingresos.
- Gastos.
- Resultado de caja.
- Saldo actual.
- Nº de movimientos.
- Volumen de movimientos.
- Ratio gastos / ingresos.
- Pagos fiscales.
- Devoluciones fiscales.
- Impacto fiscal neto.
- Peso fiscal sobre gastos.
- Contraparte destacada.
- Ingreso medio no fiscal.
- Gasto medio no fiscal.
- Medidas acumuladas y comparativas temporales.

Las métricas se evalúan dentro del contexto definido por los filtros y las selecciones realizadas en el informe.

---

# 📊 Páginas del dashboard

## 01 · Resumen financiero

> **CAPTURA:** `docs/images/01_resumen.png`

Ofrece una visión ejecutiva de la tesorería.

Incluye:

- ingresos;
- gastos;
- resultado de caja;
- saldo actual;
- ratio gastos/ingresos;
- peso fiscal;
- evolución mensual de ingresos y gastos;
- distribución del gasto por categoría.

Su objetivo es responder rápidamente:

**¿Cuál es la situación general de la tesorería?**

---

## 02 · Análisis financiero

> **CAPTURA:** `docs/images/02_financiero.png`

Profundiza en la evolución financiera por periodo.

Incluye:

- ingresos del periodo;
- gastos del periodo;
- resultado de caja;
- evolución mensual de ingresos;
- evolución mensual de gastos;
- resultado mensual;
- filtros por año y trimestre.

Su objetivo es responder:

**¿Cómo están evolucionando las entradas, salidas y el resultado de caja?**

---

## 03 · Análisis de costes

> **CAPTURA:** `docs/images/03_costes.png`

Analiza la composición y evolución del gasto.

Incluye:

- composición del gasto;
- categoría principal;
- gasto del periodo;
- nº de movimientos de gasto;
- evolución mensual de las principales categorías.

Esta página permite además navegar mediante **drillthrough** hasta las operaciones que explican una categoría concreta.

Pregunta principal:

**¿En qué se está gastando el dinero?**

---

## 04 · Análisis de contrapartes

> **CAPTURA:** `docs/images/04_contrapartes.png`

Analiza con quién se producen las principales entradas y salidas.

Incluye:

- contraparte destacada;
- volumen de movimientos;
- nº de movimientos;
- ingreso medio no fiscal;
- gasto medio no fiscal;
- ranking por volumen;
- ranking por frecuencia;
- evolución mensual del volumen.

El informe utiliza un lenguaje visual consistente:

- **Turquesa:** entradas.
- **Granate:** salidas.

Esta página permite distinguir, por ejemplo, entre contrapartes con pocas operaciones de importe elevado y contrapartes con muchas operaciones de menor cuantía.

Pregunta principal:

**¿Con quién se mueve el dinero y dónde existe mayor concentración?**

---

## 05 · Análisis fiscal

> **CAPTURA:** `docs/images/05_fiscalidad.png`

Analiza los movimientos fiscales desde una perspectiva de tesorería.

Incluye:

- pagos fiscales;
- devoluciones fiscales;
- impacto fiscal neto;
- peso fiscal sobre gastos;
- pagos y devoluciones por periodo;
- impacto fiscal neto mensual;
- peso de los pagos fiscales sobre los gastos del mes;
- referencia promedio.

Pregunta principal:

**¿Qué impacto tienen los movimientos fiscales sobre la tesorería?**

### Consideración importante

La fecha de la operación bancaria indica cuándo se produjo la entrada o salida de caja, pero no necesariamente identifica el periodo fiscal al que corresponde una liquidación.

Por este motivo, la primera versión del informe analiza **impacto fiscal sobre tesorería**, mientras que la asociación entre fecha bancaria, modelo tributario y periodo fiscal queda prevista para una versión posterior.

---

## Detalle de movimientos

> **CAPTURA OPCIONAL:** `docs/images/06_detalle_movimientos.png`

Página transaccional utilizada para aportar trazabilidad.

Actualmente permite navegar desde el análisis de costes hasta el detalle de los movimientos de una categoría seleccionada.

Incluye:

- importe neto;
- nº de movimientos;
- importe medio por movimiento;
- tabla transaccional.

La tabla presenta:

- fecha;
- tipo;
- categoría;
- contraparte;
- concepto anonimizado;
- importe;
- saldo.

Los importes positivos y negativos mantienen el mismo código visual utilizado en el resto del informe.

El flujo permite pasar de:

```text
Categoría de gasto
        ↓
Drillthrough
        ↓
Operaciones que explican ese gasto
```

---

# 🔎 Principales conclusiones que permite obtener el informe

La versión actual permite analizar, entre otras cuestiones:

- relación entre ingresos y gastos;
- resultado de caja;
- evolución mensual;
- categorías que concentran mayor gasto;
- concentración económica por contraparte;
- frecuencia de operaciones por contraparte;
- tamaño medio de determinadas entradas y salidas;
- peso de la fiscalidad sobre el gasto;
- impacto neto de pagos y devoluciones fiscales;
- operaciones individuales que explican una categoría agregada.

El proyecto prioriza la trazabilidad y la interpretación de los movimientos antes que la generación de conclusiones que no estén suficientemente respaldadas por la clasificación disponible.

---

# ⚠️ Alcance y limitaciones de la versión 1

La primera versión se ha cerrado deliberadamente con un alcance controlado.

Durante el desarrollo se identificaron áreas cuya implementación requiere mejorar previamente la semántica del ETL.

### Clasificación avanzada de ingresos

La versión actual no distingue todavía de forma definitiva entre:

- servicios agrícolas;
- servicios de obra civil;
- subvenciones;
- préstamos y financiación recibida;
- otras entradas no operativas.

Por ese motivo, algunas métricas utilizan actualmente el concepto de **ingreso no fiscal** en lugar de afirmar que representan exclusivamente ingreso operativo.

### Periodificación fiscal

Los movimientos fiscales se analizan según el momento en que afectan a la caja.

La asociación con:

- modelo tributario;
- ejercicio fiscal;
- trimestre liquidado;
- periodo fiscal;

queda fuera del alcance de la V1 hasta disponer de reglas suficientemente fiables.

### Tendencias avanzadas

Se decidió no incorporar una página específica de tendencias en la primera versión.

Antes de construir tendencias operativas o comparaciones más avanzadas se considera preferible reforzar la clasificación de ingresos para evitar interpretaciones ambiguas.

---

# 🗺️ Roadmap

## V2 · ETL y clasificación de ingresos

- Evolución del sistema de reglas.
- Clasificación específica de ingresos.
- Identificación de servicios agrícolas.
- Identificación de servicios de obra civil.
- Identificación de subvenciones.
- Identificación de financiación recibida.
- Incorporación de una clasificación explícita de ingreso operativo.
- Pruebas de regresión para garantizar que las mejoras no alteran las clasificaciones previamente validadas.

## V2 · Fiscalidad

- Diferenciar fecha bancaria y periodo tributario.
- Identificar modelo fiscal cuando la información lo permita.
- Incorporar ejercicio fiscal.
- Incorporar trimestre liquidado.
- Incorporar periodo fiscal.

## V2 · Power BI

- Página de tendencias.
- Comparaciones interanuales avanzadas.
- Análisis específico de ingresos operativos.
- Drillthrough desde otras áreas analíticas.
- Tooltips personalizados.
- Mejoras adicionales de experiencia de usuario.

---

# 🛠️ Tecnologías utilizadas

### Data / ETL

- Python
- pandas
- JSON
- CSV

### Business Intelligence

- Power BI Desktop
- Power Query
- DAX
- Modelado dimensional
- Drillthrough
- Visualizaciones interactivas

### Desarrollo y documentación

- Git
- GitHub
- Markdown
- PowerShell

---

# 📁 Estructura del repositorio

> **IMPORTANTE:** ajustar esta sección a los nombres finales reales de tus carpetas antes de publicar.

Una estructura representativa del proyecto es:

```text
PowerBI_ObraCivil_Analytics/
│
├── data/
│   └── public/
│       └── dataset_anonimizado.csv
│
├── docs/
│   ├── Data_Privacy_and_Anonymization.md
│   └── images/
│
├── notes/
│   └── progress_log.txt
│
├── powerbi/
│   └── ...
│
├── scripts/
│   └── ...
│
├── README.md
└── README_ES.md
```

Los datos originales, configuraciones privadas y reglas sensibles no deben formar parte del repositorio público.

---

# 🚀 Cómo explorar el proyecto

Para una revisión rápida del portfolio se recomienda:

1. Consultar la captura de `Resumen financiero`.
2. Revisar la arquitectura ETL → Power BI.
3. Explorar las diferentes páginas del dashboard.
4. Revisar la estrategia de privacidad y anonimización.
5. Consultar el roadmap para conocer las mejoras previstas.

Si se dispone de Power BI Desktop, puede abrirse el fichero público incluido en la carpeta correspondiente del repositorio.

---

# 🧠 Competencias demostradas

Este proyecto ha sido desarrollado como parte de un portfolio orientado a oportunidades profesionales en **Data Analytics y Business Intelligence**.

El proyecto permite demostrar competencias en:

- análisis de requisitos;
- transformación y limpieza de datos;
- ETL con Python/pandas;
- diseño de reglas de categorización;
- controles de calidad;
- anonimización de datos;
- modelado de datos;
- creación de medidas DAX;
- diseño de KPIs;
- visualización financiera;
- interacción y drillthrough en Power BI;
- análisis crítico de limitaciones;
- documentación técnica;
- Git y control de versiones.

Una parte importante del trabajo ha consistido no solo en construir visualizaciones, sino también en determinar **qué conclusiones pueden sostenerse con los datos disponibles y cuáles requieren mejorar previamente la semántica del modelo**.

---

# 📌 Estado del proyecto

**Versión actual: V1**

La V1 incluye un flujo funcional desde la preparación y anonimización de los movimientos hasta su análisis en Power BI y su exploración a nivel transaccional.

Las mejoras identificadas durante el desarrollo se mantienen documentadas en el roadmap para futuras iteraciones.

---

# 👤 Autor

**Alex**

Proyecto personal de portfolio orientado a **Data Analytics / Business Intelligence / IT Data**.

Tecnologías principales:

**Python · pandas · Power BI · DAX · Git · GitHub**