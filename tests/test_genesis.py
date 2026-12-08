import copy
import json
import threading

import pytest

from chronicler.chron import ChronEnv
from chronicler.genesis import GenesisFailed, GenesisFlow, Premise, Question, Sheet
from chronicler.gitops import Repo
from chronicler.runner import CallFailed, Stopped
from chronicler.textio import dump_yaml, load_yaml, read_text
from chronicler.world import SHEET_SCHEMA, check_sheet, notes_lines, validate_world_yaml
from chronicler.worlds import GENESIS_MARKER, list_worlds
from chronicler.config import Limits
from tests.conftest import _ent
from tests.fakes import (FakeClient, chron_json, continuity_with, payload_of, scripted_agent)

MONTHS = [{"name": f"M{i:02d}", "days": 30} for i in range(1, 13)]
SEASONS = [{"name": n, "months": [f"M{i:02d}" for i in range(s, s + 3)]}
           for n, s in (("Spring", 1), ("Summer", 4), ("Autumn", 7), ("Winter", 10))]
SHEET = {"name": "Valdoria", "tone": "all-round", "magic": "low", "magic_notes": "Rare and costly.",
         "prolog": "Karth is a grain kingdom of the lowlands, and the year is 100.",
         "world_notes": ["Name places plainly."], "imagined": [],
         "calendar": {"months": MONTHS, "seasons": SEASONS, "start_date": "100-01-01"}}

CANON_NAMES = ("general", "environment", "arcana", "population", "economy", "culture", "factions", "conflicts")
TECH_NAMES = ("general", "arcana", "population", "economy", "culture", "factions", "conflicts")


def seq(*items):
    """A Chronicler script: each response (a correction included) is the next item, the last one repeats."""
    used = []

    def script(kwargs):
        k = sum(1 for m in kwargs["messages"] if m["role"] == "assistant")
        used.append(1)
        return [None] * k + [chron_json(items[min(len(used), len(items)) - 1])]
    return script


def quiet_continuity():
    return {"continuity": continuity_with()}


def _files(d):
    return [{"path": p, "content": c} for p, c in d.items()]


def _world_files():
    out = {"world.yaml": dump_yaml({
        "name": "Valdoria", "tone": "all-round", "magic": "low",
        "magic_notes": "Rare and costly.", "start_date": "100-01-01",
        "calendar": {"months": MONTHS, "seasons": SEASONS},
        "prolog": SHEET["prolog"]}),
        "state.yaml": dump_yaml({
            "date": "100-01-01", "open_threads": "", "last_tick_digest": "", "narration": "",
            "texture_pool": [], "schedule": [], "paused": None,
            "counters": {"tick": 1, "decree": 1, "inquiry": 1}})}
    for n in CANON_NAMES:
        out[f"canon/{n}.md"] = f"# {n.capitalize()} canon\n\n"
    out["canon/general.md"] = (
        "# General canon\n\n## World\n- [c-1] (about: karth) Grain is the wealth of the lowlands. (source: genesis)\n\n"
        "## Boundaries\n- [b-1] (about: velm) TRIPWIRE: who rules the highlands is unknown. (source: genesis)\n\n"
        "## Decrees\n")
    for n in TECH_NAMES:
        out[f"technology/{n}.yaml"] = "[]\n"
    return out


WORLD_FILES = _files(_world_files())
ENTITY_FILES = _files({
    "factions/karth.md": _ent("karth", "Karth", "state", "lowlands", "A grain kingdom.",
                              [{"to": "karth-city", "rel": "capital", "since": "90-01-01"}], []),
    "factions/velm.md": _ent("velm", "Velm", "state", "highlands", "A mountain hold.", [], []),
    "population/karth-city.md": _ent("karth-city", "Karth City", "city", "lowlands", "About 20,000 people.", [], []),
    "conflicts/border-feud.md": _ent("border-feud", "Border Feud", "feud", "lowlands", "Raids.",
                                     [{"to": "karth", "rel": "party", "since": "99-01-01"}],
                                     [{"what": "raids", "since": "99-01-01"}])})


