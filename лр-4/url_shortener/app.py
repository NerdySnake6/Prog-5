"""HTTP-маршруты сервиса коротких ссылок."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, HttpUrl

from url_shortener.redis_client import RedisClient
from url_shortener.repository import LinkCapacityError, LinkRepository


class LinkCreate(BaseModel):
    """Исходный абсолютный HTTP- или HTTPS-адрес."""

    url: HttpUrl


class LinkCreated(BaseModel):
    """Ответ после сохранения ссылки."""

    code: str
    short_url: str


class LinkRead(BaseModel):
    """Найденная исходная ссылка."""

    code: str
    url: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Создать общий Redis-клиент на время работы приложения."""
    client = RedisClient(os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    app.state.links = LinkRepository(client)
    app.state.base_url = os.getenv("BASE_URL", "http://localhost:8080").rstrip("/")
    try:
        yield
    finally:
        await client.close()


app = FastAPI(title="URL Shortener", lifespan=lifespan)


@app.post("/links", response_model=LinkCreated, status_code=status.HTTP_201_CREATED)
async def create_link(payload: LinkCreate, request: Request) -> LinkCreated:
    """Сохранить URL и вернуть короткий адрес."""
    try:
        code = await request.app.state.links.create(str(payload.url))
    except LinkCapacityError as error:
        raise HTTPException(
            status_code=503, detail="No available short code"
        ) from error
    return LinkCreated(code=code, short_url=f"{request.app.state.base_url}/{code}")


@app.get("/links/{code}", response_model=LinkRead)
async def read_link(code: str, request: Request) -> LinkRead:
    """Вернуть сохранённый URL без перенаправления."""
    url = await request.app.state.links.get(code)
    if url is None:
        raise HTTPException(status_code=404, detail="Short code not found")
    return LinkRead(code=code, url=url)


@app.get("/{code}", response_class=RedirectResponse, status_code=307)
async def redirect_link(code: str, request: Request) -> RedirectResponse:
    """Перенаправить посетителя на исходный URL."""
    url = await request.app.state.links.get(code)
    if url is None:
        raise HTTPException(status_code=404, detail="Short code not found")
    return RedirectResponse(url=url, status_code=307)
