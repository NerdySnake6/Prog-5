"""Expose the CI queue and its results over HTTP."""

import os
from pathlib import Path
from time import time
from typing import Annotated
from uuid import UUID

from celery import states
from celery.exceptions import OperationalError
from fastapi import FastAPI, HTTPException, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, StringConstraints
from redis.exceptions import RedisError

from agent_job import app as celery_app
from agent_job import diagnose_ci

app = FastAPI(title="Агент разбора CI")
STAND = Path(__file__).resolve().parents[1] / "stand" / "celery-stand.html"


class DiagnosisRequest(BaseModel):
    """Validate a question before publishing it."""

    fail_once: bool = False
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ]


class AcceptedTask(BaseModel):
    """Tell the client where to read the task status."""

    task_id: UUID
    status_url: str


class TaskStatus(BaseModel):
    """Expose the current state and the available diagnosis."""

    task_id: UUID
    state: str
    wait_s: float | None = None
    attempt: int | None = None
    diagnosis: str | None = None


@app.get("/", response_class=FileResponse, include_in_schema=False)
def stand() -> FileResponse:
    """Serve the browser stand with live submission at the local API root."""
    return FileResponse(STAND, media_type="text/html")


@app.post("/tasks", status_code=status.HTTP_202_ACCEPTED)
def submit_task(payload: DiagnosisRequest, response: Response) -> AcceptedTask:
    """Enqueue a diagnosis and return the task identifier immediately."""
    try:
        task = diagnose_ci.delay(payload.question, time(), payload.fail_once)
    except (OperationalError, RedisError) as error:
        raise HTTPException(503, "Очередь временно недоступна.") from error

    task_id = UUID(task.id)
    status_url = f"/tasks/{task_id}"
    response.headers["Location"] = status_url
    return AcceptedTask(task_id=task_id, status_url=status_url)


@app.get("/tasks/{task_id}", response_model_exclude_none=True)
def read_task(task_id: UUID, response: Response) -> TaskStatus:
    """Read the status without waiting for the worker to finish."""
    response.headers["Cache-Control"] = "no-store"
    try:
        result = celery_app.AsyncResult(str(task_id))
        state = result.state
        info = result.info if state in (states.STARTED, states.SUCCESS) else None
    except RedisError as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Хранилище результатов временно недоступно.",
        ) from error

    return TaskStatus(
        task_id=task_id, state=state, **(info if isinstance(info, dict) else {})
    )


@app.get("/config")
def config() -> dict:
    """Expose the configured concurrency and agent mode without secrets."""
    return {
        "slots": int(os.getenv("SLOTS", "2")),
        "mode": os.getenv("CI_AGENT_MODE", "demo"),
    }
