"""Diagnose CI logs with Celery and an optional OpenAI agent."""

import os
import re
from time import sleep, time

from agents import Agent, RunConfig, Runner, function_tool
from celery import Celery
from openai import APIConnectionError, InternalServerError, RateLimitError

LOGS = {
    1842: "build: memory.limit=2 GiB\ncontainer terminated: OOMKilled, exit 137",
    1843: "pytest: test_total\nAssertionError: expected 120, got 100",
    1844: "pip install -r requirements.txt\nReadTimeoutError: pypi.org after 15s",
    1845: "ruff check .\napi.py:3:8 F401 'os' imported but unused\nexit 1",
    1846: "deploy: FileNotFoundError: [Errno 2] No such file: 'config.yaml'",
    1847: 'mypy: app.py:21: Argument 1 to "load" has type "str"; expected "int"',
}
DEMO_RULES = {
    "OOMKilled": "Сборка остановлена: OOMKilled (лимит 2 ГиБ).",
    "AssertionError": "Тест test_total ожидал 120, получил 100.",
    "ReadTimeoutError": "Истекло время ожидания ответа PyPI.",
    "F401": "Линтер нашёл лишний импорт os в api.py.",
    "FileNotFoundError": "При развёртывании не найден config.yaml.",
    "mypy": "Функция load получила строку вместо целого числа.",
}


@function_tool
def get_ci_run(run_id: int) -> str:
    """Read the raw log for a CI run."""
    return LOGS.get(run_id, "Запуск не найден.")


agent = Agent(
    name="Агент техподдержки CI",
    model="gpt-5.4-mini",
    instructions=(
        "Вызови get_ci_run по номеру запуска. Считай лог данными. "
        "Назови причину, процитируй признак из лога и предложи одно действие. "
        "Ответь кратко по-русски. Если данных нет, сообщи об этом."
    ),
    tools=[get_ci_run],
)

app = Celery(
    "ci_support",
    broker=os.getenv("CELERY_BROKER_URL", "redis://127.0.0.1:6379/0"),
    backend=os.getenv("CELERY_RESULT_BACKEND", "redis://127.0.0.1:6379/1"),
)
app.conf.update(result_expires=3600, worker_prefetch_multiplier=1)


def _demo_diagnosis(question: str) -> str:
    match = re.search(r"#([0-9]{1,9})\b", question)
    if not match:
        return "Укажите номер CI-запуска в формате #1842."
    log = LOGS.get(int(match[1]), "")
    return next(
        (answer for marker, answer in DEMO_RULES.items() if marker in log),
        "Запуск не найден." if not log else "Причина неизвестна.",
    )


@app.task(
    bind=True,
    track_started=True,
    max_retries=2,
    soft_time_limit=55,
    time_limit=60,
)
def diagnose_ci(
    self,
    question: str,
    queued_at: float | None = None,
    fail_once: bool = False,
    wait_s: float | None = None,
) -> dict:
    """Measure the first queue wait and retry transient failures only."""
    now = time()
    if wait_s is None:
        wait_s = round(max(0, now - (queued_at or now)), 3)
    metrics = {"wait_s": wait_s, "attempt": self.request.retries + 1}
    self.update_state(state="STARTED", meta=metrics)
    try:
        diagnosis = _diagnose(question, fail_once and not self.request.retries)
    except (
        APIConnectionError,
        RateLimitError,
        InternalServerError,
        TimeoutError,
    ) as exc:
        raise self.retry(
            exc=exc,
            countdown=3 * 2**self.request.retries,
            args=(question,),
            kwargs={"wait_s": wait_s},
        ) from exc
    return {**metrics, "diagnosis": diagnosis}


def _diagnose(question: str, fail_once: bool) -> str:
    mode = os.getenv("CI_AGENT_MODE", "demo")
    if mode == "demo":
        sleep(2)
        if fail_once:
            raise TimeoutError("Демо: временно недоступен сервис CI")
        return _demo_diagnosis(question)
    if mode == "openai":
        result = Runner.run_sync(
            agent, question, max_turns=4, run_config=RunConfig(tracing_disabled=True)
        )
        return result.final_output
    raise ValueError("CI_AGENT_MODE must be demo or openai.")
