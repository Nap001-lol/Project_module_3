import json
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from src import views


@pytest.fixture
def fake_transactions() -> list[dict]:
    return [
        {"transaction_date": "15.12.2021 10:00", "transaction_amount": "-1000,00",
         "category": "Супермаркеты"},
        {"transaction_date": "10.12.2021 10:00", "transaction_amount": "-500,00",
         "category": "Кафе"},
        {"transaction_date": "05.12.2021 10:00", "transaction_amount": "-250000,00",
         "category": "Переводы"},
        {"transaction_date": "01.12.2021 10:00", "transaction_amount": "200000,00",
         "category": "Пополнения"},
    ]


def test_main_view_returns_json(fake_transactions, monkeypatch) -> None:
    monkeypatch.setattr(views, "read_transactions", lambda *a, **k: fake_transactions)
    monkeypatch.setattr(views, "_currency_rates", lambda currencies: [])
    monkeypatch.setattr(views, "_stock_prices", lambda tickers: [])

    raw = views.main_view("2021-12-31 23:59:59", "M")
    data = json.loads(raw)
    assert "expenses" in data and "income" in data
    assert data["expenses"]["total_amount"] == -(1000 + 500 + 250000)
    assert data["income"]["total_amount"] == 200000


def test_main_view_unknown_interval(fake_transactions, monkeypatch) -> None:
    monkeypatch.setattr(views, "read_transactions", lambda *a, **k: fake_transactions)
    with pytest.raises(ValueError):
        views.main_view("2021-12-31 23:59:59", "X")


def test_parse_date_formats() -> None:
    assert views._parse_date("31.12.2021 16:44") is not None
    assert views._parse_date("31.12.2021 16:42:04") is not None
    assert views._parse_date("не дата") is None


def test_currency_rates_filters_currencies(monkeypatch) -> None:
    xml = """<?xml version="1.0" encoding="windows-1251"?>
    <ValCurs>
        <Valute><CharCode>USD</CharCode><Value>83,45</Value></Valute>
        <Valute><CharCode>EUR</CharCode><Value>89,38</Value></Valute>
        <Valute><CharCode>GBP</CharCode><Value>107,19</Value></Valute>
    </ValCurs>"""
    fake_response = MagicMock()
    fake_response.text = xml
    fake_response.raise_for_status = MagicMock()

    with patch("src.views.requests.get", return_value=fake_response):
        rates = views._currency_rates(["USD", "EUR"])
    codes = {r["currency"] for r in rates}
    assert codes == {"USD", "EUR"}


def test_currency_rates_request_error(monkeypatch) -> None:
    with patch("src.views.requests.get", side_effect=views.requests.RequestException("boom")):
        rates = views._currency_rates(["USD"])
    assert rates == []


def test_stock_prices_no_api_key(monkeypatch) -> None:
    monkeypatch.setattr(views, "_get_api_key", lambda: None)
    assert views._stock_prices(["AAPL"]) == []


def test_stock_prices_success(monkeypatch) -> None:
    monkeypatch.setattr(views, "_get_api_key", lambda: "fake_key")
    fake_response = MagicMock()
    fake_response.json.return_value = {"close": "337.5"}
    fake_response.raise_for_status = MagicMock()

    with patch("src.views.requests.get", return_value=fake_response):
        result = views._stock_prices(["AAPL"])
    assert result == [{"stock": "AAPL", "price": 337.5}]
