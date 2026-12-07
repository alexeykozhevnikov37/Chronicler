from dataclasses import replace

import pytest

from chronicler.calendar import Calendar, Span, parse_date
from chronicler.decree import (Decree, decree_cap_lines, mandatory_item, validate_decree)
from chronicler.state import load_state
from chronicler.step import Refused, StepError, run_intervention
from chronicler.tick import _world_yaml
from tests.fakes import (FakeClient, brief_of, continuity_with, first_brief, is_first_turn, quiet_all,
                         quiet_with, response, role_of, scripted_agent)
from tests.test_tick import app  # noqa: F401  (fixture)

ok_confirm = lambda v: True  # noqa: E731
no_pick = lambda lines: None  # noqa: E731


def test_timed_decree_first_tick_only(app):
    app.client = FakeClient(scripted_agent(quiet_all()))
    d = Decree("Karth bans the export of grain.", "timed", "130-01-01", ["karth"], [])
    r = run_intervention(app, Span(years=40), d, confirm=ok_confirm, pick_replacement=no_pick)
    tick1 = [brief_of(c) for c in app.client.calls if is_first_turn(c) and role_of(c) != "continuity"][:7]
    assert all(b["mandatory"][0]["id"] == "D-1" and b["mandatory"][0]["kind"] == "timed" for b in tick1)
    assert first_brief(app.client, "factions", tick=2)["mandatory"] == []
    pf = [brief_of(c) for c in app.client.calls
          if role_of(c) == "continuity" and brief_of(c)["mode"] == "preflight"][0]
    assert pf["about"] == [{"id": "karth", "status": "active"}] and pf["kind"] == "timed"
    assert len(r.ticks) == 2 and load_state(app.main_world).counters["decree"] == 2


def test_declined_and_unconfirmed(app):
    head = app.repo.head()
    for status, conf in (("declined", ok_confirm), ("needs_confirmation", lambda v: False)):
        app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": continuity_with(
            preflight={"status": status, "conflicts": ["magic"]})}))
        r = run_intervention(app, Span(years=1), Decree("Dragons rise.", "instant", None, [], []),
                             confirm=conf, pick_replacement=no_pick)
        assert isinstance(r, Refused) and app.repo.head() == head
        assert [role_of(c) for c in app.client.calls] == ["continuity"]
    assert load_state(app.main_world).counters["decree"] == 1


def test_confirmed_conflict_and_decree_cap(app):
    app.cfg = replace(app.cfg, limits=replace(app.cfg.limits, canon_decrees=1))
    picked = []
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": continuity_with(
        preflight={"status": "needs_confirmation", "conflicts": ["c-1", "magic"]})}))
    run_intervention(app, Span(years=1), Decree("Tithes end.", "permanent", None, ["karth"], []),
                     confirm=ok_confirm,
                     pick_replacement=lambda lines: picked.append([l.id for l in lines]) or "d-1")
    assert picked == [["d-1"]]
    assert first_brief(app.client, "economy")["mandatory"][0]["replaces"] == ["c-1", "d-1"]


def test_cap_without_pick_refuses(app):
    app.cfg = replace(app.cfg, limits=replace(app.cfg.limits, canon_decrees=1))
    head = app.repo.head()
    app.client = FakeClient(scripted_agent(quiet_all()))
    r = run_intervention(app, Span(years=1), Decree("Tithes end.", "permanent", None, [], []),
                         confirm=ok_confirm, pick_replacement=no_pick)
    assert r == Refused("no decree chosen to replace") and app.repo.head() == head


def test_cap_pick_must_be_an_offered_line(app):
    app.cfg = replace(app.cfg, limits=replace(app.cfg.limits, canon_decrees=1))
    head = app.repo.head()
    app.client = FakeClient(scripted_agent(quiet_all()))
    r = run_intervention(app, Span(years=1), Decree("Tithes end.", "permanent", None, [], []),
                         confirm=ok_confirm, pick_replacement=lambda lines: "not-a-decree")
    assert r == Refused("no decree chosen to replace") and app.repo.head() == head


