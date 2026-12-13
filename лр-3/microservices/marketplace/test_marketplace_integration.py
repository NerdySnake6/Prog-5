"""Проверить HTTP-ответы Marketplace при работающих микросервисах."""

import asyncio
import os

import httpx
import pytest
from marketplace import CATEGORIES, app, lifespan
from recommendations_pb2 import BookCategory

BASE_URL = os.getenv("MARKETPLACE_URL", "http://127.0.0.1:8001")
API = f"{BASE_URL}/api/v1/recommendations"


@pytest.mark.parametrize(
    ("query", "heading"),
    [("", "Детективы"), ("?category=science_fiction", "Фантастика")],
)
def test_homepage_renders_three_books(query, heading):
    """Проверить заголовок и количество книг в двух категориях."""
    response = httpx.get(f"{BASE_URL}/{query}", timeout=5)
    assert response.status_code == 200
    assert f"<h1>{heading}</h1>" in response.text
    assert response.text.count("<li>") == 3


def test_api_returns_recommendations():
    """Проверить передачу категории, лимита и списка исключений."""
    params = {
        "user_id": 1,
        "category": "science_fiction",
        "max_results": 2,
        "exclude_ids": [5, 6],
    }
    response = httpx.get(API, params=params, timeout=5)
    assert response.status_code == 200
    assert sorted(response.json(), key=lambda book: book["id"]) == [
        {"id": 7, "title": "Dune"},
        {"id": 8, "title": "Solaris"},
    ]


@pytest.mark.parametrize(
    "params", [{"max_results": 50}, {"category": "unknown"}, {"exclude_ids": 2**31}]
)
def test_invalid_query(params):
    """Проверить отклонение некорректных параметров до вызова gRPC."""
    response = httpx.get(API, params={"user_id": 1, **params}, timeout=5)
    assert response.status_code == 422


def test_invalid_argument_becomes_bad_request(monkeypatch):
    """Передать пустую категорию в настоящий gRPC-сервис через тестовое приложение."""
    monkeypatch.setitem(CATEGORIES, "mystery", BookCategory.BOOK_CATEGORY_UNSPECIFIED)

    async def request_empty_category():
        transport = httpx.ASGITransport(app=app)
        async with lifespan(app), httpx.AsyncClient(transport=transport) as client:
            return await client.get(API, params={"user_id": 1})

    response = asyncio.run(request_empty_category())
    assert response.status_code == 400
    assert response.json() == {"detail": "category is required"}