@pytest.fixture
def client_for():
    return lambda script: FakeClient(scripted_agent(script))


@pytest.fixture
def existing_world(settings, world):
    import shutil
    home = settings.worlds_home
    r = Repo.init(home / "testia", home / ".agents" / "testia")
    shutil.copytree(world, r.main, dirs_exist_ok=True)
    r.commit_main("genesis")
    r.tag_prompt(1)


def full_script(**over):
    return {**quiet_continuity(), "chronicler:genesis_turn": seq({"question": None, "sheet": SHEET}),
            "chronicler:genesis_world": seq({"files": WORLD_FILES}),
            "chronicler:genesis_entities": seq({"files": ENTITY_FILES}), **over}


def flow_of(settings, client_for, script, image=None, **premise):
    flow = GenesisFlow(settings, client_for(script), print, threading.Event())
    flow.start(Premise("Valdoria", "A grain world.", image, **premise))
    return flow


def gone(settings):
    return (not (settings.worlds_home / "valdoria").exists()
            and not (settings.worlds_home / ".agents" / "valdoria").exists())


def test_questions_capped_then_sheet(settings, client_for):
    turns = [{"question": f"Q{i}?", "sheet": None} for i in range(1, 4)] + [{"question": None, "sheet": SHEET}]
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq(*turns)}), print, threading.Event())
    step = flow.start(Premise("Valdoria", "A grain world.", None))
    for _ in range(3):
        assert isinstance(step, Question)
        step = flow.answer("Yes.")
    assert isinstance(step, Sheet)
    assert payload_of(flow.client.calls[-1])["may_ask"] is False
    assert payload_of(flow.client.calls[0])["may_ask"] is True and isinstance(flow.env, ChronEnv)


def test_deny_never_sends_old_sheet(settings, client_for):
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq(
        {"question": None, "sheet": SHEET}, {"question": None, "sheet": {**SHEET, "prolog": "Second."}})}),
        print, threading.Event())
    flow.start(Premise("Valdoria", "A grain world.", None))
    flow.deny("Make it grim.")
    p = payload_of(flow.client.calls[-1])
    assert p["changes"] == ["Make it grim."] and "sheet" not in p and SHEET["prolog"] not in json.dumps(p)


@pytest.mark.parametrize("name", ["", "???", "Testia!"])
def test_bad_names_refused_before_calls(settings, existing_world, client_for, name):
    flow = GenesisFlow(settings, client_for({}), print, threading.Event())
    with pytest.raises(ValueError):
        flow.start(Premise(name, "x", None))
    assert flow.client.calls == []


def test_blank_input_refused(settings, client_for):
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq({"question": "Q?", "sheet": None})}),
                       print, threading.Event())
    with pytest.raises(ValueError):
        flow.start(Premise("Valdoria", "  ", None))
    flow.start(Premise("Valdoria", "A grain world.", None))
    for bad in ("", "  "):
        with pytest.raises(ValueError):
            flow.answer(bad)
    assert len(flow.client.calls) == 1


def test_confirm_creates_world(settings, client_for):
    flow = flow_of(settings, client_for, full_script(), ("image/png", b"\x89PNG"))
    wid = flow.confirm()
    r = Repo(settings.worlds_home / wid, settings.worlds_home / ".agents" / wid)
    w = r.main
    assert r.live_prompts() == [1] and (w / "genesis/map.png").exists() and (w / "ticks/P-0001-genesis.md").exists()
    assert read_text(next((w / "chronicle").glob("P-0001-*.md"))).endswith(SHEET["prolog"] + "\n")
    assert not (r.local_dir / GENESIS_MARKER).exists() and [x.id for x in list_worlds(settings)] == ["valdoria"]
    assert read_text(w / "world_notes.md") == "- [n-01] Name places plainly. (source: P-0001)\n"
    assert (w / "index.yaml").exists() and (r.agent / "world.yaml").exists()
    assert r._m("log", "-1", "--format=%s").strip() == "[valdoria] P1 100-01-01 | genesis"
    assert load_yaml(read_text(w / "ticks/P-0001-genesis.md").split("---\n")[1])["paused"] is False
    assert b"\r" not in (w / "canon/general.md").read_bytes()


