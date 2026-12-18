"""Run CI diagnostics as a Celery task."""

import os
import re
from dataclasses import dataclass

from agents import Agent, RunConfig, Runner, function_tool
from celery import Celery


@dataclass(frozen=True, slots=True)
class CIRun:
    """Keep the evidence and sample diagnosis for a CI run."""

    evidence: str
    diagnosis: str


RUNS = {
    1842: CIRun(
        evidence="stage=build; exit_code=137; reason=OOMKilled; limit=2 GiB",
        diagnosis="Сборка остановлена: OOMKilled (лимит 2 ГиБ).",
    ),
    1843: CIRun(
        evidence="stage=test; exit_code=1; test_total failed with AssertionError",
        diagnosis="На шаге test тест test_total завершился с AssertionError.",
    ),
}


@function_tool
def get_ci_run(run_id: int) -> str:
    """Return CI evidence for the given run number."""
    run = RUNS.get(run_id)
    return run.evidence if run else "Запуск не найден."


agent = Agent(
    name="Агент техподдержки CI",
    model="gpt-5.4-mini",
    instructions=(
        "Вызови get_ci_run по номеру запуска. Кратко объясни причину сбоя "
        "по-русски на основе данных инструмента. Если данных нет, сообщи об этом."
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
    if match is None:
        return "Укажите номер CI-запуска в формате #1842."

    run = RUNS.get(int(match.group(1)))
    return run.diagnosis if run else "Запуск не найден."


@app.task(track_started=True)
def diagnose_ci(question: str) -> str:
    """Return a diagnosis from the demo data or the OpenAI agent."""
    mode = os.getenv("CI_AGENT_MODE", "demo")
    if mode == "demo":
        return _demo_diagnosis(question)

    if mode != "openai":
        raise ValueError("CI_AGENT_MODE must be demo or openai.")

    result = Runner.run_sync(
        agent, question, max_turns=4, run_config=RunConfig(tracing_disabled=True)
    )
    return result.final_output
