"""Валидация Telegram WebApp initData по алгоритму HMAC-SHA256.

Документация: https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app

Фронт присылает «сырую» строку initData в заголовке:
    Authorization: tma <init_data_raw>

Мы пересчитываем хэш на стороне сервера и сравниваем с переданным.
Доверять можно ТОЛЬКО провалидированному initData; initDataUnsafe с клиента —
лишь для немедленного отображения UI.
"""

import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl

from fastapi import Header, HTTPException, Request, status

logger = logging.getLogger(__name__)

# Сколько секунд initData считается свежей. Telegram обновляет initData при каждом
# открытии Mini App; 24 часа — щедрый запас для одной сессии.
MAX_AUTH_AGE_SECONDS = 24 * 60 * 60


@dataclass(frozen=True)
class TgUser:
    id: int
    first_name: str
    last_name: str
    username: str | None
    language_code: str | None
    is_premium: bool


def _secret_key(bot_token: str) -> bytes:
    return hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()


def validate_init_data(init_data_raw: str, bot_token: str) -> dict:
    """Возвращает распарсенные поля initData при валидном хэше, иначе бросает ValueError."""
    if not init_data_raw:
        raise ValueError("empty initData")

    pairs = dict(parse_qsl(init_data_raw, keep_blank_values=True))
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        raise ValueError("no hash in initData")

    data_check_string = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs.keys()))
    secret = _secret_key(bot_token)
    calculated = hmac.new(secret, data_check_string.encode(), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(calculated, received_hash):
        raise ValueError("hash mismatch")

    auth_date = int(pairs.get("auth_date", "0"))
    if auth_date and (time.time() - auth_date) > MAX_AUTH_AGE_SECONDS:
        raise ValueError("initData expired")

    return pairs


def parse_user(pairs: dict) -> TgUser:
    raw_user = pairs.get("user")
    if not raw_user:
        raise ValueError("no user in initData")
    u = json.loads(raw_user)
    return TgUser(
        id=int(u["id"]),
        first_name=u.get("first_name", ""),
        last_name=u.get("last_name", ""),
        username=u.get("username"),
        language_code=u.get("language_code"),
        is_premium=bool(u.get("is_premium", False)),
    )


async def get_current_user(
    request: Request,
    authorization: str = Header(default=""),
) -> TgUser:
    """FastAPI-зависимость: валидирует initData из заголовка Authorization.

    Ожидаемый формат: ``Authorization: tma <init_data_raw>``.
    """
    bot_token: str = request.app.state.settings.bot_token
    scheme, _, init_data_raw = authorization.partition(" ")
    if scheme.lower() != "tma" or not init_data_raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Ожидается заголовок 'Authorization: tma <initData>'",
        )
    try:
        pairs = validate_init_data(init_data_raw, bot_token)
        return parse_user(pairs)
    except ValueError as e:
        logger.warning("initData validation failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Невалидная подпись initData",
        ) from e
