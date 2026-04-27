from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from api_client import OrderApiClient, OrderApiError


def test_api_client_reads_orders_from_json(tmp_path: Path) -> None:
    orders_path = tmp_path / "api_orders.json"
    orders_path.write_text(json.dumps([{"order_id": "o_001"}]), encoding="utf-8")

    client = OrderApiClient(orders_path=orders_path)
    orders = client.fetch_orders()

    assert orders == [{"order_id": "o_001"}]


def test_api_client_rejects_non_list_response(tmp_path: Path) -> None:
    orders_path = tmp_path / "api_orders.json"
    orders_path.write_text(json.dumps({"order_id": "o_001"}), encoding="utf-8")

    client = OrderApiClient(orders_path=orders_path, retries=1)

    with pytest.raises(OrderApiError):
        client.fetch_orders()


def test_api_client_retries_when_file_is_missing(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing.json"
    client = OrderApiClient(orders_path=missing_path, retries=2, backoff_seconds=0)

    with pytest.raises(OrderApiError):
        client.fetch_orders()
