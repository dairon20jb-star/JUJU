# Design notes

## Enfoque

La solución usa Python, pandas y DuckDB porque el volumen de datos es pequeño y la ejecución se puede hacer en un entorno local.

## Fuentes

- Órdenes: `sample_data/api_orders.json`, como entrada equivalente a una respuesta de API.
- Dimensiones: SQL Server Express (`dbo.users`, `dbo.products`).
- Respaldo: si MSSQL falla después de 3 intentos, el ETL usa `sample_data/users.csv` y `sample_data/products.csv`.

## Particionado

`raw` se guarda por fecha de corrida:

- `output/raw/dt=YYYY-MM-DD/api_orders_snapshot.json`

`fact_order` se guarda por fecha de negocio:

- `output/curated/fact_order/dt=YYYY-MM-DD/fact_order.parquet`

Los rechazados se guardan por razón:

- `output/curated/rejected_orders/reason=.../rejected_orders.parquet`

## Carga a Redshift

Para Redshift, los archivos curated se subirían a S3 y se cargarían con `COPY`. Las dimensiones se podrían cargar desde CSV y `fact_order` desde Parquet particionado por fecha:

```sql
COPY fact_order
FROM 's3://bucket/curated/fact_order/'
IAM_ROLE 'arn:aws:iam::account:role/redshift-copy-role'
FORMAT AS PARQUET;
```

Si una fecha se reprocesa, primero se eliminaría esa partición lógica en Redshift, por ejemplo `DELETE FROM fact_order WHERE dt = '2025-08-01'`, y luego se volvería a ejecutar `COPY` para esa fecha.

## Claves

- `dim_user.user_id`: clave de usuario.
- `dim_product.sku`: clave de producto.
- `fact_order.order_line_id`: clave de línea de orden. Se construye como `order_id + número de item` para soportar órdenes con varios productos.

## Calidad de datos

El pipeline controla duplicados por `order_id`. Si llegan dos órdenes con el mismo identificador, conserva la versión con más campos completos y registra cuántos duplicados fueron removidos.

También separa rechazos para no cargar ventas con problemas. Una orden puede ir a `rejected_order` por:

- `created_at` inválido.
- `items` vacío o faltante.
- `user_id` desconocido.
- `sku` desconocido.
- `qty` inválido.
- `price` inválido.

Si un item no trae `price`, se usa el precio maestro de `dim_product`.

## Idempotencia

El ETL registra fechas ya procesadas en `output/state/processed_dates.json`. En una corrida normal, si todas las fechas de entrada ya fueron procesadas, el job solo actualiza `output/state/last_run.json` y no reescribe `curated` ni `warehouse`.

Cuando sí hay fechas nuevas o se usa `--reprocess`, las salidas finales se reemplazan al escribir. Esto evita acumular duplicados en `fact_order`, `rejected_order` y `output/warehouse.duckdb`.

## Incrementalidad

El parámetro `--since` filtra órdenes por `created_at`. Además, `processed_dates.json` evita volver a procesar fechas completas ya terminadas. Ejemplo:

```powershell
python src\etl_job.py --since 2025-08-01 --dimension-source mssql
```

Para reprocesar fechas ya marcadas:

```powershell
python src\etl_job.py --since 2025-08-01 --dimension-source mssql --reprocess
```

Con `--reprocess`, el ETL reconstruye las salidas aunque las fechas ya existan en el estado.

## Monitoreo

El job guarda métricas en `output/state/last_run.json`:

- órdenes de entrada,
- órdenes después de dedupe,
- duplicados removidos,
- filas fact,
- filas rechazadas,
- fuente de dimensiones usada,
- fechas procesadas en la corrida,
- fechas omitidas por ya estar procesadas,
- si la corrida fue reproceso o una ejecución normal.

En producción alertaría si:

- falla la conexión a MSSQL,
- aumentan mucho los rechazados,
- no llegan órdenes nuevas,
- el job no termina.

## Dashboard

Se trabajó un dashboard en Power BI conectado a `output/warehouse.duckdb`, que contiene las tablas `dim_user`, `dim_product`, `fact_order` y `rejected_order`.

En el modelo del tablero se crean relaciones entre `fact_order[user_id]` y `dim_user[user_id]`, y entre `fact_order[sku]` y `dim_product[sku]`. También se agregan medidas como revenue total, órdenes válidas, unidades vendidas, líneas fact y rechazos.

El dashboard permite revisar métricas como revenue por fecha, revenue por categoría, volumen de órdenes y motivos de rechazo.

## Tiempo invertido

Tiempo reportado: 8 horas efectivas de desarrollo y documentación.

Este tiempo incluye análisis del requerimiento, preparación de datos de prueba, implementación del pipeline ETL, validaciones de calidad, carga en DuckDB, pruebas automatizadas, documentación y trabajo inicial del dashboard en Power BI.

## Trade-offs

MSSQL se usa como fuente relacional para las dimensiones. Los CSV permiten ejecutar el flujo aunque no haya SQL Server disponible. DuckDB permite validar el modelo analítico antes de llevarlo a Redshift.
