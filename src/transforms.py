"""Transformaciones principales del pipeline ETL.

Este módulo recibe datos crudos de órdenes, usuarios y productos, y los convierte
en tablas listas para análisis:

- `dim_user`: usuarios limpios.
- `dim_product`: productos limpios.
- `fact_order`: líneas de orden válidas para métricas de negocio.
- `rejected_orders`: órdenes o líneas rechazadas con la razón del problema.

Casos que permite tratar:

- Usuarios y productos duplicados.
- Órdenes duplicadas por `order_id`.
- Órdenes sin campos obligatorios.
- Fechas de orden inválidas.
- Órdenes anteriores al parámetro incremental `--since`.
- Órdenes sin items o con items mal formados.
- Usuarios que no existen en la dimensión de usuarios.
- Productos que no existen en la dimensión de productos.
- Cantidades inválidas o menores/iguales a cero.
- Precios inválidos o negativos.
- Items sin precio, usando como respaldo el precio maestro del producto.

El módulo separa los registros válidos de los rechazados para cargar datos
consistentes y conservar el detalle de los problemas detectados.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd


REQUIRED_ORDER_FIELDS = {"order_id", "user_id", "created_at", "items"}


@dataclass
class TransformResult:
    """Resultado completo de la transformación.

    Guardamos todo junto para que el ETL pueda escribir salidas y métricas sin
    tener que recalcular nada.
    """

    dim_user: pd.DataFrame
    dim_product: pd.DataFrame
    fact_order: pd.DataFrame
    rejected_orders: pd.DataFrame
    metrics: dict[str, int | str]


def normalize_users(users: pd.DataFrame) -> pd.DataFrame:
    """Limpia usuarios y deja solo columnas necesarias para la dimensión."""
    dim_user = users.copy()

    dim_user["user_id"] = dim_user["user_id"].astype(str).str.strip()
    dim_user["email"] = dim_user["email"].astype(str).str.strip().str.lower()
    dim_user["country"] = dim_user["country"].astype(str).str.strip().str.upper()
    dim_user["created_at"] = pd.to_datetime(dim_user["created_at"], errors="coerce").dt.date

    # Si llega un usuario duplicado, conservamos la última versión.
    dim_user = dim_user.drop_duplicates(subset=["user_id"], keep="last")

    return dim_user[["user_id", "email", "created_at", "country"]]


def normalize_products(products: pd.DataFrame) -> pd.DataFrame:
    """Limpia productos y convierte precio a número."""
    dim_product = products.copy()

    dim_product["sku"] = dim_product["sku"].astype(str).str.strip()
    dim_product["name"] = dim_product["name"].astype(str).str.strip()
    dim_product["category"] = dim_product["category"].astype(str).str.strip().str.lower()
    dim_product["price"] = pd.to_numeric(dim_product["price"], errors="coerce")

    # Si llega un producto duplicado, conservamos la última versión.
    dim_product = dim_product.drop_duplicates(subset=["sku"], keep="last")

    return dim_product[["sku", "name", "category", "price"]]


def parse_since(since: str | None) -> pd.Timestamp | None:
    """Convierte el parámetro incremental a fecha/hora comparable."""
    if not since:
        return None
    return pd.to_datetime(since, utc=True, errors="raise")


def reject_order(order: dict[str, Any], reason: str) -> dict[str, Any]:
    """Crea una fila de rechazo con la razón y el payload original."""
    return {
        "order_id": str(order.get("order_id", "")),
        "user_id": str(order.get("user_id", "")),
        "created_at": order.get("created_at"),
        "reason": reason,
        "raw_payload": str(order),
    }


def dedupe_orders(orders: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Elimina duplicados por order_id.

    Si dos registros tienen el mismo order_id, dejamos el que tenga más campos
    completos. Así se evita duplicar ventas y se prioriza el registro más útil.
    """
    best_order_by_id: dict[str, dict[str, Any]] = {}
    duplicate_count = 0

    for order in orders:
        order_id = str(order.get("order_id", "")).strip()
        if not order_id:
            continue

        if order_id not in best_order_by_id:
            best_order_by_id[order_id] = order
            continue

        duplicate_count += 1

        current_order = best_order_by_id[order_id]
        current_score = count_filled_values(current_order)
        new_score = count_filled_values(order)

        if new_score >= current_score:
            best_order_by_id[order_id] = order

    return list(best_order_by_id.values()), duplicate_count


def count_filled_values(order: dict[str, Any]) -> int:
    """Cuenta cuantos campos principales vienen con valor."""
    filled = 0
    for value in order.values():
        if value not in (None, "", []):
            filled += 1
    return filled


