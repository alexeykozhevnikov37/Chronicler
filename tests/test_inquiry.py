from dataclasses import replace

import pytest

from chronicler.calendar import Span
from chronicler.decree import Answer, parse_answer
from chronicler.record import read_recent
from chronicler.state import load_state
from chronicler.step import Refused, StepError, answer_inquiry, run_step
from tests.fakes import (FakeClient, brief_of, continuity_with, first_brief, is_first_turn,
                         quiet_all, quiet_with, report_text, response, role_of, scripted_agent,
                         text, verdict_text)
from tests.test_audit import archive_entity
from tests.test_tick import app  # noqa: F401  (fixture)

QUESTION = {"question": "Who rules the highlands?", "boundary": "b-1"}
POP_EVENT = {"id": "evt-T1-pop-1", "date": "105-01-01", "summary": "The highlands are settled.",
             "caused_by": [], "affects": [], "importance": 3}


def raise_once(role, delegate_text=None):
    """`role` reports one inquiry on its first tick call and is quiet after."""
    calls = []   # the variant chosen by the first turn of each call, kept for its later turns

    def script(files, kwargs):
        if is_first_turn(kwargs):
            revision = " ".join(brief_of(kwargs).get("revision") or [])
            if "Propose a definition" in revision:
                calls.append("delegate")
            else:
                calls.append("raise" if "raise" not in calls else "quiet")
        if calls[-1] == "delegate":
            proposals = ([{"target": "canon", "text": delegate_text, "reason": "the rules allow it"}]
                         if delegate_text else [])
            return [response(text(report_text(shared_proposals=proposals)))]
        fields = {"inquiries": [QUESTION]} if calls[-1] == "raise" else {}
        return quiet_with(**fields)(files, kwargs)
    return script


def late_once(event, boundary, revivals=()):
    """Continuity reports one late inquiry in its first audit, then behaves like `continuity_with()`."""
    seen = []
    base = continuity_with()

    def script(files, kwargs):
        brief = brief_of(kwargs)
        if brief.get("mode") == "audit" and not seen:
            seen.append(1)
            ids = [m["id"] for m in brief.get("mandatory") or []]
            return [response(text(verdict_text(
                mandatory=[{"id": i, "reflected": True} for i in ids],
                inquiries=[{"event": event, "boundary": boundary}], revivals=list(revivals))))]
        return base(files, kwargs)
    return script


