"""Модуль отчётов.

Содержит:
- ``report_decorator`` — декоратор для функций-отчётов, записывающий результат в JSON-файл.
- ``spending_by_category`` — отчёт «траты по категории» за последние три месяца.
"""

import json
import logging
import os
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Optional

import pandas as pd

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

logger = logging.getLogger(__name__)
if not logger.handlers:
    logger.setLevel(logging.DEBUG)
    _handler = logging.FileHandler(LOG_DIR / "reports.log", mode="w", encoding="utf-8")
    _handler.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
    logger.addHandler(_handler)

DEFAULT_REPORT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reports")
DEFAULT_FILENAME_PREFIX = "report"


def _serialize(result: Any) -> str:
    if isinstance(result, pd.DataFrame):
        records = result.to_dict(orient="records")
        for row in records:
            for key, value in row.items():
                if isinstance(value, pd.Timestamp):
                    row[key] = value.isoformat()
        return json.dumps(records, ensure_ascii=False, indent=2, default=str)
    return json.dumps(result, ensure_ascii=False, indent=2, default=str)


def _write_report(result: Any, filename: Optional[str]) -> None:
    if filename is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{DEFAULT_FILENAME_PREFIX}_{timestamp}.json"
        os.makedirs(DEFAULT_REPORT_DIR, exist_ok=True)
        output_path = os.path.join(DEFAULT_REPORT_DIR, filename)
    else:
        output_path = filename

    try:
        content = _serialize(result)
        with open(output_path, "w", encoding="utf-8") as fh:
            fh.write(content)
        logger.info("Отчёт записан в файл: %s", output_path)
    except (OSError, TypeError, ValueError) as exc:
        logger.error("Не удалось записать отчёт в %s: %s", output_path, exc)


def _build_wrapper(func: Callable[..., Any], filename: Optional[str]) -> Callable[..., Any]:
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        result = func(*args, **kwargs)
        _write_report(result, filename)
        return result

    return wrapper


def report_decorator(filename_or_func: Optional[Any] = None) -> Callable:
    """Декоратор для функций-отчётов.

    * ``@report_decorator`` — имя файла генерируется автоматически
      (``report_YYYYMMDD_HHMMSS.json``) в ``reports/``.
    * ``@report_decorator("my_report.json")`` — пишет по указанному пути
      (относительно cwd или абсолютный).
    """
    if callable(filename_or_func):
        return _build_wrapper(filename_or_func, None)

    filename = filename_or_func if isinstance(filename_or_func, str) else None

    def decorator(func: Callable) -> Callable:
        return _build_wrapper(func, filename)

    return decorator


def _parse_date(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()

    formats = (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%d.%m.%Y %H:%M:%S",
        "%d.%m.%Y %H:%M",
        "%d.%m.%Y",
    )
    for fmt in formats:
        try:
            return datetime.strptime(str(value), fmt)
        except ValueError:
            continue
    raise ValueError(f"Не удалось распарсить дату: {value!r}")


def _parse_transaction_date(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()

    for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(str(value), fmt)
        except ValueError:
            continue
    return None


def _three_months_back(date_obj: datetime) -> datetime:
    year = date_obj.year
    month = date_obj.month - 3
    while month <= 0:
        month += 12
        year -= 1

    next_month = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)
    max_day = (next_month - timedelta(days=1)).day

    return date_obj.replace(year=year, month=month, day=min(date_obj.day, max_day))


@report_decorator
def spending_by_category(
    transactions: pd.DataFrame,
    category: str,
    date: Optional[str] = None,
) -> pd.DataFrame:
    """Возвращает траты по заданной категории за последние три месяца.

    :param transactions: DataFrame с транзакциями.
    :param category: название категории (точное совпадение).
    :param date: опциональная дата окончания периода. Если не передана —
        используется текущая дата.
    :return: DataFrame с тратами (отрицательные суммы) по категории за период
        ``[date - 3 месяца; date]``.
    """
    if transactions is None or transactions.empty:
        logger.warning("spending_by_category: пустой DataFrame на входе")
        return pd.DataFrame()

    end_date = _parse_date(date) if date is not None else datetime.now()
    if date is not None:
        end_date = end_date.replace(hour=23, minute=59, second=59, microsecond=999999)
    start_date = _three_months_back(end_date)

    df = transactions.copy()

    if "transaction_date" in df.columns:
        df["_date"] = df["transaction_date"].apply(_parse_transaction_date)
        df = df[df["_date"].notna()]
        df = df[(df["_date"] >= start_date) & (df["_date"] <= end_date)]

    if "category" in df.columns:
        df = df[df["category"] == category]

    if "transaction_amount" in df.columns:
        df["transaction_amount"] = pd.to_numeric(
            df["transaction_amount"].astype(str).str.replace(",", ".", regex=False),
            errors="coerce",
        )
        df = df[df["transaction_amount"] < 0]

    df = df.drop(columns=["_date"], errors="ignore")

    logger.info(
        "spending_by_category: категория=%r, период=[%s; %s], найдено=%d",
        category,
        start_date,
        end_date,
        len(df),
    )
    return df.reset_index(drop=True)


if __name__ == "__main__":  # pragma: no cover
    sample = pd.DataFrame(
        [
            {
                "transaction_date": "15.10.2021 10:00",
                "category": "Супермаркеты",
                "transaction_amount": "-1000,00",
                "description": "Пятёрочка",
            },
            {
                "transaction_date": "20.09.2021 10:00",
                "category": "Супермаркеты",
                "transaction_amount": "-500,00",
                "description": "Магнит",
            },
            {
                "transaction_date": "01.07.2021 10:00",
                "category": "Супермаркеты",
                "transaction_amount": "-700,00",
                "description": "Лента",
            },
            {
                "transaction_date": "10.10.2021 10:00",
                "category": "Кафе",
                "transaction_amount": "-300,00",
                "description": "Кофе",
            },
        ]
    )
    print(spending_by_category(sample, "Супермаркеты", date="2021-12-31"))
