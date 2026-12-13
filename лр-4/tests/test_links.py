"""Интеграционные тесты коротких ссылок с отдельным Redis на порту 6380."""

import hashlib

import pytest
import redis
from fastapi.testclient import TestClient
from url_shortener.app import app

TEST_REDIS_URL = "redis://127.0.0.1:6380/15"


@pytest.fixture
def client(monkeypatch):
    """Очистить только выделенную базу тестового контейнера."""
    monkeypatch.setenv("REDIS_URL", TEST_REDIS_URL)
    monkeypatch.setenv("BASE_URL", "http://localhost:8080")
    store = redis.Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    try:
        store.flushdb()
        with TestClient(app, follow_redirects=False) as test_client:
            yield test_client, store
    finally:
        store.close()


def test_create_and_find(client):
    """Создать ссылку и найти исходный URL по коду."""
    http, store = client
    created = http.post("/links", json={"url": "https://example.org/"})
    assert created.status_code == 201
    code = hashlib.sha256(b"https://example.org/").hexdigest()[:6]
    assert created.json() == {
        "code": code,
        "short_url": f"http://localhost:8080/{code}",
    }
    assert http.get(f"/links/{code}").json() == {
        "code": code,
        "url": "https://example.org/",
    }
    assert store.get(f"link:{code}") == "https://example.org/"


def test_redirect(client):
    """Проверить точный URL и временный код перенаправления."""
    http, _ = client
    code = http.post("/links", json={"url": "https://example.com/path"}).json()["code"]
    response = http.get(f"/{code}")
    assert response.status_code == 307
    assert response.headers["location"] == "https://example.com/path"


@pytest.mark.parametrize("payload", [{}, {"url": "example"}])
def test_invalid_url(client, payload):
    """Отклонить отсутствующий или относительный адрес."""
    http, _ = client
    assert http.post("/links", json=payload).status_code == 422


@pytest.mark.parametrize("path", ["/links/missing", "/missing"])
def test_unknown_code(client, path):
    """Вернуть 404 для обоих маршрутов чтения."""
    http, _ = client
    assert http.get(path).status_code == 404


def test_repeat_url(client):
    """Повторно выдать тот же код без новой записи."""
    http, store = client
    first = http.post("/links", json={"url": "https://example.org/"})
    second = http.post("/links", json={"url": "https://example.org/"})
    assert first.json() == second.json()
    assert len(store.keys("link:*")) == 1


def test_collision(client):
    """Записать другой URL под базовым кодом без перезаписи."""
    http, store = client
    url = "https://example.org/"
    code = hashlib.sha256(url.encode()).hexdigest()[:6]
    store.set(f"link:{code}", "https://occupied.example/")
    created = http.post("/links", json={"url": url})
    assert created.status_code == 201
    assert created.json()["code"] == f"{code}-1"
    assert http.get(f"/links/{code}-1").json()["url"] == url
    assert store.get(f"link:{code}") == "https://occupied.example/"


def test_collision_with_existing_suffix(client):
    """Повторно использовать код ссылки после коллизии."""
    http, store = client
    url = "https://example.org/"
    code = hashlib.sha256(url.encode()).hexdigest()[:6]
    store.set(f"link:{code}", "https://occupied.example/")
    first = http.post("/links", json={"url": url})
    second = http.post("/links", json={"url": url})
    assert first.json() == second.json()
    assert len(store.keys("link:*")) == 2


def test_collision_limit_returns_503(client):
    """Вернуть 503, когда исчерпаны все допустимые варианты кода."""
    http, store = client
    url = "https://example.org/"
    code = hashlib.sha256(url.encode()).hexdigest()[:6]
    store.set(f"link:{code}", "https://first.example/")
    store.set(f"link:{code}-1", "https://second.example/")
    app.state.links._max_attempts = 2
    try:
        response = http.post("/links", json={"url": url})
    finally:
        app.state.links._max_attempts = 100
    assert response.status_code == 503
    assert store.get(f"link:{code}") == "https://first.example/"
    assert store.get(f"link:{code}-1") == "https://second.example/"
