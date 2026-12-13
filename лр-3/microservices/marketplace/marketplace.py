"""Marketplace: веб-приложение на FastAPI, получает рекомендации по gRPC."""

import html
import os
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import grpc
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from recommendations_pb2 import BookCategory, RecommendationRequest
from recommendations_pb2_grpc import RecommendationsStub

RECOMMENDATIONS_HOST = os.getenv("RECOMMENDATIONS_HOST", "localhost")
RECOMMENDATIONS_PORT = os.getenv("RECOMMENDATIONS_PORT", "50051")

CategoryName = Literal["mystery", "science_fiction", "self_help"]
CATEGORIES = {
    "mystery": BookCategory.BOOK_CATEGORY_MYSTERY,
    "science_fiction": BookCategory.BOOK_CATEGORY_SCIENCE_FICTION,
    "self_help": BookCategory.BOOK_CATEGORY_SELF_HELP,
}


class BookOut(BaseModel):
    """Книга в ответе HTTP API."""

    id: int
    title: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Открыть один канал на всё время работы приложения."""
    address = f"{RECOMMENDATIONS_HOST}:{RECOMMENDATIONS_PORT}"
    async with grpc.aio.insecure_channel(address) as channel:
        app.state.recommendations = RecommendationsStub(channel)
        yield


app = FastAPI(title="Marketplace", version="1.0.0", lifespan=lifespan)


async def fetch_recommendations(
    stub: RecommendationsStub,
    user_id: int,
    category: CategoryName,
    max_results: int,
    exclude_ids: list[int] | None = None,
) -> list[BookOut]:
    """Получить книги и перевести ошибки gRPC в HTTP-коды."""
    request = RecommendationRequest(
        user_id=user_id,
        category=CATEGORIES[category],
        max_results=max_results,
        exclude_ids=exclude_ids or [],
    )
    try:
        response = await stub.Recommend(request, timeout=2.0)
    except grpc.aio.AioRpcError as error:
        if error.code() == grpc.StatusCode.INVALID_ARGUMENT:
            raise HTTPException(status_code=400, detail=error.details()) from error
        raise HTTPException(
            status_code=503, detail="Recommendations service is unavailable"
        ) from error
    return [BookOut(id=book.id, title=book.title) for book in response.recommendations]


Int32 = Annotated[int, Query(ge=-(2**31), le=2**31 - 1)]


@app.get("/api/v1/recommendations", tags=["recommendations"])
async def get_recommendations(
    request: Request,
    user_id: Int32,
    category: CategoryName = "mystery",
    max_results: Annotated[int, Query(ge=1, le=10)] = 3,
    exclude_ids: Annotated[list[Int32] | None, Query()] = None,
) -> list[BookOut]:
    """Рекомендации книг выбранной категории."""
    return await fetch_recommendations(
        request.app.state.recommendations, user_id, category, max_results, exclude_ids
    )


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def homepage(request: Request, category: CategoryName = "mystery") -> str:
    """Показать три книги выбранной категории."""
    books = await fetch_recommendations(
        request.app.state.recommendations, user_id=1, category=category, max_results=3
    )
    labels = {
        "mystery": "Детективы",
        "science_fiction": "Фантастика",
        "self_help": "Саморазвитие",
    }
    links = " · ".join(
        f'<a href="/?category={key}">{label}</a>' for key, label in labels.items()
    )
    items = "\n".join(f"      <li>{html.escape(book.title)}</li>" for book in books)
    return f"""<!doctype html>
<html lang="ru">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Online Books For You</title>
    <style>
      body {{ max-width: 40rem; margin: 8vh auto; padding: 0 1rem; background: #faf8ef;
              font: 1.1rem/1.6 system-ui; color: #17352e; }}
      a {{ color: #126455; text-underline-offset: 0.25em; }}
      h1 {{ font: bold 2.5rem Georgia, serif; }}
      ul {{ list-style: none; padding: 0; }}
      li {{ padding: 1rem 0; border-top: 1px solid #c1ccc3; }}
    </style>
  </head>
  <body>
    <nav>{links}</nav>
    <h1>{labels[category]}</h1>
    <ul>
{items}
    </ul>
    <a href="/?category={category}">Обновить подборку</a> · <a href="/docs">Документация API</a>
  </body>
</html>
"""
