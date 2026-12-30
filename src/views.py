import datetime
import json
import logging
import os
import xml.etree.ElementTree as Et
from datetime import timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from dotenv import load_dotenv

load_dotenv()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_XLSX = os.path.join(BASE_DIR, "..", "data", "operations.xlsx")
DEFAULT_CSV = os.path.join(BASE_DIR, "..", "data", "operations.csv")
DEFAULT_SETTINGS = os.path.join(BASE_DIR, "..", "data", "user_settings.json")

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

logger = logging.getLogger(__name__)
if not logger.handlers:
    logger.setLevel(logging.DEBUG)
    _handler = logging.FileHandler(LOG_DIR / "views.log", mode="w", encoding="utf-8")
    _handler.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
    logger.addHandler(_handler)


def _read_raw_data(file_path: str) -> pd.DataFrame:
    """Читает xlsx; если не вышло — пробует csv (фолбэк для битого/отсутствующего xlsx)."""
    if file_path.lower().endswith((".xlsx", ".xls")):
        try:
            return pd.read_excel(file_path)
        except Exception as e:
            logger.warning("Не удалось прочитать Excel %s: %s. Пробую CSV.", file_path, e)
            fallback = DEFAULT_CSV if file_path != DEFAULT_CSV else file_path
            return pd.read_csv(fallback, sep=";", encoding="utf-8-sig")

    return pd.read_csv(file_path, sep=";", encoding="utf-8-sig")


def read_transactions(file_path: str = DEFAULT_XLSX) -> list[dict]:
    """Читает транзакции из xlsx (или csv как фолбэк) и возвращает список словарей."""
    try:
        data = _read_raw_data(file_path)
        records = data.to_dict(orient="records")
        formatted_records = []

        for row in records:
            formatted_row = {
                "transaction_date": row.get("Дата операции"),
                "payment_date": row.get("Дата платежа"),
                "card_number": row.get("Номер карты"),
                "status": row.get("Статус"),
                "transaction_amount": row.get("Сумма операции"),
                "transaction_currency": row.get("Валюта операции"),
                "payment_amount": row.get("Сумма платежа"),
                "payment_currency": row.get("Валюта платежа"),
                "cashback": row.get("Кэшбэк"),
                "category": row.get("Категория"),
                "MCC": row.get("MCC"),
                "description": row.get("Описание"),
                "bonuses": row.get("Бонусы (включая кэшбэк)"),
                "special_offer": row.get("Округление на инвесткопилку"),
                "rounding_amount": row.get("Сумма операции с округлением"),
            }
            formatted_records.append(formatted_row)

        logger.info("Успешно прочитано: %s. Строк: %d", file_path, len(data))
        return formatted_records

    except FileNotFoundError:
        logger.error("Файл не найден: %s", file_path)
        return []
    except Exception as e:
        logger.error("Ошибка при чтении данных: %s", e)
        return []


def _parse_date(s: str) -> datetime.datetime | None:
    if isinstance(s, datetime.datetime):
        return s
    if isinstance(s, pd.Timestamp):
        return s.to_pydatetime()
    for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.datetime.strptime(str(s), fmt)
        except ValueError:
            continue
    return None