def test_inquiry_pauses_step(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    r = run_step(app, Span(years=10))
    assert r.paused["inquiry"]["id"] == "I-1" and r.paused["inquiry"]["agent"] == "economy"
    assert "culture" not in [role_of(c) for c in app.client.calls]
    assert app.repo.live_prompts()[-1] == r.prompt and read_recent(app.main_world, 2, 1)[0]["paused"] is True
    with pytest.raises(StepError):
        run_step(app, Span(years=1))


def test_paused_state_round_trips(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    r = run_step(app, Span(years=10))
    paused = load_state(app.main_world).paused
    assert paused == r.paused and paused["late"] is False and paused["deferred"] == []
    assert paused["tick"]["tick"] == 1 and paused["tick"]["ran"] == ["environment", "arcana", "population", "economy"]
    assert paused["tick"]["next_role"] == "culture" and paused["tick"]["call_no"] == 4
    assert paused["step"] == {"prompts": [r.prompt], "end": "110-01-01", "inquiries": 1}
    assert paused["raise_base"] == paused["tick"]["done"][-1]["base"]
    assert paused["inquiry"] == {"id": "I-1", "question": QUESTION["question"], "boundary": "b-1",
                                 "agent": "economy", "event": None}
    assert load_state(app.main_world).counters["inquiry"] == 2


def test_define_resumes_tick(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    p = run_step(app, Span(years=10)).prompt
    r = answer_inquiry(app, Answer("define", "The Velm clans rule the highlands."), confirm=lambda v: True)
    eco = [brief_of(c) for c in app.client.calls if is_first_turn(c) and role_of(c) == "economy"]
    assert eco[-1]["revision"] == ["Apply the answer I-1 to the question you raised."]
    assert eco[-1]["mandatory"][-1] == {"id": "I-1", "kind": "answer", "text": "The Velm clans rule the highlands.",
                                        "about": ["velm"], "until": None, "boundary": "b-1", "replaces": ["b-1"]}
    assert [role_of(c) for c in app.client.calls if is_first_turn(c)][-4:] == ["culture", "factions", "conflict", "continuity"]
    assert r.prompt == p + 1 and r.paused is None and load_state(app.main_world).paused is None
    assert read_recent(app.main_world, 2, 1)[0]["paused"] is False
    audit = [brief_of(c) for c in app.client.calls if role_of(c) == "continuity" and brief_of(c)["mode"] == "audit"][-1]
    assert [c["role"] for c in audit["calls"]][:3] == ["environment", "arcana", "population"]   # pre-pause calls audited
    assert "# Tick 1, resumed" in (app.main_world / "ticks/0001.md").read_text(encoding="utf-8")


def test_veto_and_delegate(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    run_step(app, Span(years=10))
    n = len(app.client.calls)
    answer_inquiry(app, Answer("veto"), confirm=lambda v: True)
    assert role_of(next(c for c in app.client.calls[n:] if is_first_turn(c))) == "culture"
    audit = [brief_of(c) for c in app.client.calls if role_of(c) == "continuity"][-1]
    assert any("I-1" in call["mandatory"] for call in audit["calls"])
    assert first_brief(app.client, "culture")["mandatory"][-1]["kind"] == "veto"


def test_delegate_becomes_define(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy", delegate_text="Clans rule.")}))
    run_step(app, Span(years=10))
    answer_inquiry(app, Answer("delegate"), confirm=lambda v: True)
    eco = [brief_of(c) for c in app.client.calls if is_first_turn(c) and role_of(c) == "economy"]
    assert "Propose a definition" in eco[1]["revision"][0] and eco[2]["mandatory"][-1]["text"] == "Clans rule."
    assert "## T1-5-economy" in (app.main_world / "ticks/0001.md").read_text(encoding="utf-8")


def test_last_role_inquiry_resumes_without_rerunning_agents(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "conflict": raise_once("conflict")}))
    run_step(app, Span(years=10))
    assert load_state(app.main_world).paused["tick"]["agents_done"] is True
    n = len(app.client.calls)
    answer_inquiry(app, Answer("define", "The clans rule."), confirm=lambda v: True)
    new = [(role_of(c), "revision" in brief_of(c)) for c in app.client.calls[n:] if is_first_turn(c)]
    assert new == [("continuity", False), ("conflict", True), ("continuity", False)]


def test_delegate_without_proposal_is_refused(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    run_step(app, Span(years=10))
    r = answer_inquiry(app, Answer("delegate"), confirm=lambda v: True)
    assert isinstance(r, Refused) and r.reason == "delegate failed"
    assert load_state(app.main_world).paused is not None


def test_declined_answer_stays_paused(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    run_step(app, Span(years=10))
    live = app.repo.live_prompts()
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": continuity_with(
        preflight={"status": "declined", "conflicts": ["magic"]})}))
    head = app.repo.head()
    assert isinstance(answer_inquiry(app, Answer("define", "Dragons."), confirm=lambda v: True), Refused)
    assert load_state(app.main_world).paused is not None and app.repo.live_prompts() == live
    assert app.repo.head() == head


def test_unconfirmed_answer_stays_paused(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    run_step(app, Span(years=10))
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": continuity_with(
        preflight={"status": "needs_confirmation", "conflicts": []})}))
    head = app.repo.head()
    r = answer_inquiry(app, Answer("define", "Dragons."), confirm=lambda v: False)
    assert isinstance(r, Refused) and r.reason == "not confirmed" and app.repo.head() == head
    assert load_state(app.main_world).paused is not None


def test_answer_without_pause(app):
    app.client = FakeClient(scripted_agent(quiet_all()))
    with pytest.raises(StepError, match="no step is paused"):
        answer_inquiry(app, Answer("veto"), confirm=lambda v: True)


def test_inquiry_cap_defers(app):
    app.cfg = replace(app.cfg, limits=replace(app.cfg.limits, inquiries_per_step=0))
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    r = run_step(app, Span(years=10))
    assert r.paused is None and any(n.startswith("deferred inquiry from economy") for n in r.ticks[0].notes)
    assert "culture" in [role_of(c) for c in app.client.calls]


def test_second_inquiry_is_asked_in_resumed_step(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy"),
                                            "culture": raise_once("culture")}))
    run_step(app, Span(years=10))
    r = answer_inquiry(app, Answer("veto"), confirm=lambda v: True)
    assert r.paused["inquiry"]["id"] == "I-2" and r.paused["inquiry"]["agent"] == "culture"
    assert r.paused["step"]["inquiries"] == 2 and len(r.paused["step"]["prompts"]) == 2
    assert app.repo.live_prompts()[-1] == r.prompt


