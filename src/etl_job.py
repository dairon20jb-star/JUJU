"""Orquestador principal del pipeline ETL.

Este archivo conecta todas las piezas del proyecto:

1. Lee órdenes desde el archivo JSON de entrada.
2. Guarda una copia raw de las órdenes recibidas.
3. Controla qué fechas ya fueron procesadas.
4. Lee dimensiones desde MSSQL o desde CSV si MSSQL no está disponible.
5. Ejecuta las transformaciones de calidad de datos.
6. Escribe salidas curated y carga el warehouse local en DuckDB.
7. Guarda métricas de la corrida en archivos de estado.

La regla principal de idempotencia está en `processed_dates.json`: una corrida
normal no vuelve a procesar fechas ya terminadas. Si se necesita reconstruir
todo, se debe ejecutar con `--reprocess`.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from api_client import OrderApiClient
from db import load_warehouse
from transforms import TransformResult, transform


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DATA = PROJECT_ROOT / "sample_data"
OUTPUT = PROJECT_ROOT / "output"


def ensure_output_dirs() -> None:
    """Crea las carpetas de salida que usa el ETL."""
    for folder in [
        OUTPUT / "raw",
        OUTPUT / "curated" / "dimensions",
        OUTPUT / "curated" / "fact_order",
        OUTPUT / "curated" / "rejected_orders",
        OUTPUT / "state",
    ]:
        folder.mkdir(parents=True, exist_ok=True)


def build_mssql_connection_string() -> str:
    """Arma la conexión a SQL Server Express desde variables de entorno.

    No se dejan valores fijos en el código para que cada equipo configure su
    propio servidor, base de datos y driver ODBC.
    """
    required_vars = ["MSSQL_SERVER", "MSSQL_DATABASE", "MSSQL_DRIVER"]
    missing_vars = [name for name in required_vars if not os.getenv(name)]
    if missing_vars:
        raise ValueError("Faltan variables de entorno MSSQL: " + ", ".join(missing_vars))

    server = os.environ["MSSQL_SERVER"]
    database = os.environ["MSSQL_DATABASE"]
    driver = os.environ["MSSQL_DRIVER"]

    return (
        f"DRIVER={{{driver}}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        "Trusted_Connection=yes;"
        "TrustServerCertificate=yes;"
    )


def read_query(conn, query: str) -> pd.DataFrame:
    """Ejecuta SQL y devuelve un DataFrame sin depender de SQLAlchemy."""
    cursor = conn.cursor()
    cursor.execute(query)
    columns = [column[0] for column in cursor.description]
    rows = cursor.fetchall()
    return pd.DataFrame.from_records(rows, columns=columns)


def read_dimensions_from_mssql() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lee users y products desde SQL Server Express."""
    import pyodbc

    connection_string = build_mssql_connection_string()

    with pyodbc.connect(connection_string) as conn:
        users = read_query(conn, "SELECT user_id, email, created_at, country FROM dbo.users")
        products = read_query(conn, "SELECT sku, name, category, price FROM dbo.products")

    return users, products


