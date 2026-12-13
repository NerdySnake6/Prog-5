"""Правила создания и поиска коротких ссылок."""

import hashlib

from url_shortener.redis_client import RedisClient


class LinkCapacityError(Exception):
    """Все разрешённые варианты короткого кода заняты."""


class LinkRepository:
    """Хранит URL под ключами вида link:{code}."""

    def __init__(self, redis_client: RedisClient, max_attempts: int = 100) -> None:
        """Запомнить клиент и предельное число вариантов кода."""
        self._redis = redis_client
        self._max_attempts = max_attempts

    async def create(self, url: str) -> str:
        """Вернуть существующий код или сохранить URL с новым кодом."""
        base_code = hashlib.sha256(url.encode("utf-8")).hexdigest()[:6]
        for attempt in range(self._max_attempts):
            code = base_code if attempt == 0 else f"{base_code}-{attempt}"
            key = f"link:{code}"
            if await self._redis.set_if_absent(key, url):
                return code
            if await self._redis.get(key) == url:
                return code
        raise LinkCapacityError("No available short code")

    async def get(self, code: str) -> str | None:
        """Найти исходный URL по короткому коду."""
        return await self._redis.get(f"link:{code}")
