import pytest

from text_to_sql import UnsupportedQuestion, ask


def test_count_customers():
    _, _, rows = ask("How many customers are there?")
    assert rows == [(8,)]


def test_total_revenue():
    _, _, rows = ask("What is the total revenue?")
    assert rows[0][0] > 0


def test_top_products():
    _, _, rows = ask("Top 3 products by revenue")
    assert len(rows) == 3
    assert rows[0][1] >= rows[1][1] >= rows[2][1]


def test_unsupported_question():
    with pytest.raises(UnsupportedQuestion):
        ask("What is the meaning of life?")
