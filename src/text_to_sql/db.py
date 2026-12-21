"""Deterministic sample e-commerce database (SQLite, in memory)."""

from __future__ import annotations

import sqlite3
import time

SCHEMA = """
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    country TEXT NOT NULL,
    segment TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price REAL NOT NULL,
    stock INTEGER NOT NULL
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    status TEXT NOT NULL,
    ordered_at TEXT NOT NULL,
    total REAL NOT NULL
);
CREATE TABLE order_items (
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL,
    unit_price REAL NOT NULL
);
"""

CUSTOMERS = [
    (1, "Ada Levi", "Israel", "consumer", "2025-01-05"),
    (2, "Ben Cohen", "Israel", "business", "2025-01-12"),
    (3, "Clara Smith", "USA", "consumer", "2025-02-03"),
    (4, "David Kim", "USA", "business", "2025-02-20"),
    (5, "Emma Brown", "UK", "consumer", "2025-03-01"),
    (6, "Felix Wagner", "Germany", "business", "2025-03-15"),
    (7, "Galit Ron", "Israel", "consumer", "2025-04-02"),
    (8, "Hana Sato", "Japan", "consumer", "2025-04-18"),
]

PRODUCTS = [
    (1, "Wireless Mouse", "electronics", 29.99, 140),
    (2, "Mechanical Keyboard", "electronics", 89.50, 65),
    (3, "Notebook A5", "stationery", 6.25, 500),
    (4, "Ballpoint Pen", "stationery", 1.90, 1200),
    (5, "Desk Lamp", "home", 42.00, 8),
    (6, "Water Bottle", "home", 14.75, 230),
    (7, "USB-C Hub", "electronics", 54.99, 42),
    (8, "Sticky Notes", "stationery", 3.40, 15),
]

ORDERS = [
    (1, 1, "completed", "2025-05-02", 119.48),
    (2, 2, "completed", "2025-05-03", 895.00),
    (3, 3, "completed", "2025-05-10", 36.24),
    (4, 4, "pending", "2025-05-11", 164.97),
    (5, 5, "completed", "2025-06-01", 56.75),
    (6, 6, "cancelled", "2025-06-04", 89.50),
    (7, 7, "completed", "2025-06-15", 71.24),
    (8, 8, "completed", "2025-06-20", 29.99),
    (9, 1, "completed", "2025-07-01", 42.00),
    (10, 2, "pending", "2025-07-05", 179.00),
    (11, 3, "completed", "2025-07-09", 14.75),
    (12, 7, "completed", "2025-07-14", 95.74),
]

ORDER_ITEMS = [
    (1, 1, 2, 1, 89.50), (2, 1, 1, 1, 29.99),
    (3, 2, 2, 10, 89.50),
    (4, 3, 3, 4, 6.25), (5, 3, 4, 6, 1.90),
    (6, 4, 7, 3, 54.99),
    (7, 5, 5, 1, 42.00), (8, 5, 6, 1, 14.75),
    (9, 6, 2, 1, 89.50),
    (10, 7, 6, 2, 14.75), (11, 7, 5, 1, 42.00),
    (12, 8, 1, 1, 29.99),
    (13, 9, 5, 1, 42.00),
    (14, 10, 2, 2, 89.50),
    (15, 11, 6, 1, 14.75),
    (16, 12, 7, 1, 54.99), (17, 12, 5, 1, 42.00),
]


def build_db() -> sqlite3.Connection:
    """Create the sample database in memory and return the connection."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA)
    conn.executemany("INSERT INTO customers VALUES (?,?,?,?,?)", CUSTOMERS)
    conn.executemany("INSERT INTO products VALUES (?,?,?,?,?)", PRODUCTS)
    conn.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", ORDERS)
    conn.executemany("INSERT INTO order_items VALUES (?,?,?,?,?)", ORDER_ITEMS)
    conn.commit()
    return conn


def run_query(conn: sqlite3.Connection, sql: str, *, timeout_s: float = 2.0):
    """Execute ``sql`` with a hard wall-clock timeout.

    SQLite calls the progress handler periodically; returning non-zero
    aborts the query, which is how the timeout is enforced.
    """
    deadline = time.monotonic() + timeout_s

    def _check() -> int:
        return 1 if time.monotonic() > deadline else 0

    conn.set_progress_handler(_check, 1000)
    try:
        cursor = conn.execute(sql)
        columns = [d[0] for d in cursor.description]
        return columns, cursor.fetchall()
    finally:
        conn.set_progress_handler(None, 0)