def test_zero_time_decree(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "factions": quiet_with(events=[
        {"id": "evt-P2-fac-1", "date": "100-01-01", "summary": "Velm swears fealty.", "caused_by": [],
         "affects": ["velm"], "importance": 4}])}))
    r = run_intervention(app, Span(), Decree("Velm swears fealty to Karth.", "instant", None, ["velm"],
                                             ["factions"]),
                         confirm=ok_confirm, pick_replacement=no_pick)
    assert [role_of(c) for c in app.client.calls if is_first_turn(c)] == ["continuity", "factions", "continuity"]
    assert brief_of([c for c in app.client.calls if role_of(c) == "factions"][0])["period"] is None
    assert (app.main_world / "ticks/P-0002-decree.md").exists()
    assert load_state(app.main_world).date == "100-01-01" and app.repo.live_prompts()[-1] == r.prompt == 2
    assert load_state(app.main_world).counters["tick"] == 1
    assert "end of pass" in app.repo._m("log", "-3", "--format=%s")


def test_zero_time_failure_resets(app):
    head = app.repo.head()
    app.client = FakeClient(scripted_agent({**quiet_all(), "factions": lambda f, kw: [response(stop="refusal")]}))
    with pytest.raises(StepError, match="Factions failed"):
        run_intervention(app, Span(), Decree("Velm swears.", "instant", None, ["velm"], ["factions"]),
                         confirm=ok_confirm, pick_replacement=no_pick)
    assert app.repo.head() == head and app.repo.live_prompts() == [1]


def test_validate_decree_and_helpers(app):
    wy = _world_yaml(app.main_world)
    cal, today = Calendar.from_world(wy), parse_date("100-01-01")
    v = lambda d, m=False: validate_decree(d, cal, today, m)  # noqa: E731
    assert v(Decree("x", "timed", "130-01-01", [], ["factions"])) == []
    assert v(Decree("x", "timed", None, [], []))
    assert v(Decree("x", "timed", "100-01-01", [], []))
    assert v(Decree("x", "timed", "130-13-01", [], []))
    assert v(Decree("x", "instant", "130-01-01", [], []))
    assert v(Decree("x", "bogus", None, [], []))
    assert v(Decree(" ", "instant", None, [], []))
    assert v(Decree("x", "instant", None, [], ["continuity"]))
    assert v(Decree("x", "instant", None, [], ["arcana"]), True) and not v(Decree("x", "instant", None, [], ["arcana"]))
    assert decree_cap_lines(app.main_world, app.cfg.limits) == []
    assert [l.id for l in decree_cap_lines(app.main_world, replace(app.cfg.limits, canon_decrees=1))] == ["d-1"]
    assert mandatory_item("D-1", "instant", "t", ["a"]) == {
        "id": "D-1", "kind": "instant", "text": "t", "about": ["a"], "until": None,
        "boundary": None, "replaces": []}


def test_zero_time_needs_owners(app):
    wy = _world_yaml(app.main_world)
    cal, today = Calendar.from_world(wy), parse_date("100-01-01")
    assert validate_decree(Decree("x", "instant", None, [], []), cal, today, False, True)
    assert not validate_decree(Decree("x", "instant", None, [], ["factions"]), cal, today, False, True)
    head = app.repo.head()
    app.client = FakeClient(scripted_agent(quiet_all()))
    with pytest.raises(StepError, match="needs owners"):
        run_intervention(app, Span(), Decree("x", "instant", None, [], []),
                         confirm=ok_confirm, pick_replacement=no_pick)
    assert app.client.calls == [] and app.repo.head() == head


def test_preflight_failure_raises_step_error(app):
    head = app.repo.head()
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": lambda f, kw: [response(stop="refusal")]}))
    with pytest.raises(StepError, match="Continuity failed"):
        run_intervention(app, Span(years=1), Decree("x", "instant", None, [], []),
                         confirm=ok_confirm, pick_replacement=no_pick)
    assert app.repo.head() == head and load_state(app.main_world).counters["decree"] == 1


def test_zero_time_audit_sees_mandatory_item(app):
    app.client = FakeClient(scripted_agent(quiet_all()))
    run_intervention(app, Span(), Decree("Velm swears fealty.", "instant", None, ["velm"], ["factions"]),
                     confirm=ok_confirm, pick_replacement=no_pick)
    audit = first_brief(app.client, "continuity", tick=2)
    assert audit["mode"] == "audit"
    assert [(m["id"], m["text"], m["kind"]) for m in audit["mandatory"]] == [
        ("D-1", "Velm swears fealty.", "instant")]
