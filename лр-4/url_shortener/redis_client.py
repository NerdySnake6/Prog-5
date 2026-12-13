"""Асинхронный доступ к строковым ключам Redis."""

from redis.asyncio import Redis


class RedisClient:
    """Предоставляет операции, необходимые репозиторию ссылок."""

    def __init__(self, url: str) -> None:
        """Создать Redis-клиент с декодированием строк."""
        self._client: Redis = Redis.from_url(url, decode_responses=True)

    async def get(self, key: str) -> str | None:
        """Вернуть значение ключа или None."""
        return await self._client.get(key)

    async def set_if_absent(self, key: str, value: str) -> bool:
        """Атомарно записать значение, только если ключ свободен."""
        return bool(await self._client.set(key, value, nx=True))

    async def close(self) -> None:
        """Закрыть соединения с Redis."""
        await self._client.aclose()
