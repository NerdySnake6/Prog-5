FROM ghcr.io/astral-sh/uv:0.11.7 AS uv

FROM python:3.11-slim

COPY --from=uv /uv /uvx /bin/
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

COPY url_shortener/ ./url_shortener/

EXPOSE 8080
CMD [".venv/bin/uvicorn", "url_shortener.app:app", "--host", "0.0.0.0", "--port", "8080"]
