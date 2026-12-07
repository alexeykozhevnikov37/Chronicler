import pytest

from chronicler.calendar import Span
from chronicler.state import load_state
from chronicler.runner import Stopped
from chronicler.step import StepError, run_step
from tests.fakes import (FakeClient, fail_first, fail_in_tick, quiet_all, quiet_with, response,
                         scripted_agent)
from tests.test_tick import app  # noqa: F401  (fixture)


def test_retry_once_then_step_completes(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": fail_first(quiet_with())}))
    r = run_step(app, Span(years=10))
    assert r.failure is None and any("economy call failed (refusal); retried" in n for n in r.ticks[0].notes)


def test_second_tick_fails_step_ends_early(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": fail_in_tick(2, quiet_with())}))
    r = run_step(app, Span(years=40))
    assert len(r.ticks) == 1 and r.failure.startswith("Economy failed (refusal); 120-01-01 to 140-01-01")
    assert app.repo.head() == app.repo.head(f"P-{r.prompt:04d}")
    assert load_state(app.main_world).date == "120-01-01" and app.repo.call_branches() == []


def test_first_tick_fails_prompt_abandoned(app):
    head, live = app.repo.head(), app.repo.live_prompts()
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": lambda f, kw: [response(stop="refusal")]}))
    with pytest.raises(StepError, match="Continuity failed"):
        run_step(app, Span(years=10))
    assert app.repo.head() == head and app.repo.live_prompts() == live
    assert not app.repo._m("status", "--porcelain").strip()
    assert app.repo.call_branches() == []


def test_stop_before_tick(app):
    app.client = FakeClient(scripted_agent(quiet_all()))
    app.stop.set()
    with pytest.raises(Stopped):
        run_step(app, Span(years=40))
    assert app.repo.call_branches() == []
