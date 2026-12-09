# Data Privacy and Anonymization

## Objetivo

El proyecto utiliza originalmente información financiera real procedente de movimientos bancarios empresariales.

Debido al carácter confidencial de estos datos, ninguna información financiera original utilizada durante el análisis se publica en el repositorio.

El proyecto mantiene una separación estricta entre los datos privados utilizados durante el procesamiento y el dataset público utilizado para demostrar la solución de Business Intelligence.

## Datos privados

Los archivos originales y los datasets enriquecidos contienen información empresarial confidencial y permanecen exclusivamente en el entorno local de desarrollo.

Estos archivos no forman parte del repositorio público.

## Dataset público

Para la versión pública del proyecto se genera un dataset específicamente preparado para portfolio.

El proceso protege, entre otros elementos:

- Identidades de clientes.
- Identidades de proveedores y otras contrapartes.
- Descripciones bancarias originales.
- Importes financieros reales.
- Saldos bancarios reales.
- Identificadores internos de operaciones.

## Principios de anonimización

La versión pública utiliza identificadores ficticios y valores monetarios sintéticos.

La transformación está diseñada para conservar únicamente la estructura analítica necesaria para demostrar las funcionalidades del dashboard, incluyendo:

- Dimensión temporal.
- Tipos de movimiento.
- Categorías de negocio.
- Relaciones entre movimientos y contrapartes pseudonimizadas.
- Patrones útiles para visualización y análisis.

Los valores monetarios mostrados en la versión pública no deben interpretarse como cifras financieras reales de la empresa.

## Separación entre entorno privado y público

El flujo del proyecto diferencia explícitamente:

**Entorno privado**

Datos originales → Limpieza → Normalización → Categorización → Dataset interno enriquecido.

**Entorno público**

Dataset interno enriquecido → Proceso privado de anonimización → Dataset público → Power BI Portfolio.

## Seguridad del proceso

La implementación y los parámetros específicos utilizados para generar los datos anonimizados no forman parte del repositorio público.

El repositorio contiene únicamente los datos y artefactos necesarios para demostrar las capacidades analíticas y de Business Intelligence del proyecto.

## Power BI

La versión pública del informe Power BI utiliza exclusivamente el dataset anonimizado.

El dataset público conserva una estructura compatible con el modelo analítico interno, permitiendo reutilizar el diseño del modelo, las medidas y las visualizaciones sin exponer información financiera confidencial.