def test_genesis_writes_empty_inbox(settings, client_for):
    from chronicler.inbox import load_inbox
    wid = flow_of(settings, client_for, full_script()).confirm()
    w = settings.worlds_home / wid
    assert (w / "inbox.yaml").exists() and load_inbox(w).items == []


def test_record_holds_answers_and_changes_but_not_denied_sheets(settings, client_for):
    grim = {**SHEET, "tone": "epic", "world_notes": []}
    grim_files = _world_files()
    grim_files["world.yaml"] = grim_files["world.yaml"].replace("tone: all-round", "tone: epic")
    epic = {**SHEET, "tone": "epic"}
    script = full_script(**{"chronicler:genesis_world": seq({"files": _files(grim_files)}),
                            "chronicler:genesis_turn": seq(
        {"question": "Magic?", "sheet": None}, {"question": None, "sheet": epic},
        {"question": None, "sheet": grim})})
    flow = flow_of(settings, client_for, script, ("image/png", b"\x89PNG"), tone="epic")
    flow.answer("Low.")
    flow.deny("Make it grim.")
    wid = flow.confirm()
    w = settings.worlds_home / wid
    qs = read_text(w / "genesis/questions.md")
    assert qs.index("Magic?") < qs.index("Low.") < qs.index("Make it grim.")
    assert load_yaml(read_text(w / "genesis/sheet.yaml"))["tone"] == "epic"
    assert "A grain world." in read_text(w / "genesis/premise.md") and "all-round" not in read_text(w / "genesis/sheet.yaml")
    world_call = next(c for c in flow.client.calls if "genesis_world" in c["system"][0]["text"])
    assert payload_of(world_call)["sheet"]["tone"] == "epic" and "all-round" not in json.dumps(payload_of(world_call))
    assert world_call["messages"][0]["content"][1]["type"] == "image"
    assert read_text(w / "world_notes.md") == ""


def test_confirm_failure_cleans_up(settings, client_for):
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq({"question": None, "sheet": SHEET}),
        "chronicler:genesis_world": seq({"files": []}, {"files": []})}), print, threading.Event())
    flow.start(Premise("Valdoria", "A grain world.", None))
    with pytest.raises(GenesisFailed):
        flow.confirm()
    assert gone(settings) and flow.sheet is not None


def test_stop_cleans_up_and_reraises(settings, client_for):
    stop = threading.Event()
    flow = GenesisFlow(settings, client_for(full_script()), print, stop)
    flow.start(Premise("Valdoria", "A grain world.", None))
    stop.set()
    with pytest.raises(Stopped):
        flow.confirm()
    assert gone(settings)


def test_lint_errors_get_one_fix(settings, client_for):
    bad = [{**f, "content": f["content"].replace("to: karth-city", "to: ghost")} if f["path"] == "factions/karth.md" else f
           for f in ENTITY_FILES]
    fixed = [f for f in ENTITY_FILES if f["path"] == "factions/karth.md"]
    flow = flow_of(settings, client_for, full_script(**{
        "chronicler:genesis_entities": seq({"files": bad}),
        "chronicler:genesis_fix": seq({"files": fixed})}))
    wid = flow.confirm()
    fix = payload_of(next(c for c in flow.client.calls if "genesis_fix" in c["system"][0]["text"]))
    assert [f["path"] for f in fix["files"]] == ["factions/karth.md"] and "ghost" in fix["files"][0]["content"]
    assert any("ghost" in e for e in fix["errors"])
    assert "ghost" not in read_text(settings.worlds_home / wid / "factions/karth.md")


def test_lint_still_failing_after_the_fix_cleans_up(settings, client_for):
    bad = [{**f, "content": f["content"].replace("to: karth-city", "to: ghost")} if f["path"] == "factions/karth.md" else f
           for f in ENTITY_FILES]
    flow = flow_of(settings, client_for, full_script(**{
        "chronicler:genesis_entities": seq({"files": bad}), "chronicler:genesis_fix": seq({"files": [bad[0]]})}))
    with pytest.raises(GenesisFailed, match="ghost"):
        flow.confirm()
    assert gone(settings)


