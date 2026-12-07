from dataclasses import replace

import pytest

from chronicler.calendar import Span
from chronicler.config import DEFAULT_MODELS, AppConfig
from chronicler.entity import dump_entity, load_entity
from chronicler.inbox import load_inbox
from chronicler.record import read_recent
from chronicler.roles import DOMAIN_ROLES, ROLES
from chronicler.call import TickFailed
from chronicler.state import load_state
from chronicler.textio import dump_yaml, load_yaml, read_text, write_text
from chronicler.tick import App, StepError, run_step
from tests.conftest import _ent
from tests.fakes import (FakeClient, brief_of, first_user_text, is_first_turn, quiet_all,
                         quiet_with, response, role_of, scripted_agent)


def _app(repo, tmp_path, magic="low"):
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    for r in ROLES:
        (prompts / f"{r.capitalize()}-system-prompt.md").write_text(f"ROLE={r}\n", encoding="utf-8")
    cfg = AppConfig(repo=repo.main, agent=repo.agent, world="testia", prompts_dir=prompts,
                    models=dict(DEFAULT_MODELS))
    app = App(cfg, repo, None)
    if magic != "low":
        wy = app.main_world / "world.yaml"
        data = load_yaml(read_text(wy))
        data["magic"] = magic
        write_text(wy, dump_yaml(data))
        _publish(app)
    return app


def _publish(app):
    repo = app.repo
    repo.commit_main("test: change the world")
    n = repo.next_prompt()
    repo.tag_prompt(n)
    repo.push_prompt(n)


@pytest.fixture
def app(repo, tmp_path):
    return _app(repo, tmp_path)


@pytest.fixture
def app_no_magic(repo, tmp_path):
    return _app(repo, tmp_path, magic="none")


def add_war_entity(app):
    write_text(app.main_world / "conflicts" / "great-war.md", _ent(
        "great-war", "Great War", "war", "lowlands", "A war.", [], [{"what": "fighting", "since": "99-01-01"}]))
    _publish(app)


def _edit(app, rel, fn):
    p = app.main_world / rel
    e = load_entity(p, rel)
    fn(e)
    write_text(p, dump_entity(e))


def end_entity(app, id_):
    def f(e):
        e.status, e.fate, e.ongoing = "ended", "fell", []
    _edit(app, f"factions/{id_}.md", f)
    _publish(app)


def link(app, a, b):
    _edit(app, f"factions/{a}.md", lambda e: e.links.append({"to": b, "rel": "rival", "since": "99-01-01"}))
    _publish(app)


def test_one_step_one_tick(app):
    app.client = FakeClient(scripted_agent(quiet_all()))
    r = run_step(app, Span(years=10))
    roles = [role_of(c) for c in app.client.calls if is_first_turn(c)]
    assert roles == [*DOMAIN_ROLES, "continuity"]
    assert r.prompt == 2 and app.repo.live_prompts()[-1] == 2 and r.date == "110-01-01"
    st = load_state(app.main_world)
    assert st.date == "110-01-01" and st.counters["tick"] == 2
    assert read_recent(app.main_world, 2, 1)[0]["tick"] == 1
    subjects = app.repo._m("log", "--format=%s").splitlines()
    assert "[testia] T1 110-01-01 | start" in subjects
    assert subjects[0] == "[testia] T1 110-01-01 | end of tick"


def _no_calls(app):
    """Tick-boundary and start-phase tests need no agent calls."""
    app.cfg = replace(app.cfg, limits=replace(app.cfg.limits, calls_per_tick=0))


def test_span_split_and_war(app):
    _no_calls(app)
    app.client = FakeClient(scripted_agent(quiet_all()))
    assert len(run_step(app, Span(years=30)).ticks) == 2
    add_war_entity(app)
    assert [str(t.period.end) for t in run_step(app, Span(years=10)).ticks] == ["135-01-01", "140-01-01"]


def test_magic_none_skips_arcana(app_no_magic):
    app_no_magic.client = FakeClient(scripted_agent(quiet_all()))
    run_step(app_no_magic, Span(years=1))
    assert "arcana" not in [role_of(c) for c in app_no_magic.client.calls]


