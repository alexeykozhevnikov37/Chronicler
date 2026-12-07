import pytest

from chronicler.explore import run_explore
from chronicler.runner import Stopped
from chronicler.state import load_state, save_state
from chronicler.textio import read_text
from tests.fakes import (FakeClient, chron_defaults, chron_json, continuity_with, first_brief, kind_of,
                         payload_of, quiet_all, quiet_with, report_text, response, role_of, scripted_agent, text as text_block, tool)

DEFAULT_ROUTE = {"path": "recall", "question": "", "owners": [], "answer": "", "records": False}


def chron_calls(client, kind):
    return [c for c in client.calls if role_of(c) == "chronicler" and kind_of(c) == kind]


def routes(*partials):
    """The route answers in turn (the last repeats); missing fields take their defaults."""
    seen = []

    def script(kwargs):
        if not any(m["role"] == "assistant" for m in kwargs["messages"]):
            seen.append(1)
        return [chron_json({**DEFAULT_ROUTE, **partials[min(len(seen), len(partials)) - 1]})]
    return script


def test_recall_path(app):
    app.client = FakeClient(scripted_agent({**chron_defaults(),
        "chronicler:explore_route": routes({"path": "recall"}),
        "chronicler:recall": lambda kw: [response(tool("read_file", {"path": "factions/karth.md"}, "r1"), stop="tool_use"),
                                         chron_json({"answer": "Karth is a grain kingdom."})]}))
    o = run_explore(app, "What is Karth?", lambda q: pytest.fail("no question expected"))
    assert o.answer == "Karth is a grain kingdom." and o.prompt is None
    assert "recall factions/karth.md" in read_text(app.repo.local_dir / "app.log")
    assert {"kind": "recall", "reads": ["factions/karth.md"]} in app.call_log
    assert app.repo.live_prompts() == [1]


def test_clarify_once_then_give_up(app):
    app.client = FakeClient(scripted_agent({**chron_defaults(),
        "chronicler:explore_route": routes({"path": "clarify", "question": "Which Velm, the hold or the river?"},
                                           {"path": "unclear", "answer": "Still unclear what you ask."})}))
    asked = []
    o = run_explore(app, "Tell me about Velm.", lambda q: asked.append(q) or "both")
    assert asked == ["Which Velm, the hold or the river?"] and o.answer == "Still unclear what you ask." and o.gave_up
    assert o.question == asked[0] and o.prompt is None
    routed = [payload_of(c) for c in app.client.calls if kind_of(c) == "explore_route"]
    assert routed[0]["clarification"] is None and routed[1]["clarification"] == "both"


def test_route_check_rejects_a_second_question_and_bad_owners(app):
    app.client = FakeClient(scripted_agent({**chron_defaults(),
        "chronicler:explore_route": lambda kw: [
            chron_json({**DEFAULT_ROUTE, "path": "detail", "owners": ["economy", "population"]}),
            chron_json({**DEFAULT_ROUTE, "path": "boundary", "answer": "Not established."})]}))
    o = run_explore(app, "Who rules the highlands?", lambda q: "")
    assert o.answer == "Not established."
    assert len(chron_calls(app.client, "explore_route")) == 2


def _adds_detail(files, kwargs):
    path = "population/karth-city.md"
    text = read_text(app_dir[0] / path) + "\nThe people eat barley bread.\n"
    return [response(tool("write_file", {"path": path, "content": text}, "w1"), stop="tool_use"),
            response(text_block(report_text(log="Barley bread.")))]


app_dir = []


def test_detail_tags_and_marks_new(app):
    app_dir[:] = [app.main_world]
    app.client = FakeClient(scripted_agent({**quiet_all(), "population": _adds_detail, **chron_defaults(),
        "chronicler:explore_route": routes({"path": "detail", "owners": ["population"]}),
        "chronicler:recall": lambda kw: [chron_json({"answer": f"New: {payload_of(kw)['newly_established']}"})]}))
    o = run_explore(app, "What do people eat in Karth City?", lambda q: "")
    assert o.prompt == 2 and app.repo.live_prompts() == [1, 2]
    assert (app.main_world / "ticks/P-0002-explore.md").exists()
    assert "population/karth-city.md" in o.answer
    b = first_brief(app.client, "population")
    assert b["mode"] == "explore" and b["question"] == "What do people eat in Karth City?"


def test_detail_fails_twice_resets(app):
    head = app.repo.head()
    bad = {"violations": [{"agent": "population", "file": "population/karth-city.md", "rule": "r", "stands": "s", "fix": "f"}]}
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "continuity": continuity_with(audit=bad),
        "chronicler:explore_route": routes({"path": "detail", "owners": ["population"]})}))
    o = run_explore(app, "What do people eat?", lambda q: "")
    assert o.prompt is None and app.repo.head() == head and app.repo.live_prompts() == [1]
    assert payload_of(chron_calls(app.client, "recall")[-1])["detail_failed"] is True


def test_stopped_in_detail_resets_and_reraises(app):
    head = app.repo.head()

    def population(files, kwargs):
        app.stop.set()
        return quiet_with()(files, kwargs)
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(), "population": population,
        "chronicler:explore_route": routes({"path": "detail", "owners": ["population"]})}))
    with pytest.raises(Stopped):
        run_explore(app, "What do people eat?", lambda q: "")
    assert app.repo.head() == head and app.repo.live_prompts() == [1]


def test_paused_forces_recall(app):
    s = load_state(app.main_world); s.paused = {"inquiry": {}}; save_state(app.main_world, s)
    app.repo.commit_main("pause"); app.repo.tag_prompt(2); app.repo.push_prompt(2)
    app.client = FakeClient(scripted_agent({**chron_defaults(),
        "chronicler:explore_route": routes({"path": "detail", "owners": ["population"]})}))
    assert run_explore(app, "What do people eat?", lambda q: "").prompt is None
    assert payload_of(chron_calls(app.client, "explore_route")[0])["paused"] is True


def test_tick_state_round_trips_mode_and_question(app):
    from chronicler.calendar import Calendar
    from chronicler.tick import TickState, _world_yaml, zero_pass_state
    ts = zero_pass_state(app, Calendar.from_world(_world_yaml(app.main_world)), 2, [], ["population"])
    ts.mode, ts.question = "explore", "Why?"
    back = TickState.from_dict(ts.to_dict())
    assert (back.mode, back.question) == ("explore", "Why?")
