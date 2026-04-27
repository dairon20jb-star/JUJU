from __future__ import annotations

import argparse
import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DATA = ROOT / "sample_data"


COUNTRIES = ["CO", "MX", "CL", "PE", "AR"]
CATEGORIES = ["accessories", "hardware", "books", "office", "furniture"]


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def build_users(n_users: int) -> list[dict]:
    users: list[dict] = []
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    for i in range(1, n_users + 1):
        users.append(
            {
                "user_id": f"u_{i:03d}",
                "email": f"user{i:03d}@example.com",
                "created_at": (start + timedelta(days=i - 1)).date().isoformat(),
                "country": COUNTRIES[(i - 1) % len(COUNTRIES)],
            }
        )
    return users


def build_products(n_products: int) -> list[dict]:
    products: list[dict] = []
    for i in range(1, n_products + 1):
        base_price = 8 + (i * 3.75)
        products.append(
            {
                "sku": f"p_{i:03d}",
                "name": f"Product {i:03d}",
                "category": CATEGORIES[(i - 1) % len(CATEGORIES)],
                "price": f"{base_price:.2f}",
            }
        )
    return products


def _random_items(rng: random.Random, products: list[dict], allow_missing_price: bool = True) -> list[dict]:
    item_count = rng.randint(1, 3)
    items: list[dict] = []
    for _ in range(item_count):
        product = rng.choice(products)
        qty = rng.randint(1, 4)
        include_price = True
        if allow_missing_price and rng.random() < 0.2:
            include_price = False
        item = {"sku": product["sku"], "qty": qty}
        if include_price:
            item["price"] = float(product["price"])
        items.append(item)
    return items


def build_orders(n_orders: int, days: int, users: list[dict], products: list[dict], seed: int) -> list[dict]:
    if n_orders < 12:
        raise ValueError("n_orders debe ser >= 12 para incluir casos de prueba y datos válidos.")

    rng = random.Random(seed)
    start = datetime(2025, 8, 1, tzinfo=timezone.utc)

    issue_target = min(10, max(8, n_orders // 5))
    valid_target = n_orders - issue_target
    orders: list[dict] = []

    # Órdenes válidas.
    for i in range(1, valid_target + 1):
        created_at = start + timedelta(days=rng.randint(0, max(days - 1, 0)), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
        user = rng.choice(users)
        items = _random_items(rng, products, allow_missing_price=True)
        order_amount = round(
            sum(float(it.get("price", 0) or 0) * float(it.get("qty", 0) or 0) for it in items),
            2,
        )
        orders.append(
            {
                "order_id": f"o_{i:04d}",
                "user_id": user["user_id"],
                "amount": order_amount,
                "currency": "USD",
                "created_at": created_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "items": items,
                "metadata": {"source": "api", "promo": None if rng.random() < 0.7 else "PROMO10"},
            }
        )

    # Duplicados intencionales para validar la deduplicación.
    dup_a = dict(orders[0])
    dup_a["metadata"] = {"source": "api", "promo": "DUPLICATE_A"}
    dup_b = dict(orders[1])
    dup_b["metadata"] = {"source": "api", "promo": "DUPLICATE_B"}

    # Casos inválidos para validar reglas de calidad.
    invalid_cases = [
        {
            "order_id": "o_bad_001",
            "user_id": users[0]["user_id"],
            "amount": 20.0,
            "currency": "USD",
            "created_at": None,  # fecha inválida
            "items": [{"sku": products[0]["sku"], "qty": 1, "price": float(products[0]["price"])}],
            "metadata": {"source": "api", "promo": None},
        },
        {
            "order_id": "o_bad_002",
            "user_id": users[1]["user_id"],
            "amount": 15.0,
            "currency": "USD",
            "created_at": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "items": [],  # orden sin items
            "metadata": {"source": "api", "promo": None},
        },
        {
            "order_id": "o_bad_003",
            "user_id": "u_999",  # usuario inexistente
            "amount": 12.0,
            "currency": "USD",
            "created_at": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "items": [{"sku": products[2]["sku"], "qty": 1, "price": float(products[2]["price"])}],
            "metadata": {"source": "api", "promo": None},
        },
        {
            "order_id": "o_bad_004",
            "user_id": users[2]["user_id"],
            "amount": 50.0,
            "currency": "USD",
            "created_at": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "items": [{"sku": "p_999", "qty": 1, "price": 50.0}],  # producto inexistente
            "metadata": {"source": "api", "promo": None},
        },
        {
            "order_id": "o_bad_005",
            "user_id": users[3]["user_id"],
            "amount": 0.0,
            "currency": "USD",
            "created_at": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "items": [{"sku": products[3]["sku"], "qty": 0, "price": float(products[3]["price"])}],  # cantidad inválida
            "metadata": {"source": "api", "promo": None},
        },
        {
            "order_id": "o_bad_006",
            "user_id": users[4]["user_id"],
            "amount": -10.0,
            "currency": "USD",
            "created_at": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "items": [{"sku": products[4]["sku"], "qty": 1, "price": -10.0}],  # precio inválido
            "metadata": {"source": "api", "promo": None},
        },
        {
            "order_id": "o_bad_007",
            "user_id": users[5]["user_id"],
            "amount": 22.0,
            "currency": "USD",
            "created_at": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            # falta "items"
            "metadata": {"source": "api", "promo": None},
        },
        {
            "order_id": "o_bad_008",
            "user_id": users[6]["user_id"],
            "amount": 35.0,
            "currency": "USD",
            # falta "created_at"
            "items": [{"sku": products[5]["sku"], "qty": 1, "price": float(products[5]["price"])}],
            "metadata": {"source": "api", "promo": None},
        },
    ]

    issue_orders: list[dict] = [dup_a, dup_b] + invalid_cases
    issue_orders = issue_orders[:issue_target]
    orders.extend(issue_orders)

    # Respeta el total solicitado por parámetro.
    orders = orders[:n_orders]
    rng.shuffle(orders)
    return orders


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera datos de muestra para el ETL.")
    parser.add_argument("--users", type=int, default=40)
    parser.add_argument("--products", type=int, default=30)
    parser.add_argument("--orders", type=int, default=50)
    parser.add_argument("--days", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    users = build_users(args.users)
    products = build_products(args.products)
    orders = build_orders(args.orders, args.days, users, products, args.seed)

    SAMPLE_DATA.mkdir(parents=True, exist_ok=True)
    write_csv(SAMPLE_DATA / "users.csv", users)
    write_csv(SAMPLE_DATA / "products.csv", products)
    with (SAMPLE_DATA / "api_orders.json").open("w", encoding="utf-8") as f:
        json.dump(orders, f, indent=2, ensure_ascii=False)

    print(f"Generados users={len(users)}, products={len(products)}, orders={len(orders)} en {SAMPLE_DATA}")


if __name__ == "__main__":
    main()
