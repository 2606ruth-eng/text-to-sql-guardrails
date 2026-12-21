"""Natural-language question -> SQL.

Two generators behind one interface:

* :class:`RuleBasedGenerator` - deterministic, no API key, covers the
  common analytics question shapes over the sample schema.
* :class:`LLMGenerator` - optional; sends the schema and question to an
  OpenAI-compatible endpoint using a key from the environment. Its
  output still has to pass the same guardrails before running.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request

COUNTRIES = ["Israel", "USA", "UK", "Germany", "Japan"]
CATEGORIES = ["electronics", "stationery", "home"]
STATUSES = ["completed", "pending", "cancelled"]


class UnsupportedQuestion(ValueError):
    """Raised when the rule-based engine cannot map a question to SQL."""


def _find(text: str, options: list[str]) -> str | None:
    for option in options:
        if option.lower() in text:
            return option
    return None


def _number(text: str, default: int) -> int:
    match = re.search(r"\b(\d+)\b", text)
    return int(match.group(1)) if match else default


class RuleBasedGenerator:
    """Map common analytics questions to SQL with explicit rules."""

    def generate(self, question: str) -> str:
        q = question.lower().strip().rstrip("?")
        country = _find(q, COUNTRIES)
        category = _find(q, CATEGORIES)
        status = _find(q, STATUSES)

        if "how many customers" in q and country:
            return f"SELECT COUNT(*) AS customers FROM customers WHERE country = '{country}'"
        if "how many customers" in q and "segment" in q:
            return "SELECT segment, COUNT(*) AS customers FROM customers GROUP BY segment ORDER BY customers DESC"
        if "how many customers" in q:
            return "SELECT COUNT(*) AS customers FROM customers"
        if "customers by country" in q or "customers per country" in q:
            return "SELECT country, COUNT(*) AS customers FROM customers GROUP BY country ORDER BY customers DESC"
        if "business customers" in q:
            return "SELECT name, country FROM customers WHERE segment = 'business' ORDER BY name"
        if "how many orders" in q and status:
            return f"SELECT COUNT(*) AS orders FROM orders WHERE status = '{status}'"
        if "how many orders" in q:
            return "SELECT COUNT(*) AS orders FROM orders"
        if "orders by status" in q or "orders per status" in q:
            return "SELECT status, COUNT(*) AS orders FROM orders GROUP BY status ORDER BY orders DESC"
        if "total revenue" in q and "month" in q:
            return (
                "SELECT substr(ordered_at, 1, 7) AS month, ROUND(SUM(total), 2) AS revenue "
                "FROM orders WHERE status = 'completed' GROUP BY month ORDER BY month"
            )
        if "total revenue" in q and country:
            return (
                "SELECT ROUND(SUM(o.total), 2) AS revenue FROM orders o "
                f"JOIN customers c ON c.id = o.customer_id WHERE o.status = 'completed' AND c.country = '{country}'"
            )
        if "total revenue" in q:
            return "SELECT ROUND(SUM(total), 2) AS revenue FROM orders WHERE status = 'completed'"
        if "average order" in q:
            return "SELECT ROUND(AVG(total), 2) AS avg_order_value FROM orders WHERE status = 'completed'"
        if "largest order" in q or "biggest order" in q:
            return "SELECT id, customer_id, total FROM orders ORDER BY total DESC LIMIT 1"
        if "top" in q and "product" in q and "revenue" in q:
            n = _number(q, 3)
            return (
                "SELECT p.name, ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue "
                "FROM order_items oi JOIN products p ON p.id = oi.product_id "
                f"GROUP BY p.name ORDER BY revenue DESC LIMIT {n}"
            )
        if "top" in q and "customer" in q:
            n = _number(q, 3)
            return (
                "SELECT c.name, ROUND(SUM(o.total), 2) AS spent FROM orders o "
                "JOIN customers c ON c.id = o.customer_id WHERE o.status = 'completed' "
                f"GROUP BY c.name ORDER BY spent DESC LIMIT {n}"
            )
        if "best selling" in q or "most sold" in q:
            return (
                "SELECT p.name, SUM(oi.quantity) AS units FROM order_items oi "
                "JOIN products p ON p.id = oi.product_id GROUP BY p.name ORDER BY units DESC LIMIT 1"
            )
        if "low stock" in q or "running low" in q:
            threshold = _number(q, 20)
            return f"SELECT name, stock FROM products WHERE stock < {threshold} ORDER BY stock"
        if "products" in q and category and "how many" in q:
            return f"SELECT COUNT(*) AS products FROM products WHERE category = '{category}'"
        if "products" in q and category:
            return f"SELECT name, price FROM products WHERE category = '{category}' ORDER BY price DESC"
        if "most expensive product" in q:
            return "SELECT name, price FROM products ORDER BY price DESC LIMIT 1"
        if "cheapest product" in q:
            return "SELECT name, price FROM products ORDER BY price LIMIT 1"
        if "average product price" in q and category:
            return f"SELECT ROUND(AVG(price), 2) AS avg_price FROM products WHERE category = '{category}'"
        if "average product price" in q:
            return "SELECT ROUND(AVG(price), 2) AS avg_price FROM products"
        if "revenue by category" in q:
            return (
                "SELECT p.category, ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue "
                "FROM order_items oi JOIN products p ON p.id = oi.product_id "
                "GROUP BY p.category ORDER BY revenue DESC"
            )
        if "orders" in q and country:
            return (
                "SELECT o.id, o.status, o.total FROM orders o "
                f"JOIN customers c ON c.id = o.customer_id WHERE c.country = '{country}' ORDER BY o.id"
            )
        if "pending orders" in q:
            return "SELECT id, customer_id, total FROM orders WHERE status = 'pending' ORDER BY id"
        raise UnsupportedQuestion(f"cannot map question to SQL: {question!r}")


SCHEMA_PROMPT = """Tables:
customers(id, name, country, segment, created_at)
products(id, name, category, price, stock)
orders(id, customer_id, status, ordered_at, total)
order_items(id, order_id, product_id, quantity, unit_price)
Write one read-only SQLite SELECT query answering the question. SQL only."""


class LLMGenerator:
    """Optional LLM-backed generator (OpenAI-compatible chat API).

    Requires ``TEXT_TO_SQL_API_KEY`` in the environment. The returned
    SQL is untrusted and must pass :mod:`text_to_sql.guardrails`.
    """

    def __init__(self, model: str = "gpt-4o-mini") -> None:
        self.model = model
        self.api_key = os.environ.get("TEXT_TO_SQL_API_KEY")
        self.base_url = os.environ.get(
            "TEXT_TO_SQL_BASE_URL", "https://api.openai.com/v1"
        )

    def generate(self, question: str) -> str:
        if not self.api_key:
            raise RuntimeError("TEXT_TO_SQL_API_KEY is not set")
        payload = json.dumps(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": SCHEMA_PROMPT},
                    {"role": "user", "content": question},
                ],
                "temperature": 0,
            }
        ).encode()
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
        sql = data["choices"][0]["message"]["content"].strip()
        return re.sub(r"^```(?:sql)?|```$", "", sql, flags=re.MULTILINE).strip()