def test_upstream_reaches_later_agent(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "environment": quiet_with(events=[
        {"id": "evt-T1-env-1", "date": "103-01-01", "summary": "The river Karth floods.",
         "caused_by": [], "affects": ["karth"], "importance": 5}])}))
    run_step(app, Span(years=10))
    assert "evt-T1-env-1" in first_user_text(app.client, "factions")


def test_request_and_due_cross_ticks(app):
    app.cfg = replace(app.cfg, limits=replace(app.cfg.limits, tick_years=5))

    def tick_one(brief):
        return brief["period"]["to"] == "105-01-01"

    def conflict(files, kw):
        if tick_one(brief_of(kw)):
            return quiet_with(inbox_out=[{"to": "factions", "kind": "effect", "about": ["karth"],
                                          "when": "103-01-01", "urgent": False, "text": "Raise levies."}])(files, kw)
        return quiet_with()(files, kw)

    def economy(files, kw):
        if tick_one(brief_of(kw)):
            return quiet_with(schedule=[{"date": "106-01-01", "about": ["karth"], "what": "Harvest tally."}])(files, kw)
        return quiet_with()(files, kw)

    def factions(files, kw):
        if tick_one(brief_of(kw)):
            return quiet_with()(files, kw)
        return quiet_with(inbox_done=[{"id": "req-T1-1", "result": "done", "note": ""}])(files, kw)

    app.client = FakeClient(scripted_agent({**quiet_all(), "conflict": conflict, "economy": economy,
                                            "factions": factions}))
    run_step(app, Span(years=10))
    assert "req-T1-1" in first_user_text(app.client, "factions", tick=2)
    assert "kind: due" in first_user_text(app.client, "economy", tick=2)
    assert load_inbox(app.main_world).pending_for("factions") == []


def test_unlink_not_duplicated(app):
    _no_calls(app)
    end_entity(app, "velm")
    link(app, "karth", "velm")
    app.client = FakeClient(scripted_agent(quiet_all()))
    run_step(app, Span(years=10))
    run_step(app, Span(years=10))
    items = [i for i in load_inbox(app.main_world).items if i.kind == "unlink"]
    assert len(items) == 1 and items[0].about == ["karth", "velm"]


def test_ceiling_and_refusals(app):
    app.cfg = replace(app.cfg, limits=replace(app.cfg.limits, calls_per_tick=3))
    app.client = FakeClient(scripted_agent(quiet_all()))
    rec = run_step(app, Span(years=1)).ticks[0]
    assert [c.role for c in rec.calls] == [*DOMAIN_ROLES[:2], "continuity"]
    assert rec.notes == ["call ceiling of 3 reached; agents from population on did not run"]
    head = app.repo.head()
    with pytest.raises(StepError):
        run_step(app, Span(years=101))
    with pytest.raises(StepError):
        run_step(app, Span())
    assert app.repo.head() == head


def test_missing_time_scale_limits_is_a_step_error(app):
    wy = app.main_world / "world.yaml"
    data = load_yaml(read_text(wy))
    data.pop("time_scale_limits", None)
    write_text(wy, dump_yaml(data))
    _publish(app)
    head = app.repo.head()
    with pytest.raises(StepError, match="time_scale_limits.min or time_scale_limits.max"):
        run_step(app, Span(years=1))
    assert app.repo.head() == head


def test_call_failure_propagates(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": lambda f, kw: [response(stop="refusal")]}))
    with pytest.raises(TickFailed):
        run_step(app, Span(years=1))
    assert app.repo.guard().abandoned is not None


def test_end_tick_ended_ids_are_sorted(app):
    from chronicler.calendar import Calendar, Period, parse_date
    from chronicler.tick import end_tick, make_ctx, start_tick
    _no_calls(app)
    cal = Calendar.from_world(load_yaml(read_text(app.main_world / "world.yaml")))
    ts = start_tick(app, cal, Period(parse_date("100-01-01"), parse_date("105-01-01")), [])
    assert "karth" in ts.start_active and "velm" in ts.start_active
    ts.start_active = ["velm", "karth"]
    end_entity(app, "velm")
    end_entity(app, "karth")
    rec = end_tick(app, cal, ts, make_ctx(app, cal, ts))
    assert rec.ended == ["karth", "velm"]
