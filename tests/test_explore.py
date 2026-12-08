import pytest

from chronicler.explore import run_explore
from chronicler.runner import Stopped
from chronicler.state import load_state, save_state
from chronicler.textio import read_text
from tests.fakes import (FakeClient, brief_of, is_first_turn, chron_defaults, chron_json, continuity_with, first_brief, kind_of,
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


BAD_ROUTES = {
    "second clarify": ({"path": "clarify", "question": "Which?"}, {"path": "clarify", "question": "Again?"}),
    "unclear without reply": ({"path": "unclear", "answer": "No idea."},),
    "too many owners": ({"path": "detail", "owners": ["environment", "population", "economy"]},),
    "arcana without magic": ({"path": "detail", "owners": ["arcana"]},),
    "owner order": ({"path": "detail", "owners": ["economy", "population"]},),
    "empty boundary answer": ({"path": "boundary", "answer": ""},),
}


@pytest.mark.parametrize("name", list(BAD_ROUTES))
def test_route_check_corrects_a_bad_route(app, name):
    from chronicler.explore import route
    if name == "arcana without magic":
        w = app.main_world / "world.yaml"
        w.write_text(read_text(w).replace("magic: low", "magic: none"), encoding="utf-8", newline="\n")
    reply = "both" if name == "second clarify" else None
    pair = [chron_json({**DEFAULT_ROUTE, **BAD_ROUTES[name][-1]}), chron_json({**DEFAULT_ROUTE, "path": "recall"})]
    app.client = FakeClient(scripted_agent({**chron_defaults(), "chronicler:explore_route": lambda kw: pair}))
    assert route(app, "Tell me.", reply).path == "recall"
    calls = chron_calls(app.client, "explore_route")
    assert len(calls) == 2 and "invalid" in str(calls[1]["messages"][-1]["content"])


def adds_detail(world):
    def script(files, kwargs):
        path = "population/karth-city.md"
        text = read_text(world / path) + "\nThe people eat barley bread.\n"
        return [response(tool("write_files", {"files": [{"path": path, "content": text}]}, "w1"), stop="tool_use"),
                response(text_block(report_text(log="Barley bread.")))]
    return script


BAD_AUDIT = {"violations": [{"agent": "population", "file": "population/karth-city.md", "rule": "r1",
                             "stands": "s", "fix": "f"}]}


def audits(client):
    return [c for c in client.calls if role_of(c) == "continuity" and brief_of(c).get("mode") == "audit"
            and is_first_turn(c)]


def revisions(client):
    return [c for c in client.calls if role_of(c) == "population" and "revision" in brief_of(c)
            and is_first_turn(c)]


def bad_then_clean():
    seen = []

    def script(files, kwargs):
        if brief_of(kwargs).get("mode") == "audit" and is_first_turn(kwargs):
            seen.append(1)
        return continuity_with(audit=BAD_AUDIT if len(seen) <= 1 else None)(files, kwargs)
    return script


def test_detail_revision_then_clean_audit_succeeds(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "continuity": bad_then_clean(),
        "chronicler:explore_route": routes({"path": "detail", "owners": ["population"]})}))
    o = run_explore(app, "What do people eat?", lambda q: "")
    assert o.prompt == 2 and 2 in app.repo.live_prompts()
    assert len(audits(app.client)) == 2 and len(revisions(app.client)) >= 1
    assert "audit 1: r1" in read_text(app.main_world / "ticks/P-0002-explore.md")



def test_detail_tags_and_marks_new(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "population": adds_detail(app.main_world), **chron_defaults(),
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
    assert len(audits(app.client)) == 2 and len(revisions(app.client)) >= 1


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
    assert payload_of(chron_calls(app.client, "recall")[0])["paused"] is True


def test_tick_state_round_trips_mode_and_question(app):
    from chronicler.calendar import Calendar
    from chronicler.tick import TickState, _world_yaml, zero_pass_state
    ts = zero_pass_state(app, Calendar.from_world(_world_yaml(app.main_world)), 2, [], ["population"])
    ts.mode, ts.question = "explore", "Why?"
    back = TickState.from_dict(ts.to_dict())
    assert (back.mode, back.question) == ("explore", "Why?")
