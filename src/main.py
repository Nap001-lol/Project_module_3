import logging
from pathlib import Path

import pandas as pd

from src import reports, services, views

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

logger = logging.getLogger(__name__)
if not logger.handlers:
    logger.setLevel(logging.DEBUG)
    _handler = logging.FileHandler(LOG_DIR / "main.log", mode="w", encoding="utf-8")
    _handler.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
    logger.addHandler(_handler)


def main() -> None:
    """Точка входа: читает данные из xlsx (или csv-фолбэк) и вызывает все три модуля."""
    transactions_list = views.read_transactions()
    df = pd.DataFrame(transactions_list)

    print("=== Страница «События» (main_view) ===")
    print(views.main_view("2021-12-31 23:59:59", "M"))

    print("\n=== Простой поиск (easy_search) ===")
    print(services.easy_search("Перевод"))

    print("\n=== Поиск по телефону (search_by_phone) ===")
    print(services.search_by_phone("+7 (900) 000-00-00"))

    print("\n=== Траты по категории (spending_by_category) ===")
    result = reports.spending_by_category(df, "Супермаркеты", "2021-12-31")
    print(result)

    logger.info("main: все модули выполнены, транзакций=%d", len(transactions_list))


if __name__ == "__main__":
    main()
