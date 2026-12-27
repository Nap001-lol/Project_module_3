import json
import os
from datetime import datetime

import pandas as pd
import pytest

from src import reports


@pytest.fixture
def sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"transaction_date": "15.10.2021 10:00", "category": "Супермаркеты",
             "transaction_amount": "-1000,00", "description": "Пятёрочка"},
            {"transaction_date": "20.09.2021 10:00", "category": "Супермаркеты",
             "transaction_amount": "-500,00", "description": "Магнит"},
            {"transaction_date": "01.07.2021 10:00", "category": "Супермаркеты",
             "transaction_amount": "-700,00", "description": "Лента"},
            {"transaction_date": "10.10.2021 10:00", "category": "Кафе",
             "transaction_amount": "-300,00", "description": "Кофе"},
        ]
    )


def test_spending_by_category_empty_df() -> None:
    result = reports.spending_by_category(pd.DataFrame(), "Супермаркеты")
    assert result.empty


def test_spending_by_category_no_matches(sample_df: pd.DataFrame, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(reports, "DEFAULT_REPORT_DIR", str(tmp_path))
    result = reports.spending_by_category(sample_df, "Несуществующая", date="2021-12-31")
    assert result.empty


def test_report_decorator_creates_file(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(reports, "DEFAULT_REPORT_DIR", str(tmp_path))

    @reports.report_decorator
    def my_report() -> dict:
        return {"hello": "world"}

    my_report()
    files = list(tmp_path.glob("report_*.json"))
    assert len(files) == 1
    content = json.loads(files[0].read_text(encoding="utf-8"))
    assert content == {"hello": "world"}


def test_report_decorator_with_filename(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    @reports.report_decorator("custom_report.json")
    def my_report() -> dict:
        return {"a": 1}

    my_report()
    custom = tmp_path / "custom_report.json"
    assert custom.exists()
    assert json.loads(custom.read_text(encoding="utf-8")) == {"a": 1}


def test_three_months_back_handles_month_end() -> None:
    # 31.05.2021 - 3 месяца → 28.02.2021
    dt = datetime(2021, 5, 31)
    result = reports._three_months_back(dt)
    assert result == datetime(2021, 2, 28)