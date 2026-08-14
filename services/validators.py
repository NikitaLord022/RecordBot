import re


def normalize_phone(raw: str) -> str | None:
    """Очищает телефон, возвращает нормализованный +-формат или None если невалиден."""
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 11 and digits[0] in ("7", "8"):
        return "+7" + digits[1:]
    if len(digits) == 10:
        return "+7" + digits
    if 7 <= len(digits) <= 15:
        return "+" + digits
    return None


def is_valid_name(raw: str) -> bool:
    if not raw:
        return False
    s = raw.strip()
    return 2 <= len(s) <= 60
