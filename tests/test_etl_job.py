from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import etl_job


class FakeOrderApiClient:
    def __init__(self, orders_path: Path) -> None:
        self.orders_path = orders_path

    def fetch_orders(self) -> list[dict]:
        return json.loads(self.orders_path.read_text(encoding="utf-8"))


def test_run_etl_end_to_end_with_csv(tmp_path: Path, monkeypatch) -> None:
    project_root = tmp_path
    sample_data = project_root / "sample_data"
    output = project_root / "output"
    sample_data.mkdir()

    users = pd.DataFrame(
        [{"user_id": "u_001", "email": "user001@example.com", "created_at": "2025-01-01", "country": "CO"}]
    )
    products = pd.DataFrame(
        [{"sku": "p_001", "name": "Product 001", "category": "accessories", "price": "10.00"}]
    )
    orders = [
        {
            "order_id": "o_001",
            "user_id": "u_001",
            "amount": 10.0,
            "currency": "USD",
            "created_at": "2025-08-01T10:00:00Z",
            "items": [{"sku": "p_001", "qty": 1, "price": 10.0}],
            "metadata": {"source": "api", "promo": None},
        }
    ]

    users.to_csv(sample_data / "users.csv", index=False)
    products.to_csv(sample_data / "products.csv", index=False)
    (sample_data / "api_orders.json").write_text(json.dumps(orders), encoding="utf-8")

    monkeypatch.setattr(etl_job, "PROJECT_ROOT", project_root)
    monkeypatch.setattr(etl_job, "SAMPLE_DATA", sample_data)
    monkeypatch.setattr(etl_job, "OUTPUT", output)
    monkeypatch.setattr(etl_job, "OrderApiClient", lambda: FakeOrderApiClient(sample_data / "api_orders.json"))

    metrics = etl_job.run_etl(since="2025-08-01", dimension_source="csv")

    assert metrics["orders_input"] == 1
    assert metrics["fact_rows"] == 1
    assert metrics["rejected_rows"] == 0
    assert metrics["processed_dates_count"] == 1
    assert metrics["skipped_dates_count"] == 0
    assert (output / "warehouse.duckdb").exists()
    assert (output / "state" / "last_run.json").exists()
    assert (output / "state" / "processed_dates.json").exists()
    assert list((output / "raw").glob("dt=*/api_orders_snapshot.json"))
    fact_files_before_second_run = list((output / "curated" / "fact_order").glob("dt=*/fact_order.parquet"))
    assert fact_files_before_second_run

    second_run_metrics = etl_job.run_etl(since="2025-08-01", dimension_source="csv")

    assert second_run_metrics["processed_dates_count"] == 0
    assert second_run_metrics["skipped_dates_count"] == 1
    assert second_run_metrics["fact_rows"] == 0
    assert second_run_metrics["rejected_rows"] == 0
    assert second_run_metrics["dimension_source"] == "not_loaded"
    assert list((output / "curated" / "fact_order").glob("dt=*/fact_order.parquet")) == fact_files_before_second_run

    reprocess_metrics = etl_job.run_etl(since="2025-08-01", dimension_source="csv", reprocess=True)

    assert reprocess_metrics["processed_dates_count"] == 1
    assert reprocess_metrics["skipped_dates_count"] == 0
    assert reprocess_metrics["fact_rows"] == 1
