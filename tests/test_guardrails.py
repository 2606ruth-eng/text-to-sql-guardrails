import pytest

from text_to_sql.guardrails import GuardrailError, validate


def test_select_passes_and_gets_limit():
    result = validate("SELECT name FROM customers")
    assert result.sql.endswith("LIMIT 100")
    assert result.tables == ("customers",)


def test_existing_limit_kept():
    assert validate("SELECT name FROM customers LIMIT 5").limit == 5


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM customers",
        "UPDATE customers SET name = 'x'",
        "DROP TABLE customers",
        "INSERT INTO customers VALUES (1)",
        "SELECT * FROM customers; DROP TABLE customers",
        "SELECT * FROM secrets",
        "SELECT * FROM customers UNION SELECT * FROM orders",
        "SELECT * FROM customers LIMIT 99999",
        "",
        "PRAGMA table_info(customers)",
    ],
)
def test_dangerous_sql_rejected(sql):
    with pytest.raises(GuardrailError):
        validate(sql)


def test_join_of_allowed_tables():
    result = validate(
        "SELECT c.name FROM orders o JOIN customers c ON c.id = o.customer_id"
    )
    assert set(result.tables) == {"orders", "customers"}