def test_audit_violations_get_one_fix(settings, client_for):
    violation = {"agent": "factions", "file": "factions/velm.md", "rule": "Velm rules the highlands",
                 "stands": "the highlands are unruled", "fix": "drop the claim"}
    velm = [{"path": "factions/velm.md",
             "content": _ent("velm", "Velm", "state", "highlands", "A hold with no ruler.", [], [])}]
    flow = flow_of(settings, client_for, full_script(**{
        "continuity": continuity_with(audit={"violations": [violation]}),
        "chronicler:genesis_fix": seq({"files": velm})}))
    wid = flow.confirm()
    fix = payload_of(next(c for c in flow.client.calls if "genesis_fix" in c["system"][0]["text"]))
    assert "Velm rules the highlands" in fix["errors"][0] and [f["path"] for f in fix["files"]] == ["factions/velm.md"]
    assert "no ruler" in read_text(settings.worlds_home / wid / "factions/velm.md")


def test_world_files_must_match_the_sheet_and_layout(settings, client_for):
    wrong = _world_files()
    wrong["world.yaml"] = wrong["world.yaml"].replace("tone: all-round", "tone: epic")
    flow = flow_of(settings, client_for, full_script(**{"chronicler:genesis_world": seq({"files": _files(wrong)})}))
    with pytest.raises(GenesisFailed, match="tone"):
        flow.confirm()
    assert gone(settings)


def test_check_sheet():
    lim = Limits()
    assert check_sheet(SHEET, "Valdoria", lim) == []
    bad = copy.deepcopy(SHEET)
    bad["name"] = "Other"
    bad["prolog"] = " "
    bad["world_notes"] = ["x"] * (lim.notes_max + 1) + ["y" * (lim.note_chars + 1)]
    bad["calendar"]["start_date"] = "100-13-01"
    bad["calendar"]["seasons"] = [{"name": "Spring", "months": ["Nope"]}]
    text = "\n".join(check_sheet(bad, "Valdoria", lim))
    for word in ("name", "prolog", "notes", "start_date", "Nope"):
        assert word in text
    broken = {**SHEET, "calendar": {"months": [], "seasons": [], "start_date": "1-01-01"}}
    assert check_sheet(broken, "Valdoria", lim)
    assert SHEET_SCHEMA["properties"]["magic"]["enum"] == ["none", "low", "medium", "high"]


def test_sheet_tone_must_be_one_of_the_enum():
    from chronicler.world import TONES
    assert TONES == ("all-round", "epic", "realistic", "intrigue", "other")
    lim = Limits()
    for tone in TONES:
        assert check_sheet({**SHEET, "tone": tone}, "Valdoria", lim) == []
    assert any("tone" in m for m in check_sheet({**SHEET, "tone": "grim"}, "Valdoria", lim))
    assert SHEET_SCHEMA["properties"]["tone"]["enum"] == list(TONES)


def test_world_yaml_has_no_style_and_no_time_scale_limits():
    data = load_yaml(_world_files()["world.yaml"])
    assert "style" not in data and "time_scale_limits" not in data
    assert validate_world_yaml(data, SHEET) == []


def test_validate_world_yaml():
    data = load_yaml(_world_files()["world.yaml"])
    assert validate_world_yaml(data, SHEET) == []
    for key, value, word in (("magic", "high", "magic"), ("prolog", "x", "prolog"), ("start_date", "101-01-01", "start_date"),
                             ("calendar", {"months": MONTHS[:6], "seasons": []}, "calendar")):
        assert word in "\n".join(validate_world_yaml({**data, key: value}, SHEET)), key
    assert "prolog" in "\n".join(validate_world_yaml({k: v for k, v in data.items() if k != "prolog"}, SHEET))
    assert validate_world_yaml({**data, "style": "x", "time_scale_limits": {}}, SHEET) == []