def _load_user_settings() -> dict[str, Any]:
    try:
        with open(DEFAULT_SETTINGS, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except FileNotFoundError, json.JSONDecodeError:
        logger.warning("user_settings.json не найден/битый, используются значения по умолчанию")
    return {"user_currencies": ["USD", "EUR"], "user_stocks": ["AAPL", "MSFT"]}


def _currency_rates(currencies: list[str]) -> list[dict]:
    """Возвращает курсы валют из списка с сайта ЦБ РФ."""
    url = "https://www.cbr.ru/scripts/XML_daily.asp"
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
    except requests.RequestException as e:
        logger.error("Ошибка запроса к ЦБ РФ: %s", e)
        return []

    try:
        root = Et.fromstring(response.text)
    except Et.ParseError as e:
        logger.error("Не удалось разобрать XML ЦБ РФ: %s", e)
        return []

    currencies_set = set(currencies)
    rates: dict[str, float] = {}
    for valute in root:
        char_code = valute.findtext("CharCode")
        if char_code is None or char_code not in currencies_set:
            continue
        value = valute.findtext("Value")
        if value:
            rates[char_code] = round(float(value.replace(",", ".")), 2)

    result = [{"currency": code, "rate": rate} for code, rate in rates.items()]
    logger.info("Получены курсы валют: %s", result)
    return result


def _get_api_key() -> str | None:
    return os.getenv("API_KEY")


def _stock_prices(tickers: list[str]) -> list[dict]:
    """Возвращает цены акций по списку тикеров через Twelve Data."""
    url = "https://api.twelvedata.com/quote"
    api_key = _get_api_key()
    if api_key is None:
        logger.error("API_KEY не найден в .env")
        return []

    list_stock_prices = []
    for ticker in tickers:
        payload = {"symbol": ticker, "apikey": api_key}
        try:
            response = requests.get(url, params=payload, timeout=10)
            response.raise_for_status()
        except requests.RequestException as e:
            logger.warning("Ошибка запроса цены %s: %s", ticker, e)
            continue

        try:
            data = response.json()
        except ValueError:
            logger.error("Ответ не JSON для %s", ticker)
            continue
        if data.get("status") == "error":
            logger.warning("API вернул ошибку для %s: %s", ticker, data.get("message"))
            continue

        close_in_data = data.get("close")
        if close_in_data is None:
            continue

        try:
            price = float(str(close_in_data).replace(",", "."))
        except ValueError, TypeError:
            continue
        list_stock_prices.append({"stock": ticker, "price": price})

    logger.info("Получены цены акций: %s", list_stock_prices)
    return list_stock_prices


def _to_float(value: Any) -> float:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return 0.0
    return float(str(value).replace(",", "."))


def main_view(date: str = "2021-09-15 10:00:00", interval: str = "M") -> str:
    """JSON-ответ страницы «События»: расходы, поступления, курсы, акции,
    5 транзакций по убыванию amount, топ-3 категорий по кешбэку."""
    data = read_transactions()
    date_obj = datetime.datetime.strptime(date, "%Y-%m-%d %H:%M:%S")

    interval = interval.upper()
    if interval == "M":
        start_date = date_obj.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    elif interval == "W":
        monday = date_obj - timedelta(days=date_obj.weekday())
        start_date = monday.replace(hour=0, minute=0, second=0, microsecond=0)
    elif interval == "Y":
        start_date = date_obj.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    elif interval == "ALL":
        start_date = datetime.datetime(1900, 1, 1)
    else:
        raise ValueError(f"Неизвестный интервал: {interval}")

    total_amount = 0
    categories_sum: dict[str, int] = {}
    total_income = 0
    income_sum: dict[str, int] = {}
    cashback_sum: dict[str, float] = {}
    period_transactions: list[dict] = []

    for row in data:
        row_date_str = row.get("transaction_date")
        if not isinstance(row_date_str, str):
            continue
        row_date = _parse_date(row_date_str)
        if row_date is None:
            continue
        if not (start_date <= row_date <= date_obj):
            continue

        amount = _to_float(row.get("transaction_amount"))
        category = row.get("category")
        if category is None or (isinstance(category, float) and pd.isna(category)):
            continue

        period_transactions.append(
            {
                "date": row_date.strftime("%d.%m.%Y"),
                "amount": round(amount),
                "category": category,
                "description": row.get("description", ""),
            }
        )

        cb = _to_float(row.get("cashback"))
        if cb > 0:
            cashback_sum[category] = cashback_sum.get(category, 0.0) + cb

        if amount < 0:
            positive_amount = abs(round(amount))
            total_amount += positive_amount
            categories_sum[category] = categories_sum.get(category, 0) + positive_amount
        else:
            income_amount = round(amount)
            total_income += income_amount
            income_sum[category] = income_sum.get(category, 0) + income_amount

    sorted_categories_sum = sorted(categories_sum.items(), key=lambda item: item[1], reverse=True)
    sorted_list: list[dict[str, Any]] = [{"category": key, "amount": amount} for key, amount in sorted_categories_sum]

    sorted_income_sum = sorted(income_sum.items(), key=lambda item: item[1], reverse=True)
    sorted_income_list = [{"category": key, "amount": amount} for key, amount in sorted_income_sum]

    transfers_list = []
    main_categories = []
    for item in sorted_list:
        if item["category"] in ["Переводы", "Наличные"]:
            transfers_list.append(item)
        else:
            main_categories.append(item)

    if len(main_categories) > 7:
        top_7 = main_categories[:7]
        rest_categories = main_categories[7:]
        total_rest = sum(int(item["amount"]) for item in rest_categories)
        top_7.append({"category": "Остальное", "amount": total_rest})
    else:
        top_7 = main_categories

    # 5 транзакций по убыванию amount
    top_5 = sorted(period_transactions, key=lambda x: x["amount"], reverse=True)[:5]

    # Топ-3 категории по кешбэку
    top_cashback = [
        {"category": cat, "cashback": round(val, 2)}
        for cat, val in sorted(cashback_sum.items(), key=lambda x: x[1], reverse=True)[:3]
    ]

    settings = _load_user_settings()

    answer_data = {
        "expenses": {
            "total_amount": total_amount * -1,
            "main": top_7,
            "transfers_and_cash": transfers_list,
        },
        "income": {"total_amount": total_income, "main": sorted_income_list},
        "currency_rates": _currency_rates(settings.get("user_currencies", [])),
        "stock_prices": _stock_prices(settings.get("user_stocks", [])),
        "transactions": top_5,
        "cashback": top_cashback,
    }
    logger.info("main_view: расходов=%d, доходов=%d, интервал=%s", total_amount, total_income, interval)
    return json.dumps(answer_data, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    print(main_view("2021-12-31 23:59:59", "M"))
