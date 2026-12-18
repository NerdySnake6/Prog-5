FROM ghcr.io/astral-sh/uv:0.11.7 AS uv
FROM python:3.11-slim

COPY --from=uv /uv /bin/uv
WORKDIR /app

COPY code/pyproject.toml code/uv.lock ./
RUN uv sync --locked --no-dev

ENV PATH="/app/.venv/bin:$PATH"
WORKDIR /app/code
COPY code/agent_job.py code/api.py ./
COPY stand/celery-stand.html /app/stand/

RUN useradd --system --create-home appuser
USER appuser

EXPOSE 8081
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8081"]
