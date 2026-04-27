from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ORDERS_PATH = PROJECT_ROOT / "sample_data" / "api_orders.json"


class OrderApiError(Exception):
    """Error al leer el archivo de órdenes."""


class OrderApiClient:
    """Cliente de órdenes basado en un archivo JSON local."""

    def __init__(
        self,
        orders_path: Path = DEFAULT_ORDERS_PATH,
        retries: int = 3,
        backoff_seconds: float = 0.2,
    ) -> None:
        self.orders_path = orders_path
        self.retries = retries
        self.backoff_seconds = backoff_seconds

    def fetch_orders(self) -> list[dict[str, Any]]:
        """Lee las órdenes con reintentos ante errores temporales."""
        last_error: Exception | None = None

        for attempt in range(1, self.retries + 1):
            try:
                return self._read_orders_file()
            except Exception as exc:
                last_error = exc
                if attempt == self.retries:
                    break

                wait_seconds = self.backoff_seconds * attempt
                time.sleep(wait_seconds)

        raise OrderApiError(
            f"No fue posible leer órdenes después de {self.retries} intentos."
        ) from last_error

    def _read_orders_file(self) -> list[dict[str, Any]]:
        """Carga y valida la estructura básica del JSON de órdenes."""
        if not self.orders_path.exists():
            raise FileNotFoundError(f"No existe el archivo de órdenes: {self.orders_path}")

        with self.orders_path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, list):
            raise ValueError("El archivo de órdenes debe contener una lista.")

        for idx, order in enumerate(data):
            if not isinstance(order, dict):
                raise ValueError(f"La orden en posición {idx} no es un objeto JSON válido.")

        return data


def main() -> None:
    parser = argparse.ArgumentParser(description="Lee órdenes desde el archivo JSON.")
    parser.add_argument(
        "--orders-path",
        type=Path,
        default=DEFAULT_ORDERS_PATH,
        help="Ruta del archivo api_orders.json.",
    )
    args = parser.parse_args()

    client = OrderApiClient(args.orders_path)
    orders = client.fetch_orders()
    print(f"Órdenes leídas: {len(orders)}")


if __name__ == "__main__":
    main()
