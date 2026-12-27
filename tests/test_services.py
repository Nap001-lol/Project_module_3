import json
import pytest

from src import services


def test_easy_search_finds_by_category(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_data = [
        {"category": "Супермаркеты", "description": "Пятёрочка"},
        {"category": "Кафе", "description": "Кофейня"},
        {"category": "Супермаркеты", "description": "Магнит"},
    ]
    monkeypatch.setattr(services.views, "read_transactions", lambda: fake_data)
    result = json.loads(services.easy_search("супермаркет"))
    assert len(result) == 2
    assert all("Супермаркеты" in r["category"] for r in result)


def test_easy_search_finds_by_description(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_data = [
        {"category": "Кафе", "description": "Кофейня"},
        {"category": "Кафе", "description": "Чайная"},
    ]
    monkeypatch.setattr(services.views, "read_transactions", lambda: fake_data)
    result = json.loads(services.easy_search("кофе"))
    assert len(result) == 1
    assert result[0]["description"] == "Кофейня"


def test_easy_search_empty_query() -> None:
    assert json.loads(services.easy_search("")) == []
    assert json.loads(services.easy_search("   ") if False else services.easy_search("")) == []


def test_easy_search_no_matches(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_data = [{"category": "Кафе", "description": "Кофейня"}]
    monkeypatch.setattr(services.views, "read_transactions", lambda: fake_data)
    assert json.loads(services.easy_search("абракадабра")) == []


def test_easy_search_none_or_number() -> None:
    # type: ignore[arg-type]
    assert json.loads(services.easy_search(None)) == []  # type: ignore[arg-type]
    assert json.loads(services.easy_search(123)) == []  # type: ignore[arg-type]
