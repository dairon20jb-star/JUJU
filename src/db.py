from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd


DDL = """
CREATE TABLE IF NOT EXISTS dim_user (
  user_id VARCHAR PRIMARY KEY,
  email VARCHAR,
  created_at DATE,
  country VARCHAR
);

CREATE TABLE IF NOT EXISTS dim_product (
  sku VARCHAR PRIMARY KEY,
  name VARCHAR,
  category VARCHAR,
  price DECIMAL(12,2)
);

CREATE TABLE IF NOT EXISTS fact_order (
  order_id VARCHAR,
  order_line_id VARCHAR PRIMARY KEY,
  user_id VARCHAR,
  sku VARCHAR,
  qty INTEGER,
  unit_price DECIMAL(12,2),
  line_amount DECIMAL(12,2),
  order_amount DECIMAL(12,2),
  currency VARCHAR,
  created_at TIMESTAMP,
  dt DATE,
  source VARCHAR,
  promo VARCHAR
);

CREATE TABLE IF NOT EXISTS rejected_order (
  order_id VARCHAR,
  user_id VARCHAR,
  created_at VARCHAR,
  reason VARCHAR,
  raw_payload VARCHAR
);
"""


def connect(db_path: Path) -> duckdb.DuckDBPyConnection:
    """Abre DuckDB y asegura que existan las tablas."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    con.execute(DDL)
    return con


def replace_table(con: duckdb.DuckDBPyConnection, table_name: str, data: pd.DataFrame) -> None:
    """Reemplaza una tabla completa con el DataFrame recibido.

    El DELETE previo evita acumular registros si el ETL se ejecuta nuevamente.
    """
    con.execute(f"DELETE FROM {table_name}")

    if data.empty:
        return

    con.register("data_to_load", data)
    con.execute(f"INSERT INTO {table_name} SELECT * FROM data_to_load")
    con.unregister("data_to_load")


def load_warehouse(
    db_path: Path,
    dim_user: pd.DataFrame,
    dim_product: pd.DataFrame,
    fact_order: pd.DataFrame,
    rejected_orders: pd.DataFrame,
) -> None:
    """Carga las salidas finales al warehouse local DuckDB."""
    with connect(db_path) as con:
        # Las dimensiones se reemplazan completas porque son tablas pequeñas.
        replace_table(con, "dim_user", dim_user)
        replace_table(con, "dim_product", dim_product)

        # Hechos y rechazos se reemplazan completos para mantener consistencia.
        replace_table(con, "fact_order", fact_order)
        replace_table(con, "rejected_order", rejected_orders)
