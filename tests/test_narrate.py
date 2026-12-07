from types import SimpleNamespace

from chronicler.calendar import Span
from chronicler.decree import Answer
from chronicler.narrate import boundary_check, chronicle_text, wire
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
    assert (app.main_world / f"chronicle/P-{r.prompt:04d}-110-01-01.md").exists()


def test_paused_step_chronicle_covers_both_prompts(app):
    wire(app)
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(), "economy": raise_once("economy")}))
    p = run_step(app, Span(years=10)).prompt
    r = answer_inquiry(app, Answer("define", "The clans rule."))
    fm = load_yaml(read_text(next((app.main_world / "chronicle").glob(f"P-{r.prompt:04d}-*.md"))).split("---")[1])
    assert fm["prompts"] == [p, r.prompt] and fm["tick"] == 1
