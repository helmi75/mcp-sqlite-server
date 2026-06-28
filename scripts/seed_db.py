"""Create a small demo e-commerce SQLite database (``demo.db``).

Usage:
    python scripts/seed_db.py

Idempotent: drops and recreates the demo tables on each run. The generated
``demo.db`` is git-ignored — it is meant to be reproducible from this script.
"""
from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "demo.db"

SCHEMA = """
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    country    TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE products (
    id       INTEGER PRIMARY KEY,
    name     TEXT NOT NULL,
    category TEXT NOT NULL,
    price    REAL NOT NULL
);

CREATE TABLE orders (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    ordered_at  TEXT NOT NULL,
    status      TEXT NOT NULL
);

CREATE TABLE order_items (
    id         INTEGER PRIMARY KEY,
    order_id   INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity   INTEGER NOT NULL
);
"""

CUSTOMERS = [
    ("Alice Martin", "France"),
    ("Bob Smith", "United Kingdom"),
    ("Carla Rossi", "Italy"),
    ("Daniel Becker", "Germany"),
    ("Elena Garcia", "Spain"),
    ("Farid Haddad", "France"),
    ("Grace Chen", "United Kingdom"),
    ("Hiro Tanaka", "Germany"),
]

PRODUCTS = [
    ("Mechanical Keyboard", "Peripherals", 89.90),
    ("Wireless Mouse", "Peripherals", 39.50),
    ("27\" Monitor", "Displays", 249.00),
    ("USB-C Hub", "Accessories", 45.00),
    ("Noise-cancelling Headset", "Audio", 179.00),
    ("Webcam 1080p", "Accessories", 59.90),
    ("Laptop Stand", "Accessories", 34.90),
    ("Desk Lamp", "Office", 29.90),
    ("External SSD 1TB", "Storage", 119.00),
    ("Ergonomic Chair", "Office", 320.00),
]

STATUSES = ["paid", "shipped", "delivered", "cancelled"]


def main() -> None:
    random.seed(42)
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(SCHEMA)

        start = date(2024, 1, 1)
        for i, (name, country) in enumerate(CUSTOMERS, start=1):
            created = start + timedelta(days=random.randint(0, 120))
            conn.execute(
                "INSERT INTO customers (id, name, country, created_at) VALUES (?, ?, ?, ?)",
                (i, name, country, created.isoformat()),
            )

        for i, (name, category, price) in enumerate(PRODUCTS, start=1):
            conn.execute(
                "INSERT INTO products (id, name, category, price) VALUES (?, ?, ?, ?)",
                (i, name, category, price),
            )

        order_id = 0
        item_id = 0
        for _ in range(40):
            order_id += 1
            customer_id = random.randint(1, len(CUSTOMERS))
            ordered = start + timedelta(days=random.randint(30, 400))
            status = random.choices(STATUSES, weights=[3, 3, 5, 1])[0]
            conn.execute(
                "INSERT INTO orders (id, customer_id, ordered_at, status) VALUES (?, ?, ?, ?)",
                (order_id, customer_id, ordered.isoformat(), status),
            )
            for _ in range(random.randint(1, 4)):
                item_id += 1
                conn.execute(
                    "INSERT INTO order_items (id, order_id, product_id, quantity) "
                    "VALUES (?, ?, ?, ?)",
                    (item_id, order_id, random.randint(1, len(PRODUCTS)), random.randint(1, 3)),
                )

        conn.commit()
        print(f"Created {DB_PATH} with {len(CUSTOMERS)} customers, "
              f"{len(PRODUCTS)} products, {order_id} orders, {item_id} order items.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
