# Банковские транзакции — аналитика и отчёты

Проект для анализа банковских транзакций: загрузка данных из CSV,
формирование JSON-ответов для веб-страниц, простой поиск по описанию/категории
и отчёты (в том числе «траты по категории» за последние три месяца).

## Содержание

- [Структура проекта](#структура-проекта)
- [Установка](#установка)
- [Настройка окружения](#настройка-окружения)
- [Модули и функции](#модули-и-функции)
  - [views.py — веб-страницы / события](#viewspy--веб-страницы--события)
  - [services.py — сервисы / простой поиск](#servicespy--сервисы--простой-поиск)
  - [reports.py — отчёты](#reportspy--отчёты)
- [Запуск](#запуск)
- [Тесты](#тесты)
- [Логирование](#логирование)


## Установка

python -m venv .venv
source .venv/bin/activate # Linux/macOS

.venv\Scripts\activate # Windows
pip install -r requirements.txt

requirements.txt (минимальный набор):

pandas
requests
python-dotenv
python-dateutil
pytest
mypy
flake8
isort


## Настройка окружения

Файл .env в корне проекта:

API_KEY=ваш_ключ_twelve_data

Ключ берётся на twelvedata.com (бесплатный тариф — 800 запросов/день).

Файл data/user_settings.json — какие валюты и акции показывать:

{
"user_currencies": ["USD", "EUR"],
"user_stocks": ["AAPL", "AMZN", "GOOGL", "MSFT", "TSLA"]
}

Если файл отсутствует или битый — используются значения по умолчанию (USD, EUR; AAPL, MSFT).

## Модули и функции

views.py — веб-страницы / события

Отвечает за формирование JSON-ответа для страницы «События».

read_transactions(file_path: str = DEFAULT_CSV) -> list[dict]

Читает CSV (sep=";", encoding="utf-8-sig") и возвращает список словарей с переименованными ключами (transaction_date, category, transaction_amount, description, …). При ошибке чтения возвращает [] и пишет в лог.

main_view(date: str = "2021-09-15 10:00:00", interval: str = "M") -> str

Главная функция страницы «События». Принимает строку с датой и опциональный диапазон:

interval "M" — с начала месяца, на который выпадает дата, по саму дату (по умолчанию)
interval "W" — неделя, на которую приходится дата
interval "Y" — год, на который приходится дата
interval "ALL" — все данные до указанной даты

Возвращает JSON-строку:

{
"expenses": {
"total_amount": -128376,
"main": [
{"category": "ЖКХ", "amount": 14216},
...
{"category": "Остальное", "amount": 11903}
],
"transfers_and_cash": [
{"category": "Переводы", "amount": 69986}
]
},
"income": {
"total_amount": 235396,
"main": [
{"category": "Пополнения", "amount": 182546},
...
]
},
"currency_rates": [
{"currency": "USD", "rate": 83.45},
{"currency": "EUR", "rate": 89.38}
],
"stock_prices": [
{"stock": "AAPL", "price": 337.515},
{"stock": "MSFT", "price": 448.1}
]
}

Расходы: общая сумма (отрицательная), топ-7 категорий по убыванию + «Остальное» (сумма остальных), отдельно «Переводы» и «Наличные».
Поступления: общая сумма, категории по убыванию.
Курсы валют: из ЦБ РФ (https://www.cbr.ru/scripts/XML_daily.asp), фильтруются по user_currencies.
Цены акций: из Twelve Data (https://api.twelvedata.com/quote), фильтруются по user_stocks.

Вспомогательные функции

_parse_date(s: str) -> datetime | None — парсит дату в форматах DD.MM.YYYY HH:MM и DD.MM.YYYY HH:MM:SS.
_load_user_settings() -> dict[str, Any] — читает user_settings.json, при ошибке возвращает дефолт.
_currency_rates(currencies: list[str]) -> list[dict] — курсы валют с ЦБ РФ.
_stock_prices(tickers: list[str]) -> list[dict] — цены акций через Twelve Data.
_get_api_key() -> str | None — читает API_KEY из .env.

services.py — сервисы / простой поиск

easy_search(json_search: str) -> str

Принимает строку поиска и возвращает JSON-ответ со всеми транзакциями, у которых запрос встречается в description или category (без учёта регистра, с re.escape от спецсимволов).

Пустой запрос → "[]".
Реализация использует list comprehension (элемент функционального стиля).
Пример:

from src.services import easy_search
print(easy_search("Супермаркеты"))

reports.py — отчёты

report_decorator

Декоратор для функций-отчётов. Записывает результат функции в JSON-файл.

Два режима:

@report_decorator
def my_report():
return {"a": 1}

→ reports/report_YYYYMMDD_HHMMSS.json
@report_decorator("my_report.json")
def my_report():
return {"a": 1}

→ my_report.json (относительно cwd или абсолютный путь)
Без параметра: имя генерируется (report_YYYYMMDD_HHMMSS.json), файл кладётся в reports/.
С параметром: пишется по указанному пути.
DataFrame сериализуется в список словарей, pd.Timestamp → ISO-строка.
Ошибки записи логируются, но не ломают основной сценарий.

spending_by_category(transactions: pd.DataFrame, category: str, date: Optional[str] = None) -> pd.DataFrame

Возвращает траты по заданной категории за последние три месяца от переданной даты. Если date не передана — берётся текущая дата.

Период: [date - 3 месяца; date], дата включается полностью (до 23:59:59).
Категория — точное совпадение.
Оставляются только отрицательные суммы (траты).
Декорирована @report_decorator — результат сохраняется в JSON-файл.

Пример:

import pandas as pd
from src.views import read_transactions
from src.reports import spending_by_category

df = pd.DataFrame(read_transactions())
result = spending_by_category(df, "Супермаркеты", date="2021-12-31")
print(result)

Запуск

python -m src.views
python -m src.services
python -m src.reports

Или из Python:

from src.views import main_view
from src.services import easy_search
from src.reports import spending_by_category

print(main_view("2021-12-31 23:59:59", "M"))
print(easy_search("Перевод"))

Тесты

pytest -v

Тесты лежат в tests/:

test_views.py — main_view (разные интервалы, ошибки), _parse_date, _currency_rates (мок requests), _stock_prices (мок requests, без ключа).
test_services.py — easy_search: поиск по категории, по описанию, пустой запрос, нет совпадений, None/число.
test_reports.py — spending_by_category: фильтр по категории и периоду, пустой DataFrame, нет совпадений; декоратор: файл создаётся (без параметра и с именем), _three_months_back (конец месяца).

Проверка типов и стиля:

mypy src/
flake8 src/ tests/
isort --check-only src/ tests/

Логирование

Каждый модуль пишет в свой файл в logs/:

logs/views.log
logs/services.log
logs/reports.log

Формат: %(asctime)s - %(name)s - %(levelname)s - %(message)s. Папка logs/ создаётся автоматически при импорте модулей.

## Что нового в этом модуле

- **Веб-страницы / события** (`views.py`): `main_view` — JSON-ответ с расходами,
  поступлениями, курсами валют, ценами акций, топ-5 транзакций и топ-3 категорий по кешбэку.
- **Сервисы** (`services.py`): `easy_search` — поиск по описанию/категории;
  `search_by_phone` — поиск по телефону в разных форматах.
- **Отчёты** (`reports.py`): `report_decorator` — декоратор, пишущий результат в JSON;
  `spending_by_category` — траты по категории за 3 месяца.
- **Точка входа** (`main.py`): связывает все три модуля на данных из `operations.xlsx`.
- **Логирование**: каждый модуль пишет в `logs/<module>.log`.
- **Тесты**: `pytest` в `tests/`.


## Форматы данных

### `data/operations.xlsx` (или `.csv` как фолбэк)

Ожидаемые колонки:
`Дата операции`, `Дата платежа`, `Номер карты`, `Статус`, `Сумма операции`,
`Валюта операции`, `Сумма платежа`, `Валюта платежа`, `Кэшбэк`, `Категория`,
`MCC`, `Описание`, `Бонусы (включая кэшбэк)`, `Округление на инвесткопилку`,
`Сумма операции с округлением`.

Даты — в формате `DD.MM.YYYY HH:MM` или `DD.MM.YYYY HH:MM:SS`.
Суммы — строки с запятой (`"-160,89"`) или числа.

### `data/user_settings.json`

```json
{
  "user_currencies": ["USD", "EUR"],
  "user_stocks": ["AAPL", "AMZN", "GOOGL", "MSFT", "TSLA"]
}


## Запуск

Основная точка входа:

```bash
python -m src.main