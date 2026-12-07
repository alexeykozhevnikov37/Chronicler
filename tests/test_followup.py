from chronicler.calendar import Period, Span, WorldDate
from chronicler.inbox import load_inbox
from chronicler.textio import dump_yaml, load_yaml
from chronicler.step import run_step
from chronicler.tick import TickState
from tests.fakes import (FakeClient, brief_of, is_first_turn, quiet_all, quiet_with, role_of,
                         scripted_agent)
from tests.test_tick import _app, app  # noqa: F401  (fixtures)


def test_urgent_request_served_same_tick(app):  # noqa: F811
    app.client = FakeClient(scripted_agent({**quiet_all(), "conflict": quiet_with(
        events=[{"id": "evt-T1-con-1", "date": "105-01-01", "summary": "Velm is conquered.",
                 "caused_by": [], "affects": ["velm"], "importance": 5}],
        inbox_out=[{"to": "factions", "kind": "effect", "about": ["velm"], "when": "105-01-01",
                    "urgent": True, "text": "Velm is now ruled by Karth.", "source": "evt-T1-con-1"}])}))
    run_step(app, Span(years=10))
    firsts = [c for c in app.client.calls if is_first_turn(c) and role_of(c) == "factions"]
    assert len(firsts) == 2 and "Apply the urgent request req-T1-1" in firsts[1]["messages"][0]["content"]
    assert brief_of(firsts[1])["inbox"][0]["id"] == "req-T1-1"


def test_followups_capped_one_per_agent_and_call_name_source(app):  # noqa: F811
    out = [{"to": r, "kind": "effect", "about": [], "when": "105-01-01", "urgent": True, "text": f"to {r} {n}"}
           for r in ("environment", "population", "economy", "factions") for n in (1, 2)]
    app.client = FakeClient(scripted_agent({**quiet_all(), "conflict": quiet_with(inbox_out=out)}))
    rec = run_step(app, Span(years=1)).ticks[0]
    served = [c.role for c in rec.calls if c.mode == "revision"]
    assert len(served) == 3 and len(set(served)) == 3       # sources are call names: importance 0, still served


def test_followup_requests_are_ordinary(app):  # noqa: F811
    urgent = [{"to": "population", "kind": "effect", "about": [], "when": "105-01-01",
               "urgent": True, "text": "Feed the city."}]
    first = quiet_with()
    revised = quiet_with(inbox_out=urgent)

    def factions(files, kwargs):
        return (revised if brief_of(kwargs).get("mode") == "tick" and brief_of(kwargs).get("revision")
                else first)(files, kwargs)

    conflict = quiet_with(inbox_out=[{"to": "factions", "kind": "effect", "about": [], "when": "105-01-01",
                                      "urgent": True, "text": "Raise the walls."}])
    app.client = FakeClient(scripted_agent({**quiet_all(), "conflict": conflict, "factions": factions}))
    rec = run_step(app, Span(years=1)).ticks[0]
    assert [c.role for c in rec.calls if c.mode == "revision"] == ["factions"]
    filed = load_inbox(app.main_world).pending_for("population")
    assert filed and all(not i.urgent for i in filed)


def test_tick_state_round_trip():
    ts = TickState(3, "T3", Period(WorldDate(100, 1, 1), WorldDate(105, 1, 1)), False, [{"id": "D-1"}],
                   ["environment", "economy"], [{"id": "evt-T3-env-1"}], ["environment"], 2, ["karth"],
                   "economy", [], [], None, [{"name": "T3-1-environment", "merged": []}], calls=[], agents_done=True, spent=5)
    d = load_yaml(dump_yaml(ts.to_dict()))
    assert TickState.from_dict(d) == ts


def test_ran_has_each_role_once_after_followup(app):  # noqa: F811
    from chronicler.calendar import Calendar, parse_date
    from chronicler.tick import make_ctx, run_agents, run_followups, start_tick
    from chronicler.textio import read_text
    app.client = FakeClient(scripted_agent({**quiet_all(), "conflict": quiet_with(
        inbox_out=[{"to": "factions", "kind": "effect", "about": [], "when": "105-01-01",
                    "urgent": True, "text": "Raise the walls."}])}))
    cal = Calendar.from_world(load_yaml(read_text(app.main_world / "world.yaml")))
    ts = start_tick(app, cal, Period(parse_date("100-01-01"), parse_date("105-01-01")), [])
    ctx = make_ctx(app, cal, ts)
    run_agents(app, cal, ts, ctx)
    run_followups(app, cal, ts, ctx)
    assert any(d["mode"] == "revision" for d in ts.done)
    assert len(ts.ran) == len(set(ts.ran)) and ts.ran == ctx.ran
