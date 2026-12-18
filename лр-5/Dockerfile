FROM ghcr.io/astral-sh/uv:0.11.7 AS uv
FROM python:3.11-slim

COPY --from=uv /uv /bin/uv
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

COPY agent_job.py api.py celery-stand.html ./

RUN useradd --system --create-home appuser
USER appuser

EXPOSE 8081
CMD [".venv/bin/uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8081"]