def build_fact_and_rejections(
    orders: list[dict[str, Any]],
    dim_user: pd.DataFrame,
    dim_product: pd.DataFrame,
    since: str | None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Convierte órdenes válidas en fact_order y separa las inválidas."""
    since_timestamp = parse_since(since)

    valid_users = set(dim_user["user_id"].astype(str))
    valid_products = set(dim_product["sku"].astype(str))
    product_price_by_sku = dim_product.set_index("sku")["price"].to_dict()

    deduped_orders, duplicates_removed = dedupe_orders(orders)

    fact_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []

    for order in deduped_orders:
        missing_fields = REQUIRED_ORDER_FIELDS - set(order.keys())
        if missing_fields:
            reason = "missing fields: " + ",".join(sorted(missing_fields))
            rejected_rows.append(reject_order(order, reason))
            continue

        created_at = pd.to_datetime(order.get("created_at"), utc=True, errors="coerce")
        if pd.isna(created_at):
            rejected_rows.append(reject_order(order, "invalid created_at"))
            continue

        if since_timestamp is not None and created_at < since_timestamp:
            continue

        items = order.get("items")
        if not isinstance(items, list) or len(items) == 0:
            rejected_rows.append(reject_order(order, "items empty or invalid"))
            continue

        user_id = str(order.get("user_id", "")).strip()
        if user_id not in valid_users:
            rejected_rows.append(reject_order(order, "unknown user_id"))
            continue

        for item_index, item in enumerate(items, start=1):
            sku = str(item.get("sku", "")).strip()
            if sku not in valid_products:
                rejected_rows.append(reject_order(order, f"unknown sku at item {item_index}"))
                continue

            qty = pd.to_numeric(item.get("qty"), errors="coerce")
            price = pd.to_numeric(item.get("price"), errors="coerce")

            # Si la API no trae price, usamos el precio maestro del producto.
            if pd.isna(price):
                price = product_price_by_sku.get(sku)

            if pd.isna(qty) or float(qty) <= 0:
                rejected_rows.append(reject_order(order, f"invalid qty at item {item_index}"))
                continue

            if pd.isna(price) or float(price) < 0:
                rejected_rows.append(reject_order(order, f"invalid price at item {item_index}"))
                continue

            quantity = int(qty)
            unit_price = round(float(price), 2)

            fact_rows.append(
                {
                    "order_id": str(order["order_id"]).strip(),
                    "order_line_id": f"{str(order['order_id']).strip()}-{item_index:03d}",
                    "user_id": user_id,
                    "sku": sku,
                    "qty": quantity,
                    "unit_price": unit_price,
                    "line_amount": round(quantity * unit_price, 2),
                    "order_amount": round(float(pd.to_numeric(order.get("amount"), errors="coerce") or 0), 2),
                    "currency": str(order.get("currency", "USD")).strip().upper() or "USD",
                    "created_at": created_at.to_pydatetime(),
                    "dt": created_at.date().isoformat(),
                    "source": get_metadata_value(order, "source", "api"),
                    "promo": get_metadata_value(order, "promo", None),
                }
            )

    fact_order = pd.DataFrame(fact_rows)
    if not fact_order.empty:
        fact_order = fact_order.sort_values(["dt", "order_id", "order_line_id"]).reset_index(drop=True)

    rejected_orders = pd.DataFrame(rejected_rows)

    metrics = {
        "orders_input": len(orders),
        "orders_after_dedupe": len(deduped_orders),
        "duplicates_removed": duplicates_removed,
        "fact_rows": len(fact_order),
        "rejected_rows": len(rejected_orders),
    }

    return fact_order, rejected_orders, metrics


def get_metadata_value(order: dict[str, Any], key: str, default: Any) -> Any:
    """Obtiene valores de metadata sin fallar si metadata no existe."""
    metadata = order.get("metadata")
    if not isinstance(metadata, dict):
        return default
    return metadata.get(key, default)


def transform(
    orders: list[dict[str, Any]],
    users: pd.DataFrame,
    products: pd.DataFrame,
    since: str | None = None,
    dimension_source: str = "csv",
) -> TransformResult:
    """Función principal de transformación.

    Recibe datos crudos y devuelve dimensiones limpias, hechos, rechazados y
    métricas. Esta función será llamada por el job ETL.
    """
    dim_user = normalize_users(users)
    dim_product = normalize_products(products)

    fact_order, rejected_orders, metrics = build_fact_and_rejections(
        orders=orders,
        dim_user=dim_user,
        dim_product=dim_product,
        since=since,
    )

    metrics["dimension_source"] = dimension_source

    return TransformResult(
        dim_user=dim_user,
        dim_product=dim_product,
        fact_order=fact_order,
        rejected_orders=rejected_orders,
        metrics=metrics,
    )