def test_late_trip_resets_to_raising_agent(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": late_once("evt-T1-pop-1", "b-1"),
                                            "population": quiet_with(events=[POP_EVENT])}))
    r = run_step(app, Span(years=10))
    assert r.paused["late"] is True and r.paused["inquiry"]["agent"] == "population"
    assert r.paused["inquiry"]["event"] == "evt-T1-pop-1"
    assert r.paused["inquiry"]["question"] == "Late boundary trip by evt-T1-pop-1 on b-1."
    answer_inquiry(app, Answer("define", "The clans rule."), confirm=lambda v: True)
    assert any("reset tick to before Population" in s for s in app.repo._m("log", "--format=%s").splitlines())
    pops = [brief_of(c) for c in app.client.calls if is_first_turn(c) and role_of(c) == "population"]
    assert len(pops) == 2 and pops[1]["mandatory"][-1]["id"] == "I-1" and "revision" not in pops[1]
    record = (app.main_world / "ticks/0001.md").read_text(encoding="utf-8")
    assert "## T1-1-environment" in record and "# Tick 1, resumed" in record
    assert "tick reset to before Population for I-1; calls after this re-run" in record
    st = load_state(app.main_world)
    assert st.paused is None and st.counters["inquiry"] == 2 and st.counters["tick"] == 2
    assert st.date == "110-01-01"


def test_late_trip_discards_revivals_of_the_reset_audit(app):
    archive_entity(app, "velm")
    revival = [{"id": "velm", "approved": True, "reason": "returns"}]
    app.client = FakeClient(scripted_agent({
        **quiet_all(), "continuity": late_once("evt-T1-pop-1", "b-1", revivals=revival),
        "population": quiet_with(events=[POP_EVENT])}))
    r = run_step(app, Span(years=10))
    assert r.paused["late"] is True and r.paused["tick"]["revivals"] == []
    answer_inquiry(app, Answer("define", "The clans rule."), confirm=lambda v: True)
    assert read_recent(app.main_world, 2, 1)[0]["revivals"] == []   # the re-run audit approved nothing
    app.client = FakeClient(scripted_agent(quiet_all()))   # POP_EVENT is T1's and dated 105: invalid in the next tick
    run_step(app, Span(years=1))
    assert not (app.main_world / "factions/velm.md").exists()


def test_late_trip_reruns_every_role_after_the_raiser_despite_the_ceiling(app):
    app.cfg = replace(app.cfg, limits=replace(app.cfg.limits, calls_per_tick=10))
    conflict = quiet_with(
        events=[{"id": "evt-T1-con-1", "date": "105-01-01", "summary": "Velm is conquered.",
                 "caused_by": [], "affects": ["velm"], "importance": 5}],
        inbox_out=[{"to": "factions", "kind": "effect", "about": ["velm"], "when": "105-01-01",
                    "urgent": True, "text": "Velm is now ruled by Karth.", "source": "evt-T1-con-1"}])
    app.client = FakeClient(scripted_agent({
        **quiet_all(), "continuity": late_once("evt-T1-pop-1", "b-1"),
        "population": quiet_with(events=[POP_EVENT]), "conflict": conflict}))
    run_step(app, Span(years=10))
    paused = load_state(app.main_world).paused
    assert paused["tick"]["call_no"] == 9 and paused["tick"]["spent"] == 9   # 7 agents, a follow-up, the audit
    r = answer_inquiry(app, Answer("define", "The clans rule."), confirm=lambda v: True)
    for role in ("population", "economy", "culture", "factions", "conflict"):
        firsts = [c for c in app.client.calls if is_first_turn(c) and role_of(c) == role
                  and brief_of(c).get("mode") == "tick" and "revision" not in brief_of(c)]
        assert len(firsts) == 2, role
    assert not any("call ceiling" in n for n in r.ticks[0].notes)


def test_failed_resume_stays_paused_and_rewind_returns_to_pause(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    run_step(app, Span(years=10))
    tag_head = app.repo.head()
    app.client = FakeClient(scripted_agent({**quiet_all(), "culture": lambda f, kw: [response(stop="refusal")]}))
    with pytest.raises(StepError):
        answer_inquiry(app, Answer("veto"), confirm=lambda v: True)
    assert app.repo.head() == tag_head and load_state(app.main_world).paused is not None
    app.client = FakeClient(scripted_agent(quiet_all()))
    answer_inquiry(app, Answer("veto"), confirm=lambda v: True)
    app.repo.rewind()
    assert load_state(app.main_world).paused is not None


def test_parse_answer():
    assert parse_answer("DEFINE  The clans rule.") == Answer("define", "The clans rule.")
    assert parse_answer("veto") == Answer("veto") and parse_answer("delegate") == Answer("delegate")
    assert parse_answer("define	The clans rule.") == Answer("define", "The clans rule.")
    assert parse_answer("define") is None and parse_answer("veto now") is None and parse_answer("hello") is None