def test_notes_lines():
    assert notes_lines(["a", "b"]) == "- [n-01] a (source: P-0001)\n- [n-02] b (source: P-0001)\n"
    assert notes_lines([]) == ""


def test_start_cleans_an_unfinished_folder_of_the_same_name(settings, client_for):
    half = Repo.init(settings.worlds_home / "valdoria", settings.worlds_home / ".agents" / "valdoria")
    (half.local_dir / GENESIS_MARKER).write_text("", encoding="utf-8")
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq({"question": None, "sheet": SHEET})}),
                       print, threading.Event())
    assert isinstance(flow.start(Premise("Valdoria", "A grain world.", None)), Sheet)
    assert not (settings.worlds_home / "valdoria").exists()


def test_deny_restarts_the_question_count(settings, client_for):
    turns = ([{"question": f"Q{i}?", "sheet": None} for i in range(1, 4)] + [{"question": None, "sheet": SHEET}]
             + [{"question": f"R{i}?", "sheet": None} for i in range(1, 4)] + [{"question": None, "sheet": SHEET}])
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq(*turns)}), print, threading.Event())
    step = flow.start(Premise("Valdoria", "A grain world.", None))
    for _ in range(3):
        step = flow.answer("Yes.")
    assert isinstance(step, Sheet)
    step = flow.deny("Change it.")
    assert payload_of(flow.client.calls[-1])["may_ask"] is True and isinstance(step, Question)
    for _ in range(3):
        step = flow.answer("Again.")
    assert isinstance(step, Sheet) and payload_of(flow.client.calls[-1])["may_ask"] is False


def test_failed_turn_rolls_the_flow_back(settings, client_for):
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq(
        {"question": "Q?", "sheet": None}, {"question": None, "sheet": None}, {"question": None, "sheet": None},
        {"question": None, "sheet": SHEET})}), print, threading.Event())
    flow.start(Premise("Valdoria", "A grain world.", None))
    with pytest.raises(CallFailed):
        flow.answer("Yes.")
    assert flow._log == [] and flow._asked == 0 and flow._pending == "Q?"
    assert isinstance(flow.answer("Yes."), Sheet) and payload_of(flow.client.calls[-1])["qa"][0]["answer"] == "Yes."


def test_genesis_writes_the_world_at_the_repository_root(settings, client_for):
    wid = flow_of(settings, client_for, full_script()).confirm()
    root = settings.worlds_home / wid
    assert (root / "world.yaml").is_file() and not (root / "worlds").exists()


def test_confirm_saves_the_call_log(settings, client_for):
    from chronicler.worlds import read_genesis_debug
    wid = flow_of(settings, client_for, full_script()).confirm()
    entries = read_genesis_debug(Repo(settings.worlds_home / wid, settings.worlds_home / ".agents" / wid).local_dir)
    calls = {e["call"] for e in entries if e["kind"] == "chronicler"}
    assert {"genesis_world", "genesis_entities"} <= calls
    assert [e["role"] for e in entries if e["kind"] == "agent"] == ["continuity"]


def test_set_units_reaches_the_next_call(settings, client_for):
    script = {"chronicler:genesis_turn": seq({"question": None, "sheet": SHEET}, {"question": None, "sheet": SHEET})}
    flow = GenesisFlow(settings, client_for(script), print, threading.Event())
    flow.start(Premise("Valdoria", "A grain world.", None))
    assert flow.client.calls[0]["system"][0]["text"].startswith("UNITS=SI")
    flow.set_units("US")
    flow.deny("Change the tone.")
    assert flow.client.calls[1]["system"][0]["text"].startswith("UNITS=US")


def _tone_flow(settings, client_for, sheet=SHEET, **premise):
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq({"question": None, "sheet": sheet})}),
                       print, threading.Event())
    return flow, flow.start(Premise("Valdoria", "A grain world.", None, **premise))


def test_academic_is_no_longer_a_tone():
    lim = Limits()
    assert any("tone" in m for m in check_sheet({**SHEET, "tone": "academic"}, "Valdoria", lim))
    assert check_sheet({**SHEET, "tone": "realistic"}, "Valdoria", lim) == []


