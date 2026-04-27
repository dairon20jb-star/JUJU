from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.transforms import normalize_products, normalize_users, transform


def users_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"user_id": " u_001 ", "email": "USER001@EXAMPLE.COM ", "created_at": "2025-01-01", "country": "co"},
            {"user_id": "u_002", "email": "user002@example.com", "created_at": "2025-01-02", "country": "mx"},
        ]
    )


def products_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"sku": " p_001 ", "name": " Product 001 ", "category": "Accessories", "price": "10.00"},
            {"sku": "p_002", "name": "Product 002", "category": "Books", "price": "20.00"},
        ]
    )


def valid_order(order_id: str = "o_001", created_at: str = "2025-08-01T10:00:00Z") -> dict:
    return {
        "order_id": order_id,
        "user_id": "u_001",
        "amount": 30.0,
        "currency": "usd",
        "created_at": created_at,
        "items": [
            {"sku": "p_001", "qty": 1, "price": 10.0},
            {"sku": "p_002", "qty": 1},  # price faltante: debe tomar precio maestro
        ],
        "metadata": {"source": "api", "promo": "PROMO10"},
    }


def test_normalize_users_cleans_text_and_dates() -> None:
    result = normalize_users(users_df())

    assert result.loc[0, "user_id"] == "u_001"
    assert result.loc[0, "email"] == "user001@example.com"
    assert result.loc[0, "country"] == "CO"
    assert str(result.loc[0, "created_at"]) == "2025-01-01"


def test_normalize_products_cleans_text_and_price() -> None:
    result = normalize_products(products_df())

    assert result.loc[0, "sku"] == "p_001"
    assert result.loc[0, "name"] == "Product 001"
    assert result.loc[0, "category"] == "accessories"
    assert result.loc[0, "price"] == 10.0


def test_transform_creates_fact_rows_and_uses_product_price_when_item_price_is_missing() -> None:
    result = transform(
        orders=[valid_order()],
        users=users_df(),
        products=products_df(),
        since=None,
        dimension_source="csv",
    )

    assert result.metrics["orders_input"] == 1
    assert result.metrics["fact_rows"] == 2
    assert result.metrics["rejected_rows"] == 0
    assert result.fact_order["line_amount"].tolist() == [10.0, 20.0]
    assert result.fact_order["currency"].tolist() == ["USD", "USD"]
    assert result.fact_order["promo"].tolist() == ["PROMO10", "PROMO10"]


def test_transform_removes_duplicate_order_id() -> None:
    result = transform(
        orders=[valid_order("o_dup"), valid_order("o_dup")],
        users=users_df(),
        products=products_df(),
    )

    assert result.metrics["orders_input"] == 2
    assert result.metrics["orders_after_dedupe"] == 1
    assert result.metrics["duplicates_removed"] == 1
    assert result.metrics["fact_rows"] == 2


def test_transform_rejects_common_bad_records() -> None:
    bad_orders = [
        {**valid_order("bad_date"), "created_at": None},
        {**valid_order("bad_items"), "items": []},
        {**valid_order("bad_user"), "user_id": "u_999"},
        {**valid_order("bad_sku"), "items": [{"sku": "p_999", "qty": 1, "price": 10.0}]},
        {**valid_order("bad_qty"), "items": [{"sku": "p_001", "qty": 0, "price": 10.0}]},
        {**valid_order("bad_price"), "items": [{"sku": "p_001", "qty": 1, "price": -1.0}]},
        {
            "order_id": "missing_items",
            "user_id": "u_001",
            "amount": 10.0,
            "currency": "USD",
            "created_at": "2025-08-01T10:00:00Z",
        },
    ]

    result = transform(
        orders=bad_orders,
        users=users_df(),
        products=products_df(),
    )

    reasons = set(result.rejected_orders["reason"].tolist())

    assert result.metrics["fact_rows"] == 0
    assert result.metrics["rejected_rows"] == 7
    assert "invalid created_at" in reasons
    assert "items empty or invalid" in reasons
    assert "unknown user_id" in reasons
    assert "unknown sku at item 1" in reasons
    assert "invalid qty at item 1" in reasons
    assert "invalid price at item 1" in reasons
    assert "missing fields: items" in reasons


def test_transform_filters_orders_before_since() -> None:
    result = transform(
        orders=[
            valid_order("old_order", "2025-07-31T23:59:59Z"),
            valid_order("new_order", "2025-08-01T00:00:00Z"),
        ],
        users=users_df(),
        products=products_df(),
        since="2025-08-01",
    )

    assert result.metrics["fact_rows"] == 2
    assert set(result.fact_order["order_id"]) == {"new_order"}
