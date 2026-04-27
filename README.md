# ETL JUJU

Pipeline ETL local para la prueba técnica. Lee órdenes desde un archivo JSON que representa la respuesta de una API y dimensiones desde SQL Server Express. Si MSSQL falla después de 3 intentos, el proceso usa CSV como respaldo para poder ejecutar el flujo completo en otro equipo.

## 1. Instalar dependencias

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 2. Cargar dimensiones en SQL Server Express

Abrir `sql/init_mssql.sql` en SQL Server Management Studio y ejecutar todo.

Configuración usada:

- Servidor: `localhost\SQLEXPRESS`
- Base de datos: `etl_juju`
- Autenticación: Windows

Este script crea y carga las tablas de dimensiones:

- `dbo.users`
- `dbo.products`

## 3. Generar datos de muestra

```powershell
python src\generate_sample_data.py --users 40 --products 30 --orders 50 --days 10 --seed 42
```

Genera:

- `sample_data/users.csv`
- `sample_data/products.csv`
- `sample_data/api_orders.json`

`api_orders.json` simula las órdenes que vienen de una API.

`users.csv` y `products.csv` contienen la misma información de dimensiones que se carga en SQL Server. Se dejan como respaldo para ejecutar el pipeline cuando no sea posible conectar SQL Server Express.

## 4. Ejecutar ETL con MSSQL

Antes de ejecutar con SQL Server, configurar estas variables de entorno en PowerShell:

```powershell
$env:MSSQL_SERVER="localhost\SQLEXPRESS"
$env:MSSQL_DATABASE="etl_juju"
$env:MSSQL_DRIVER="ODBC Driver 18 for SQL Server"
```

Estas variables no quedan guardadas en el código. Cada equipo puede ajustar servidor, base de datos o driver según su instalación local.

```powershell
python src\etl_job.py --since 2025-08-01 --dimension-source mssql
```

El ETL intenta leer MSSQL hasta 3 veces. Si no logra conectarse, continúa con:

```text
sample_data/users.csv
sample_data/products.csv
```

Esto permite probar el pipeline aunque no se tenga SQL Server disponible.

El ETL registra fechas ya procesadas en:

```text
output/state/processed_dates.json
```

En ejecuciones normales, si una fecha ya fue procesada se omite para evitar reprocesarla.

Si una corrida no encuentra fechas nuevas, el ETL solo actualiza `output/state/last_run.json` y no reescribe `output/curated` ni `output/warehouse.duckdb`. En ese caso la métrica `dimension_source` queda como `not_loaded` porque no fue necesario leer dimensiones desde MSSQL ni CSV.

Para forzar reproceso:

```powershell
python src\etl_job.py --since 2025-08-01 --dimension-source mssql --reprocess
```

## 5. Ejecutar ETL directamente con CSV

```powershell
python src\etl_job.py --since 2025-08-01 --dimension-source csv
```

## 6. Ejecutar tests

```powershell
python -m pytest tests -q
```

## 7. Validar warehouse con notebook

Después de ejecutar el ETL, puedes abrir:

```text
tests/check_warehouse.ipynb
```

El notebook lee `output/warehouse.duckdb`, muestra conteos y grafica revenue por fecha, revenue por categoría y rechazos por razón.

## 8. Salidas generadas

- `output/raw/dt=YYYY-MM-DD/api_orders_snapshot.json`
- `output/curated/dimensions/dim_user.csv`
- `output/curated/dimensions/dim_product.csv`
- `output/curated/fact_order/dt=YYYY-MM-DD/fact_order.parquet`
- `output/curated/rejected_orders/reason=.../rejected_orders.parquet`
- `output/warehouse.duckdb`
- `output/state/last_run.json`
- `output/state/processed_dates.json`

## 9. Resultado esperado

Con la data generada por defecto:

```json
{
  "orders_input": 50,
  "orders_after_dedupe": 48,
  "duplicates_removed": 2,
  "fact_rows": 70,
  "rejected_rows": 8,
  "processed_dates_count": 10,
  "skipped_dates_count": 0
}
```