def test_sheet_tone_must_equal_premise_tone(settings, client_for):
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq(
        {"question": None, "sheet": SHEET}, {"question": None, "sheet": {**SHEET, "tone": "epic"}})}),
        print, threading.Event())
    step = flow.start(Premise("Valdoria", "A grain world.", None, tone="epic"))
    assert isinstance(step, Sheet) and step.data["tone"] == "epic"
    retry = flow.client.calls[1]["messages"][-1]["content"]
    assert "tone: must be 'epic'" in retry


def test_other_tone_note_goes_to_world_notes(settings, client_for):
    _, step = _tone_flow(settings, client_for, {**SHEET, "tone": "other"}, tone="other", tone_note="Dry and grim")
    assert step.data["tone"] == "other" and step.data["world_notes"][-1] == "Dry and grim"
    assert step.data["world_notes"].count("Dry and grim") == 1
    already = {**SHEET, "tone": "other", "world_notes": ["Dry and grim"]}
    _, step = _tone_flow(settings, client_for, already, tone="other", tone_note="Dry and grim")
    assert step.data["world_notes"] == ["Dry and grim"]


def test_tone_note_must_fit_a_note(settings, client_for):
    for note in ("x" * (Limits().note_chars + 1), "two\nlines"):
        flow = GenesisFlow(settings, client_for({}), print, threading.Event())
        with pytest.raises(ValueError):
            flow.start(Premise("Valdoria", "A grain world.", None, tone="other", tone_note=note))


def test_unknown_tone_is_rejected(settings, client_for):
    flow = GenesisFlow(settings, client_for({}), print, threading.Event())
    with pytest.raises(ValueError, match="tone"):
        flow.start(Premise("Valdoria", "A grain world.", None, tone="academic"))


def test_genesis_turn_gets_the_tone_guideline(settings, client_for):
    (settings.prompts_dir / "Tone-epic.md").write_text("Sing it.\n", encoding="utf-8")
    flow, _ = _tone_flow(settings, client_for, {**SHEET, "tone": "epic"}, tone="epic")
    first = flow.client.calls[0]["messages"][0]["content"]
    assert first.startswith("Tone guideline:\n\nSing it.") and payload_of(flow.client.calls[0])["tone"] == "epic"
    assert "Tone guideline" not in flow.client.calls[0]["system"][0]["text"]


def test_genesis_turn_without_guideline_file_has_no_guideline(settings, client_for):
    flow, _ = _tone_flow(settings, client_for)
    assert not flow.client.calls[0]["messages"][0]["content"].startswith("Tone guideline")


def test_deny_can_change_description_tone_and_map(settings, client_for):
    wf = _world_files()
    wf["world.yaml"] = wf["world.yaml"].replace("tone: all-round", "tone: intrigue")
    script = full_script(**{"chronicler:genesis_world": seq({"files": _files(wf)}), "chronicler:genesis_turn": seq(
        {"question": None, "sheet": SHEET}, {"question": None, "sheet": {**SHEET, "tone": "intrigue"}})})
    flow = flow_of(settings, client_for, script)
    new = Premise("Valdoria", "A river world.", ("image/png", b"\x89PNG"), tone="intrigue")
    flow.deny("", new)
    p = payload_of(flow.client.calls[-1])
    assert p["description"] == "A river world." and p["tone"] == "intrigue"
    wid = flow.confirm()
    w = settings.worlds_home / wid
    assert "A river world." in read_text(w / "genesis/premise.md") and (w / "genesis/map.png").exists()
    assert load_yaml(read_text(w / "genesis/sheet.yaml"))["tone"] == "intrigue"


def test_deny_cannot_change_the_name(settings, client_for):
    flow = flow_of(settings, client_for, full_script())
    with pytest.raises(ValueError, match="name"):
        flow.deny("x", Premise("Other", "A grain world.", None))
    assert flow.premise.name == "Valdoria" and flow.sheet is not None


