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


def read_transactions(file_path: str = DEFAULT_CSV) -> list[dict]:
    """Функция чтения и преобразования CSV файла в список словарей"""
    # Внести информацию в readme
    try:
        data = pd.read_csv(file_path, sep=";", encoding="utf-8-sig")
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

        logger.info(f"Успешно прочитан CSV: {file_path}. Строк: {len(data)}")
        return formatted_records

    except FileNotFoundError:
        logger.error(f"Файл не найден: {file_path}")
        return []
    except Exception as e:
        logger.error(f"Ошибка при чтении CSV: {e}")
        return []


def _parse_date(s: str) -> datetime.datetime | None:
    for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S"):
        try:
            return datetime.datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _load_user_settings() -> dict[str, Any]:
    try:
        with open(DEFAULT_SETTINGS, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (FileNotFoundError, json.JSONDecodeError):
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
    """Возвращает API-ключ из .env или None"""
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
            price = float(close_in_data)
        except ValueError, TypeError:
            continue
        list_stock_prices.append({"stock": ticker, "price": price})

    logger.info("Получены цены акций: %s", list_stock_prices)
    return list_stock_prices


def main_view(date: str = "2021-09-15 10:00:00", interval: str = "M") -> str:
    """Функция: принимает на вход строку с датой и второй необязательный параметр — диапазон данных.
    По умолчанию диапазон равен одному месяцу "M" (с начала месяца, на который выпадает дата, по саму дату).
    Возможные значения второго необязательного параметра:
    W — неделя, на которую приходится дата;
    M — месяц, на который приходится дата;
    Y — год, на который приходится дата;
    ALL — все данные до указанной даты.
    Функция возвращает JSON-ответ"""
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

    for row in data:
        row_date_str = row.get("transaction_date")
        if not row_date_str:
            continue

        row_date = _parse_date(row_date_str)
        if row_date is None:
            continue
        if not (start_date <= row_date <= date_obj):
            continue

        amount = row.get("transaction_amount")
        if amount is None or pd.isna(amount):
            continue
        correct_amount = amount.replace(",", ".")
        float_amount = float(correct_amount)
        category = row.get("category")
        if category is None or pd.isna(category):
            continue
        if float_amount < 0:
            positive_amount = abs(round(float_amount))
            total_amount += positive_amount
            categories_sum[category] = categories_sum.get(category, 0) + positive_amount
        else:
            income_amount = round(float_amount)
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
    }
    logger.info("main_view: расходов=%d, доходов=%d, интервал=%s", total_amount, total_income, interval)
    return json.dumps(answer_data, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    print(main_view("2021-12-31 23:59:59", "M"))
