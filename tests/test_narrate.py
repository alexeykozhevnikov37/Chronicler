from types import SimpleNamespace

import pytest

from chronicler import narrate
from chronicler.calendar import Period, Span, parse_date
from chronicler.decree import Answer
from chronicler.narrate import boundary_check, chronicle_text, end_of_tick, wire
from chronicler.state import load_state
from chronicler.step import answer_inquiry, run_step
from chronicler.textio import load_yaml, read_text
from tests.fakes import (FakeClient, chron_defaults, chron_json, payload_of, quiet_all, quiet_with,
                         raise_once, scripted_agent)

EVT_ECO = {"id": "evt-T1-eco-1", "date": "103-01-01", "summary": "The grain fails.",
           "caused_by": [], "affects": ["karth"], "importance": 2}


def trip_on(role, boundary, question):
    """Reports one trip, only for the report whose log is `role`."""
    def script(kw):
        trips = [{"question": question, "boundary": boundary}] if payload_of(kw)["report"]["log"] == role else []
        return [chron_json({"trips": trips})]
    return script


def test_boundary_trip_pauses(app):
    wire(app)
    app.client = FakeClient(scripted_agent({**quiet_all(), "population": quiet_with(log="population"),
        **chron_defaults(), "chronicler:boundary": trip_on("population", "b-1", "Who holds the passes?")}))
    r = run_step(app, Span(years=10))
    assert r.paused["inquiry"]["agent"] == "population" and r.paused["inquiry"]["boundary"] == "b-1"


def test_no_boundaries_no_call(app):
    (app.main_world / "canon" / "general.md").write_text(
        "# General canon\n\n## World\n\n## Boundaries\n\n## Decrees\n", encoding="utf-8")
    app.client = FakeClient([])    # any call would fail
    assert boundary_check(app, SimpleNamespace(report={"events": []})) == []
    assert app.client.calls == []


def test_end_of_tick_state(app):
    wire(app)
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "economy": quiet_with(events=[EVT_ECO]),
        "chronicler:end_of_tick": lambda kw: [chron_json({"digest": "A calm decade.", "open_threads": "Grain.",
            "texture": ["evt-T1-eco-1"], "used_texture": [], "ongoing_shown": []})]}))
    run_step(app, Span(years=10))
    s = load_state(app.main_world)
    assert s.last_tick_digest == "A calm decade." and s.texture_pool[0]["event"] == "evt-T1-eco-1"
    assert s.ongoing_shown == [{"entity": "border-feud", "what": "raids"}]    # 1 item <= 7: all shown


def test_chronicle_entry_and_facts(app):
    wire(app)
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "economy": quiet_with(events=[EVT_ECO]),
        "chronicler:chronicle": lambda kw: [chron_json({"title": "t", "narrative": "N.", "facts_used": ["ghost"]}),
                                            chron_json({"title": "t", "narrative": "The grain failed.",
                                                        "facts_used": ["evt-T1-eco-1", "karth", "c-1"]})]}))
    r = run_step(app, Span(years=10))
    assert chronicle_text(app.main_world, r.prompt) == "The grain failed.\n"
    entry = read_text(app.main_world / f"chronicle/P-{r.prompt:04d}-110-01-01.md")
    fm = load_yaml(entry.split("---")[1])
    assert fm == {"prompts": [r.prompt], "tick": 1, "title": "t",
                  "facts_used": ["evt-T1-eco-1", "karth", "c-1"]}


def test_paused_step_chronicle_covers_both_prompts(app):
    wire(app)
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(), "economy": raise_once("economy")}))
    p = run_step(app, Span(years=10)).prompt
    r = answer_inquiry(app, Answer("define", "The clans rule."))
    fm = load_yaml(read_text(next((app.main_world / "chronicle").glob(f"P-{r.prompt:04d}-*.md"))).split("---")[1])
    assert fm["prompts"] == [p, r.prompt] and fm["tick"] == 1


def test_boundary_unlisted_id_is_corrected(app):
    app.client = FakeClient([chron_json({"trips": [{"question": "q", "boundary": "b-9"}]}),
                             chron_json({"trips": [{"question": "q", "boundary": "b-1"}]})])
    trips = boundary_check(app, SimpleNamespace(report={"events": [], "inquiries": [], "log": ""}))
    assert trips == [{"question": "q", "boundary": "b-1"}] and len(app.client.calls) == 2


def _tick(app, pool):
    state = load_state(app.main_world)
    state.texture_pool = pool
    ts = SimpleNamespace(tick=2, period=Period(parse_date("100-01-01"), parse_date("105-01-01")),
                         events=[{"id": "evt-1", "summary": "Rain."}, {"id": "evt-2", "summary": "Hail."}],
                         verdict=None)
    return ts, SimpleNamespace(state=state)


def _answer(**fields):
    return chron_json({"digest": "good", "open_threads": "T.", "texture": [], "used_texture": [],
                       "ongoing_shown": [], **fields})


POOL = [{"event": "old-1", "summary": "a", "added_tick": 1}, {"event": "old-2", "summary": "b", "added_tick": 1}]
FEUD = {"entity": "border-feud", "what": "raids"}


@pytest.mark.parametrize("bad", [
    {"texture": ["ghost"]}, {"texture": ["old-2"]}, {"texture": ["evt-1", "evt-1"]},
    {"used_texture": ["ghost"]}, {"ongoing_shown": [{"entity": "x", "what": "y"}]},
    {"ongoing_shown": [FEUD, FEUD]}])
def test_end_of_tick_checks_correct_the_answer(app, bad):
    ts, ctx = _tick(app, [dict(t) for t in POOL])
    app.client = FakeClient([_answer(**bad), _answer(texture=["evt-1"], used_texture=["old-1"])])
    end_of_tick(app, ts, ctx)
    assert len(app.client.calls) == 2
    assert "paused" not in payload_of(app.client.calls[0])["context"]["state"]
    assert ctx.state.last_tick_digest == "good"
    assert [t["event"] for t in ctx.state.texture_pool] == ["old-2", "evt-1"]
    assert ctx.state.texture_pool[1] == {"event": "evt-1", "summary": "Rain.", "added_tick": 2}
    assert ctx.state.ongoing_shown == [FEUD]


def test_end_of_tick_many_ongoing_uses_the_models_list(app, monkeypatch):
    items = [{"entity": f"e{i}", "name": f"E{i}", "what": "w", "since": "1-01-01"} for i in range(9)]
    monkeypatch.setattr(narrate, "_ongoing", lambda world: items)
    pick = [{"entity": f"e{i}", "what": "w"} for i in (4, 1, 7)]
    ts, ctx = _tick(app, [])
    app.client = FakeClient([_answer(ongoing_shown=[{"entity": f"e{i}", "what": "w"} for i in range(8)]),
                             _answer(ongoing_shown=pick)])
    end_of_tick(app, ts, ctx)
    assert len(app.client.calls) == 2 and ctx.state.ongoing_shown == pick