def test_deny_with_empty_changes_needs_a_changed_premise(settings, client_for):
    flow = flow_of(settings, client_for, full_script())
    with pytest.raises(ValueError):
        flow.deny("   ")
    with pytest.raises(ValueError):
        flow.deny("", Premise("Valdoria", "A grain world.", None))


def test_failed_deny_keeps_the_old_premise(settings, client_for):
    flow = flow_of(settings, client_for, full_script(**{"chronicler:genesis_turn": seq(
        {"question": None, "sheet": SHEET}, {"question": None, "sheet": None}, {"question": None, "sheet": None})}))
    with pytest.raises(CallFailed):
        flow.deny("", Premise("Valdoria", "A river world.", None, tone="epic"))
    assert flow.premise.description == "A grain world." and flow.premise.tone == "all-round"
    assert flow.sheet is not None


def test_check_sheet_imagined_details():
    lim = Limits()
    assert check_sheet({**SHEET, "imagined": []}, "Valdoria", lim) == []
    assert check_sheet({**SHEET, "imagined": ["The Reach has three river-kingdoms."]}, "Valdoria", lim) == []
    too_many = check_sheet({**SHEET, "imagined": ["x"] * (lim.imagined_items + 1)}, "Valdoria", lim)
    assert any("imagined: 41 items, cap is 40" in m for m in too_many)
    long = check_sheet({**SHEET, "imagined": ["y" * (lim.canon_line_chars + 1)]}, "Valdoria", lim)
    assert any(f"imagined[0]: {lim.canon_line_chars + 1} characters, cap is {lim.canon_line_chars}" in m for m in long)
    for bad in ("", "  ", "two\nlines"):
        assert any("imagined[0]: must be one non-empty line" in m
                   for m in check_sheet({**SHEET, "imagined": [bad]}, "Valdoria", lim))
    assert "imagined" in SHEET_SCHEMA["required"]


def test_world_yaml_does_not_need_imagined():
    assert validate_world_yaml(load_yaml(_world_files()["world.yaml"]), {**SHEET, "imagined": ["x"]}) == []
    assert "imagined" not in _world_files()["world.yaml"]


def test_confirm_stores_imagined_in_genesis_sheet(settings, client_for):
    sheet = {**SHEET, "imagined": ["The Reach has three river-kingdoms."]}
    flow = flow_of(settings, client_for, full_script(**{"chronicler:genesis_turn": seq(
        {"question": None, "sheet": sheet})}))
    w = settings.worlds_home / flow.confirm()
    assert load_yaml(read_text(w / "genesis/sheet.yaml"))["imagined"] == ["The Reach has three river-kingdoms."]
    assert "imagined" not in read_text(w / "world.yaml") and "river-kingdoms" not in read_text(w / "world.yaml")


def test_genesis_audit_packet_carries_the_imagined_details(settings, client_for):
    sheet = {**SHEET, "imagined": ["The Reach has three river-kingdoms."]}
    flow = flow_of(settings, client_for, full_script(**{"chronicler:genesis_turn": seq(
        {"question": None, "sheet": sheet})}))
    flow.confirm()
    call = next(c for c in flow.client.calls if "ROLE=continuity" in c["system"][0]["text"])
    first = call["messages"][0]["content"]
    first = first if isinstance(first, str) else first[0]["text"]
    assert "The Reach has three river-kingdoms." in first


def test_other_tone_note_with_a_full_notes_list_is_a_correction_not_a_silent_overflow(settings, client_for):
    full = {**SHEET, "tone": "other", "world_notes": [f"n{i}" for i in range(Limits().notes_max)]}
    ok = {**full, "world_notes": full["world_notes"][:-1]}
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq(
        {"question": None, "sheet": full}, {"question": None, "sheet": ok})}), print, threading.Event())
    step = flow.start(Premise("Valdoria", "A grain world.", None, tone="other", tone_note="Dry and grim"))
    assert step.data["world_notes"][-1] == "Dry and grim" and len(step.data["world_notes"]) == Limits().notes_max
    assert "tone note" in flow.client.calls[1]["messages"][-1]["content"]
