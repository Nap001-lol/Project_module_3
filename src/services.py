import json
import logging
import re
from pathlib import Path

from src import views

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

logger = logging.getLogger(__name__)
if not logger.handlers:
    logger.setLevel(logging.DEBUG)
    _handler = logging.FileHandler(LOG_DIR / "services.log", mode="w", encoding="utf-8")
    _handler.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
    logger.addHandler(_handler)


def easy_search(json_search: str) -> str:
    """Возвращает JSON со всеми транзакциями, где запрос встречается в описании или категории."""
    if not isinstance(json_search, str) or not json_search:
        logger.info("easy_search: пустой запрос, возвращается []")
        return json.dumps([], ensure_ascii=False, indent=2)

    data = views.read_transactions()
    pattern = re.compile(re.escape(json_search), re.IGNORECASE)
    result = [
        row
        for row in data
        if pattern.search(str(row.get("category") or "")) or pattern.search(str(row.get("description") or ""))
    ]

    logger.info("easy_search: запрос=%r, найдено=%d", json_search, len(result))
    return json.dumps(result, ensure_ascii=False, indent=2)


def search_by_phone(phone: str) -> str:
    """Ищет транзакции по телефону в разных форматах (+7 (900) 000-00-00, 89000000000 и т.п.)."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) < 10:
        return json.dumps([], ensure_ascii=False, indent=2)
    tail = digits[-10:]

    data = views.read_transactions()
    result = []
    for row in data:
        desc_digits = re.sub(r"\D", "", str(row.get("description") or ""))
        if tail in desc_digits:
            result.append(row)

    logger.info("search_by_phone: телефон=%r, найдено=%d", phone, len(result))
    return json.dumps(result, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    print(easy_search("Супермаркеты"))
    print(search_by_phone("+7 (900) 000-00-00"))