def read_dimensions_from_csv() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lee users y products desde sample_data."""
    users = pd.read_csv(SAMPLE_DATA / "users.csv", dtype=str)
    products = pd.read_csv(SAMPLE_DATA / "products.csv", dtype=str)
    return users, products


def read_dimensions(source: str) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """Lee dimensiones desde la fuente indicada.

    Si se solicita MSSQL, se intenta conectar hasta 3 veces. Si esos intentos
    fallan, se usan los CSV de `sample_data` para mantener la ejecución local.
    El tercer valor retornado indica la fuente que realmente se usó.
    """
    if source == "mssql":
        for attempt in range(1, 4):
            try:
                users, products = read_dimensions_from_mssql()
                return users, products, "mssql"
            except Exception as exc:
                print(f"Intento {attempt}/3 fallido leyendo MSSQL: {exc}")
                if attempt < 3:
                    time.sleep(1)

        print("No fue posible leer MSSQL. Se usará CSV como respaldo.")
        users, products = read_dimensions_from_csv()
        return users, products, "csv"

    if source == "csv":
        users, products = read_dimensions_from_csv()
        return users, products, "csv"

    raise ValueError("dimension_source debe ser 'mssql' o 'csv'.")


def write_raw_orders(orders: list[dict]) -> None:
    """Guarda una copia exacta de las órdenes recibidas.

    Esta capa raw sirve para auditoría: permite revisar qué llegó antes de
    aplicar validaciones, deduplicación o rechazos.
    """
    run_date = datetime.now(timezone.utc).date().isoformat()
    raw_partition = OUTPUT / "raw" / f"dt={run_date}"
    raw_partition.mkdir(parents=True, exist_ok=True)

    raw_path = raw_partition / "api_orders_snapshot.json"
    with raw_path.open("w", encoding="utf-8") as file:
        json.dump(orders, file, indent=2, ensure_ascii=False)


def replace_folder(folder: Path) -> None:
    """Recrea una carpeta para escribir una salida limpia."""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True, exist_ok=True)


def get_order_date(order: dict) -> str | None:
    """Obtiene la fecha YYYY-MM-DD de una orden si created_at es válido."""
    created_at = pd.to_datetime(order.get("created_at"), utc=True, errors="coerce")
    if pd.isna(created_at):
        return None
    return created_at.date().isoformat()


def read_processed_dates() -> set[str]:
    """Lee las fechas ya procesadas desde state."""
    state_path = OUTPUT / "state" / "processed_dates.json"
    if not state_path.exists():
        return set()

    with state_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    return set(data.get("processed_dates", []))


def write_processed_dates(processed_dates: set[str]) -> None:
    """Guarda las fechas procesadas solo al final de una corrida exitosa."""
    state_path = OUTPUT / "state" / "processed_dates.json"
    data = {"processed_dates": sorted(processed_dates)}

    with state_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)


def filter_orders_by_processed_dates(
    orders: list[dict],
    already_processed_dates: set[str],
    reprocess: bool,
) -> tuple[list[dict], list[str], list[str]]:
    """Filtra órdenes de fechas ya procesadas.

    En una corrida normal solo deja pasar órdenes de fechas nuevas. Con
    `--reprocess`, devuelve todas las órdenes para reconstruir las salidas.
    También retorna las fechas que se procesarán y las que fueron omitidas para
    dejarlas registradas en `last_run.json`.
    """
    dates_in_input = sorted({date for order in orders if (date := get_order_date(order)) is not None})

    if reprocess:
        return orders, dates_in_input, []

    dates_to_process = [date for date in dates_in_input if date not in already_processed_dates]
    skipped_dates = [date for date in dates_in_input if date in already_processed_dates]
    dates_to_process_set = set(dates_to_process)

    filtered_orders = []
    for order in orders:
        order_date = get_order_date(order)
        if order_date is None or order_date in dates_to_process_set:
            filtered_orders.append(order)

    return filtered_orders, dates_to_process, skipped_dates


def write_curated(result: TransformResult) -> None:
    """Escribe dimensiones, hechos y rechazados en `output/curated`."""
    dimensions_dir = OUTPUT / "curated" / "dimensions"
    dimensions_dir.mkdir(parents=True, exist_ok=True)

    result.dim_user.to_csv(dimensions_dir / "dim_user.csv", index=False)
    result.dim_product.to_csv(dimensions_dir / "dim_product.csv", index=False)

    write_fact_partitions(result.fact_order)
    write_rejected_partitions(result.rejected_orders)


def write_fact_partitions(fact_order: pd.DataFrame) -> None:
    """Escribe fact_order particionado por día."""
    fact_root = OUTPUT / "curated" / "fact_order"
    replace_folder(fact_root)

    if fact_order.empty:
        return

    for dt, partition in fact_order.groupby("dt"):
        partition_dir = fact_root / f"dt={dt}"
        partition_dir.mkdir(parents=True, exist_ok=True)
        partition.to_parquet(partition_dir / "fact_order.parquet", index=False)


def write_rejected_partitions(rejected_orders: pd.DataFrame) -> None:
    """Escribe rechazados particionados por razón."""
    rejected_root = OUTPUT / "curated" / "rejected_orders"
    replace_folder(rejected_root)

    if rejected_orders.empty:
        return

    for reason, partition in rejected_orders.groupby("reason"):
        safe_reason = str(reason).replace(" ", "_").replace(":", "").replace("/", "_")
        partition_dir = rejected_root / f"reason={safe_reason}"
        partition_dir.mkdir(parents=True, exist_ok=True)
        partition.to_parquet(partition_dir / "rejected_orders.parquet", index=False)


def write_state(
    metrics: dict[str, int | str],
    since: str | None,
    processed_dates_this_run: list[str],
    skipped_dates_this_run: list[str],
    reprocess: bool,
) -> None:
    """Guarda el resumen de la última corrida."""
    state_path = OUTPUT / "state" / "last_run.json"
    state = {
        "since": since,
        "reprocess": reprocess,
        "processed_dates_this_run": processed_dates_this_run,
        "skipped_dates_this_run": skipped_dates_this_run,
        "metrics": metrics,
    }

    with state_path.open("w", encoding="utf-8") as file:
        json.dump(state, file, indent=2, ensure_ascii=False)


def run_etl(
    since: str | None = None,
    dimension_source: str = "mssql",
    reprocess: bool = False,
) -> dict[str, int | str]:
    """Ejecuta el flujo completo del ETL y devuelve sus métricas."""
    ensure_output_dirs()

    # 1. Leer órdenes de entrada.
    api_client = OrderApiClient()
    orders = api_client.fetch_orders()
    write_raw_orders(orders)

    processed_dates = read_processed_dates()
    orders_to_process, processed_dates_this_run, skipped_dates_this_run = filter_orders_by_processed_dates(
        orders=orders,
        already_processed_dates=processed_dates,
        reprocess=reprocess,
    )

    # Si no hay fechas nuevas, solo registramos el estado de la corrida.
    # No se leen dimensiones ni se reescriben salidas para no borrar datos previos.
    if not reprocess and not processed_dates_this_run:
        metrics = {
            "orders_input": len(orders),
            "orders_after_dedupe": 0,
            "duplicates_removed": 0,
            "fact_rows": 0,
            "rejected_rows": 0,
            "dimension_source": "not_loaded",
            "processed_dates_count": 0,
            "skipped_dates_count": len(skipped_dates_this_run),
        }
        write_state(metrics, since, processed_dates_this_run, skipped_dates_this_run, reprocess)
        return metrics

    # 2. Leer dimensiones desde MSSQL o desde CSV si aplica.
    users, products, source_name = read_dimensions(dimension_source)

    # 3. Transformar y separar registros válidos y rechazados.
    result = transform(orders_to_process, users, products, since=since, dimension_source=source_name)
    result.metrics["processed_dates_count"] = len(processed_dates_this_run)
    result.metrics["skipped_dates_count"] = len(skipped_dates_this_run)

    # 4. Escribir archivos finales.
    write_curated(result)

    # 5. Cargar el warehouse local.
    load_warehouse(
        db_path=OUTPUT / "warehouse.duckdb",
        dim_user=result.dim_user,
        dim_product=result.dim_product,
        fact_order=result.fact_order,
        rejected_orders=result.rejected_orders,
    )

    # 6. Guardar estado al final de una corrida exitosa.
    if not reprocess:
        processed_dates.update(processed_dates_this_run)
    else:
        processed_dates.update(processed_dates_this_run)

    write_processed_dates(processed_dates)
    write_state(result.metrics, since, processed_dates_this_run, skipped_dates_this_run, reprocess)

    return result.metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Ejecuta el proceso ETL.")
    parser.add_argument("--since", default=None, help="Procesa órdenes desde esta fecha ISO.")
    parser.add_argument("--reprocess", action="store_true", help="Reprocesa fechas aunque ya estén marcadas.")
    parser.add_argument(
        "--dimension-source",
        choices=["mssql", "csv"],
        default="mssql",
        help="Origen de dimensiones: mssql por defecto, csv como respaldo.",
    )
    args = parser.parse_args()

    metrics = run_etl(since=args.since, dimension_source=args.dimension_source, reprocess=args.reprocess)
    print(json.dumps(metrics, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
