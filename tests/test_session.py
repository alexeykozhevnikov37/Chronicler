import json
import shutil
import subprocess

import pytest

from chronicler.blocks import Choice
from chronicler.calendar import Span
from chronicler.gitops import Repo
from chronicler.messages import ABANDONED
from chronicler.runner import Stopped
from chronicler.session import Rejected, SessionError, WorldSession, status_line
from tests.fakes import (DECREE, Asker, FakeClient, chron_defaults, chron_json, intakes, kind_of, narrating,
                         preflights, quiet_all, raise_once, scripted_agent)


@pytest.fixture
def session(tmp_path, world, settings):
    remote, main = tmp_path / "remote.git", settings.worlds_home / "testia"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "master", str(remote)], check=True)
    subprocess.run(["git", "clone", "-q", str(remote), str(main)], check=True)
    subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=main, check=True)
    shutil.copytree(world, main / "worlds" / "testia")
    r = Repo(main, settings.worlds_home / ".agents" / "testia")
    r.commit_main("genesis")
    r.tag_prompt(1)
    r.push_prompt(1)
    s = WorldSession.open(settings, "testia", FakeClient([]), lambda e: None)
    yield s
    s.close()


def test_status_line():
    assert status_line("Valdoria", "3899-11-07", None) == "Valdoria Year 3899"
    assert status_line("Valdoria", "3899-11-07", {"years": 23, "months": 0, "days": 0}) == "Valdoria Year 3899"
    assert status_line("Valdoria", "3899-11-07", {"years": 0, "months": 6, "days": 0}) == "Valdoria Year 3899 Month 11"
    assert status_line("Valdoria", "3899-11-07", {"years": 2, "months": 0, "days": 3}) == "Valdoria Year 3899 Month 11 Day 7"


def test_genesis_message_and_lock(session, settings):
    assert session.messages.items[0].kind == "genesis" and session.messages.items[0].state == "done"
    assert session.messages.items[0].text == "Testia" and session.messages.items[0].prompts == [1]
    with pytest.raises(SessionError):
        WorldSession.open(settings, "testia", FakeClient([]), print)


def test_observe_message(session):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **narrating("Ten quiet years.")}))
    m = session.observe(Span(years=10))
    assert m.text == "Observe: 10 years" and m.state == "done" and m.parts[-1].text == "Ten quiet years.\n"
    assert any(d["kind"] == "agent" for d in m.debug) and any(d["kind"] == "chronicler" for d in m.debug)
    st = session.status()
    assert st.line == "Testia Year 110" and st.can_undo and not st.paused and not st.busy


def test_inquiry_options_never_recorded(session):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **narrating("N."),
        "economy": raise_once("economy"), "chronicler:inquiry_block": lambda kw: [chron_json(
            {"brief": "Snow fell. Who rules the highlands?", "definitions": ["SECRET-A rules.", "SECRET-B rules."],
             "does_not_happen": "SECRET-C: nobody."})]}))
    m = session.observe(Span(years=10))
    assert m.state == "paused" and m.parts[-1].block["options"][0] == "SECRET-A rules."
    m = session.answer_inquiry(Choice(1, "The clans rule."))
    assert m.state == "done" and m.parts[-2].chosen["option"] == 1
    repo = session.app.repo
    blob = repo._m("log", "-p", "--format=%s%n%b", "--all")
    assert not any(s in blob for s in ("SECRET-A", "SECRET-B", "SECRET-C"))
    later = session.app.client.calls[[kind_of(c) for c in session.app.client.calls].index("inquiry_block") + 1:]
    assert not any("SECRET" in json.dumps(c["messages"], default=vars) for c in later)


def test_unclear_answer_keeps_block(session):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **narrating("N."), "economy": raise_once("economy")}))
    session.observe(Span(years=10))
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "continuity": preflights("unclear", notes="Say who rules.")}))
    phases = []
    session.app.progress = lambda e: phases.append(e) if e.get("kind") == "phase" else None
    m = session.answer_inquiry(Choice(1, "maybe?"))
    assert m.state == "paused" and m.parts[-1].block["error"] == "Say who rules." and m.parts[-1].chosen is None
    assert phases[0]["phase"] == "fate" and phases[-1]["phase"] == "normal"


def test_undo_answer_returns_to_pause(session):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **narrating("N."), "economy": raise_once("economy")}))
    session.observe(Span(years=10))
    session.answer_inquiry(Choice(4, "Nobody claims them."))
    notice = session.undo()
    m = session.messages.last()
    assert m.state == "paused" and m.parts[-1].chosen is None and session.status().paused
    assert notice.text.startswith("Undone:")


def test_undo_observe_and_genesis_only(session):
    with pytest.raises(SessionError):
        session.undo()
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **narrating("N.")}))
    session.observe(Span(years=10))
    notice = session.undo()
    assert notice.text == "Undone: Observe: 10 years. The world is back at 100-01-01; 4 commits removed." \
        or notice.text.startswith("Undone: Observe: 10 years. The world is back at 100-01-01;")
    assert len(session.messages.items) == 1 and not session.status().can_undo


def test_stop_during_block_abandons(session, settings):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "continuity": preflights("needs_confirmation"), "chronicler:intake": intakes(DECREE("Tithes end.", "permanent"))}))
    with pytest.raises(Stopped):
        session.intervene("Tithes end.", Span(years=1), Asker(raise_=Stopped()))
    session.close()
    again = WorldSession.open(settings, "testia", FakeClient([]), print)
    try:
        assert again.messages.last().state == "abandoned" and again.messages.last().parts[0].text == ABANDONED
        assert again.app.repo.live_prompts() == [1]
    finally:
        again.close()


def test_rejected_intervention_drops_message(session):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "continuity": preflights("unclear", notes="Which king?"), "chronicler:intake": intakes(DECREE("The king dies.", "instant"))}))
    r = session.intervene("The king dies.", Span(years=1), Asker())
    assert r == Rejected("Which king?", "The king dies.") and len(session.messages.items) == 1


def test_intervene_block_recorded(session):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **narrating("N."),
        "continuity": preflights("needs_confirmation", "accepted"),
        "chronicler:intake": intakes(DECREE("Tithes end.", "permanent"), note="Keep it short.")}))
    m = session.intervene("Tithes end.", None, Asker(Choice(1, "Tithes end in the lowlands.")))
    assert m.text == "Tithes end. \u2014 the Chronicler decides" and m.state == "done"
    block = next(p for p in m.parts if p.type == "block")
    assert block.chosen["option"] == 1 and block.prompt == 2 and block.chosen["prompt"] == 2
    assert [p.type for p in m.parts][-1] == "narrative"


def test_explore_message(session):
    session.app.client = FakeClient(scripted_agent({**chron_defaults(),
        "chronicler:recall": lambda kw: [chron_json({"answer": "Karth is a grain kingdom."})]}))
    m = session.explore("What is Karth?", lambda q: "")
    assert m.kind == "explore" and m.state == "done" and m.parts[-1].text == "Karth is a grain kingdom."
