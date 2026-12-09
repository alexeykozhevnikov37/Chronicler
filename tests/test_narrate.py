from types import SimpleNamespace

import pytest

from chronicler import narrate
from chronicler.calendar import Period, Span, parse_date
from chronicler.decree import Answer
from chronicler.narrate import chronicle_text, end_of_tick, wire
from chronicler.state import load_state
from chronicler.step import answer_inquiry, run_step
from chronicler.textio import load_yaml, read_text
from tests.fakes import (FakeClient, chron_defaults, chron_json, payload_of, quiet_all, quiet_with,
                         raise_once, scripted_agent)

EVT_ECO = {"id": "evt-T1-eco-1", "date": "103-01-01", "summary": "The grain fails.",
           "caused_by": [], "affects": ["karth"], "importance": 2}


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


def _with_traits(world, path, traits):
    from chronicler.entity import dump_entity, load_entity
    from chronicler.textio import write_text
    e = load_entity(world / path, path)
    e.traits = traits
    write_text(world / path, dump_entity(e))


def test_chronicle_traits_only_for_active_affected_entities(world):
    from chronicler.narrate import chronicle_traits
    from chronicler.entity import dump_entity, load_entity
    from chronicler.textio import write_text
    t = [{"what": "Grey-sailed barges.", "because": "the tar monopoly", "since": "90-01-01"}]
    _with_traits(world, "factions/karth.md", t)
    _with_traits(world, "factions/velm.md", t)
    e = load_entity(world / "factions/velm.md", "factions/velm.md")
    e.status, e.fate, e.ongoing = "ended", "faded from the record", []
    write_text(world / "factions/velm.md", dump_entity(e))
    out = chronicle_traits(world, [{"affects": ["karth", "velm", "karth-city", "ghost"]}, {"affects": ["karth"]}])
    assert out == {"karth": [{"what": "Grey-sailed barges.", "because": "the tar monopoly"}]}


def test_chronicle_payload_has_traits(app):
    wire(app)
    _with_traits(app.main_world, "factions/karth.md",
                 [{"what": "Grey-sailed barges.", "because": "the tar monopoly", "since": "90-01-01"}])
    app.repo.commit_main("traits"); app.repo.tag_prompt(2); app.repo.push_prompt(2)
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "economy": quiet_with(events=[EVT_ECO])}))
    run_step(app, Span(years=10))
    call = next(c for c in app.client.calls if "chronicler" in c["system"][0]["text"].lower()
                and "traits" in payload_of(c))
    assert payload_of(call)["traits"] == {"karth": [{"what": "Grey-sailed barges.", "because": "the tar monopoly"}]}


def _chronicle_first_message(app, tone, guideline, note=""):
    from dataclasses import replace
    app.cfg = replace(app.cfg, tone=tone, tone_note=note)
    (app.cfg.tone_dir / f"Tone-{tone}.md").write_text(guideline, encoding="utf-8")
    wire(app)
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "economy": quiet_with(events=[EVT_ECO])}))
    run_step(app, Span(years=10))
    call = next(c for c in app.client.calls if "KIND=chronicle" in c["system"][0]["text"])
    content = call["messages"][0]["content"]
    return content if isinstance(content, str) else content[0]["text"]


def test_chronicle_gets_the_tone_guideline_when_the_file_has_text(app):
    assert _chronicle_first_message(app, "epic", "Sing it.\n").startswith("Tone guideline:\n\nSing it.")


def test_chronicle_gets_no_guideline_from_a_blank_file(app):
    assert not _chronicle_first_message(app, "epic", "\n").startswith("Tone guideline")


def test_chronicle_of_the_other_tone_gets_the_note(app):
    first = _chronicle_first_message(app, "other", "", "Dry and grim")
    assert first.startswith("Tone guideline:\n\nDry and grim\n\nYour input:")
