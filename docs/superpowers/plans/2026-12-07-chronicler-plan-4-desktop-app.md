# Chronicler Plan 4: Chronicler Calls and the Desktop App Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bring the engine of Plans 1–3 to spec v10, add every Chronicler model call, and put a PySide6 desktop application on top: start menu, Genesis, and the World screen with Observe, Intervene, Explore and Undo.

**Architecture:** Three layers. The **engine** (`step.py`, `tick.py` and their helpers) changes only where v10 differs from v9. A new **Chronicler layer** (`chron.py`, `narrate.py`, `blocks.py`, `actions.py`, `explore.py`, `genesis.py`) makes the Chronicler model calls and runs the flows that come before and after the engine. A headless **session** (`session.py`, `messages.py`, `worlds.py`) is the only thing the UI talks to. The **UI** (`chronicler/ui/`) runs session methods on a worker thread and turns progress events into screens. The session and everything below it are tested without a window, using `tests/fakes.py`. The UI is tested with pytest-qt against a fake session.

**Tech Stack:** Python 3.11+, PyYAML, jsonschema, `anthropic`, PySide6, pytest, pytest-qt, git.

**Spec:** `docs/specs/chronicler-v10.md`. § numbers refer to it. `docs/specs/UI-spec.txt` is the user's original note; v10 §17 supersedes it. Plans 1–3 in `docs/superpowers/plans/` built the engine. Read its code (`step.py`, `tick.py`, `call.py`, `runner.py`) for exact behaviour before changing it.

## Global Constraints

- Everything in the Global Constraints of Plans 1–3 still holds:
  - Every numeric limit lives in `Limits`.
  - Only `gitops.py` runs git.
  - Only `runner.py` imports `anthropic`.
  - Dates are `Y-MM-DD`.
  - World paths are POSIX and relative to the world folder.
  - Text is UTF-8 with `\n`.
  - Tests never touch the network or a real model.
- Only modules under `chronicler/ui/` import PySide6. Nothing outside `chronicler/ui/` imports from it.
- Every model output is JSON checked against a schema (§14). Every Chronicler call sends its schema as `output_config.format` and validates the answer again. An invalid answer gets `limits.report_corrections` corrections, then `CallFailed("invalid_report")`.
- **Prompts are Phase 5.** This plan adds placeholder files `prompts/Chronicler-<kind>-prompt.md` with one line each: `Placeholder for the Chronicler <kind> call. Phase 5 writes this prompt.` No prompt text is written here.
- **Generated options stay out of the record (§15).** The brief and options of a choice block are stored only in `.git/chronicler/messages.jsonl`. Options that were not chosen never appear in:
  - any model payload,
  - `state.yaml`,
  - a pass record,
  - canon,
  - a chronicle entry,
  - a commit message.

  A denied Genesis sheet is treated the same way.
- **The span is never zero.** An empty span means the Chronicler model chooses it (§10.2).
- **Every world is its own repository.** It lives at `<worlds home>/<id>/`, with the world folder at `worlds/<id>/` and the agent folder at `<worlds home>/.agents/<id>/`. Local files go in `<repo>/.git/chronicler/` (§6).
- **Font.** Every widget uses Verdana (`QFont("Verdana")`, falling back to the system sans-serif).
- **Exact on-screen texts** come from §17 verbatim:
  - "World name cannot be changed"
  - "Thinking..."
  - "Things to change"
  - "Choose time span"
  - "Let the Chronicler decide"
  - "Describe the intervention"
  - "This action will erase the previous step progress. Are you sure?"
  - "Choosing time span duration"
  - "Generating the chronicle for next <span>"
  - "The Chronicler thinks about Fate"
  - the waiting texts of §17.3
  - "Abandoned when the Chronicler was closed."
  - "The Chronicler is still working. Closing abandons the current action. Close anyway?"
- Run tests with `python -m pytest`. UI tests run with `QT_QPA_PLATFORM=offscreen`, which `tests/ui/conftest.py` sets.

## Review Focus

1. The user picks option 1 on an Inquiry block. After the step finishes, none of the texts of options 2–4 appears in any file of the repository, in any commit message, or in any later model payload. → Task 11.
2. The user closes the window while a confirmation block, a decree-cap block or an Explore question waits. The worker thread is released and raises `Stopped`, and nothing is committed or tagged. On the next open, the message reads "Abandoned when the Chronicler was closed." → Tasks 11 and 12.
3. The user undoes the prompt of an Inquiry answer: the message stays, its block shows again with no chosen option, and the world is paused again. Undoing the prompt that paused removes the message. → Tasks 7 and 11.
4. A world name with no letters or digits ("???"), or one whose id is already taken ("Valdoria!" when `valdoria` exists), is refused before any model call. → Tasks 1 and 10.
5. The Chronicler model chooses a span of zero or one beyond `time_scale_limits`. Zero is an invalid answer and gets its correction. A span outside the limits is clamped to them, so the step runs. → Task 8.

## File Structure

```
chronicler/
  config.py     + Limits fields; Settings, load_settings, world_config (load_config removed)
  worlds.py     world_id, list_worlds, clean_unfinished, WorldEntry                    (new)
  gitops.py     + local_dir, reentrant lock in .git/chronicler/, optional remote, init, show, tag_date
  runner.py     + Stopped, stop hook and timings on AgentSession, ChronSession
  tools.py      + RecallTools, RECALL_TOOL_SCHEMAS; "delegate" mode removed
  record.py     + CallRecord timings, PassRecord.moves/.chronicler, debug_entry
  call.py       + progress, stop and call log through CallContext
  tick.py       + App.progress/stop/call_log/hooks/env; TickState.mode/question/moves; run_detail; delegate removed
  step.py       v10: one tick per step, no zero-time decree, no delegate, no confirm callbacks; notes; StepState.span/tick/events
  decree.py     Decree without owners; Answer define/veto; parse_answer removed
  verdict.py    + preflight status "unclear"
  state.py      + last_span, ongoing_shown
  notes.py      + NoteChange, render_notes
  lint.py       + lint_world
  chron.py      ChronEnv, ask, context, KINDS                                          (new)
  narrate.py    boundary_check, end_of_tick, end_of_step, wire                         (new)
  blocks.py     ChoiceBlock, Choice, inquiry_block, confirm_block, cap_block, match_decree (new)
  messages.py   Part, Message, MessageLog                                              (new)
  actions.py    Intake, intake, choose_span, write_note, check_span, run_observe, run_intervene (new)
  explore.py    Route, route, recall, run_explore                                      (new)
  world.py      SHEET_SCHEMA, check_sheet, validate_world_yaml, notes_lines            (new)
  genesis.py    Premise, GenesisFlow, GenesisFailed                                    (new)
  session.py    WorldSession, Status, status_line, Rejected, UndoNotice                (new)
  __main__.py   runs chronicler.ui.app.main                                            (new)
  ui/
    __init__.py
    texts.py        waiting_text, span_words, header_text
    runner.py       Runner: worker thread, signals, blocking ask, stop
    app.py          main, MainWindow, StartMenu, LoadWorld
    genesis_view.py GenesisView
    world_view.py   WorldView, ChroniclePanel, MessageView, StatusArea
    actions_view.py NextActions, SpanInput, ChoiceBlockWidget, QuestionWidget
    debug_view.py   DebugDialog
prompts/        + Chronicler-<kind>-prompt.md placeholders
pyproject.toml  + PySide6; dev: pytest-qt; gui-scripts chronicler
tests/
  conftest.py   + prompts fixture (ROLE= lines, chronicler kinds), app fixture moved here
  fakes.py      + chron responses in scripted_agent, chron_json, chron_defaults, Asker
  test_worlds.py test_chron.py test_narrate.py test_blocks.py test_messages.py test_actions.py
  test_explore.py test_genesis.py test_session.py
  ui/conftest.py ui/fake_session.py ui/test_texts.py ui/test_app.py ui/test_genesis_view.py
  ui/test_world_view.py ui/test_actions_view.py ui/test_debug_view.py
```

---

### Task 1: Settings, worlds home and git for one repository per world (§6, §10.2, §14)

**Files:**
- Modify: `chronicler/config.py`, `chronicler/gitops.py`, `tests/test_config.py`, `tests/test_gitops.py`
- Create: `chronicler/worlds.py`, `tests/test_worlds.py`

**Interfaces:**
- Produces in `config.py`:
  - New `Limits` fields:

    | Field | Value |
    |---|---|
    | `genesis_questions` | 3 |
    | `genesis_corrections` | 1 |
    | `choice_options` | 3 |
    | `option_chars` | 200 |
    | `brief_sentences` | 3 |
    | `explore_questions` | 1 |
    | `confirm_preflights` | 1 |
    | `ongoing_shown` | 7 |
    | `load_rows` | 5 |

  - `PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"`.
  - `@dataclass(frozen=True) Settings`: `worlds_home: Path`, `branch="master"`, `remote="origin"`, `models`, `effort`, `prompts_dir=PROMPTS_DIR`, `limits`.
  - `load_settings(path: Path | None = None) -> Settings`:
    - The path is `path`, else `$CHRONICLER_CONFIG`, else `~/.chronicler/chronicler.toml`.
    - A missing file gives the defaults, with `worlds_home = ~/Chronicler/worlds`.
    - TOML tables are `[app]` (`worlds_home`, `branch`, `remote`, `prompts_dir`), `[models]`, `[effort]` and `[limits]`.
    - Unknown limit or role keys raise `ValueError`, as `load_config` did.
  - `world_config(s: Settings, world_id: str) -> AppConfig`: `repo = worlds_home/world_id`, `agent = worlds_home/".agents"/world_id`, `world = world_id`; the rest is copied from `s`.
  - `load_config` is removed and its tests are replaced.
- Produces in `gitops.py`:
  - `Repo.local_dir -> Path`: `<main>/.git/chronicler`, created on first use.
  - `Repo.lock()`:
    - The lock file is `local_dir/"lock"`.
    - It is reentrant for the same `Repo` instance: nested `with repo.lock()` only counts depth, and the file goes when the outer block exits.
    - A second `Repo` instance on the same folder raises `LockError`.
  - `Repo.has_remote() -> bool`: `self.remote` is listed by `git remote`.
  - Without a remote, `fetch`, `push_prompt` and every push in `rewind` do nothing, and `guard()` skips the fetch and the remote comparison.
  - `Repo.init(main: Path, agent: Path, branch: str = "master") -> Repo` (classmethod): `git init -b <branch>` in `main` (created) and `local_dir`. No commit yet.
  - `Repo.show(ref: str, path: str) -> str | None`: `git show <ref>:<path>`, `None` when missing.
  - `Repo.tag_date(tag: str) -> str`: the committer date of the tag's commit, `YYYY-MM-DD`.
- Produces in `worlds.py`:
  - `world_id(name: str) -> str`: lower case, every run of characters that are not `str.isalnum()` becomes `-`, and leading and trailing `-` are stripped. An empty result raises `ValueError("the world name needs a letter or digit")`.
  - `@dataclass WorldEntry`: `id: str`, `name: str`, `date: str`, `changed: str`.
  - `list_worlds(s: Settings) -> list[WorldEntry]`:
    - Covers each folder of `worlds_home` except `.agents` that is a git repository with a `P-0001` tag.
    - `name` comes from `world.yaml` and `date` from `state.yaml`, both read with `Repo.show` at the highest live `P-` tag. `changed` is that tag's `tag_date`.
    - Newest `changed` first. It reads only: no lock, no guard.
  - `GENESIS_MARKER = "genesis-in-progress"` (a file in `local_dir`).
  - `clean_unfinished(s: Settings) -> list[str]`: deletes each world folder holding `.git/chronicler/genesis-in-progress`, and its agent folder. Returns their ids. Read-only files are made writable before deletion (Windows).

- [ ] **Step 1: Write the failing tests**

```python
def test_settings_defaults_and_file(tmp_path, monkeypatch):
    monkeypatch.setenv("CHRONICLER_CONFIG", str(tmp_path / "none.toml"))
    s = load_settings()
    assert s.worlds_home == Path.home() / "Chronicler" / "worlds" and s.remote == "origin"
    p = tmp_path / "c.toml"
    p.write_text('[app]\nworlds_home="W"\n[limits]\nongoing_shown=5\n', encoding="utf-8")
    s = load_settings(p)
    c = world_config(s, "valdoria")
    assert (c.repo, c.agent, c.world) == (Path("W/valdoria"), Path("W/.agents/valdoria"), "valdoria")
    assert c.limits.ongoing_shown == 5
    p.write_text('[limits]\nnope=1\n', encoding="utf-8")
    with pytest.raises(ValueError):
        load_settings(p)

@pytest.mark.parametrize("name,id", [("Valdoria", "valdoria"), ("The Grey  Isles!", "the-grey-isles"),
                                     ("Ведьмак 3", "ведьмак-3")])
def test_world_id(name, id):
    assert world_id(name) == id

def test_world_id_needs_letters():
    with pytest.raises(ValueError):
        world_id("???")

def test_no_remote_guard_and_push(tmp_path, world, git_env):
    r = Repo.init(tmp_path / "w", tmp_path / ".agents/w")
    shutil.copytree(world, r.main / "worlds/testia")
    r.commit_main("genesis"); r.tag_prompt(1); r.push_prompt(1); r.setup_agent_folder()
    assert not r.has_remote() and r.guard().ok

def test_lock_reentrant(repo):
    other = Repo(repo.main, repo.agent)
    with repo.lock():
        with repo.lock():
            pass
        assert (repo.local_dir / "lock").exists()
        with pytest.raises(LockError):
            with other.lock():
                pass
    assert not (repo.local_dir / "lock").exists()

def test_list_and_clean(tmp_path, world, git_env):
    s = Settings(worlds_home=tmp_path)
    done = Repo.init(tmp_path / "testia", tmp_path / ".agents/testia")
    shutil.copytree(world, done.main / "worlds/testia")
    done.commit_main("genesis"); done.tag_prompt(1)
    half = Repo.init(tmp_path / "half", tmp_path / ".agents/half")
    (half.local_dir / GENESIS_MARKER).write_text("", encoding="utf-8")
    (tmp_path / "notes").mkdir()
    assert [(w.id, w.name, w.date) for w in list_worlds(s)] == [("testia", "Testia", "100-01-01")]
    assert clean_unfinished(s) == ["half"] and not (tmp_path / "half").exists()
    assert (tmp_path / "notes").exists()
```

`git_env` is a new conftest fixture holding the git environment settings that the `repo` fixture sets today (the `repo` fixture then uses it). Update the existing lock tests for the new lock path.

- [ ] **Step 2: Run** `python -m pytest tests/test_config.py tests/test_worlds.py tests/test_gitops.py -v`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the interfaces above.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: settings, worlds home, optional remote and a reentrant world lock`.

---

### Task 2: Progress, stop and timings (§7.7, §17.6, §17.7)

**Files:**
- Modify: `chronicler/runner.py`, `chronicler/record.py`, `chronicler/call.py`, `chronicler/tick.py`, `chronicler/step.py`, `tests/test_runner.py`, `tests/test_record.py`, `tests/test_call.py`

**Interfaces:**
- Produces in `runner.py`:
  - `class Stopped(Exception)`. It is not a `CallFailed`, so it is never retried.
  - `AgentSession(..., stop: Callable[[], bool] | None = None)`:
    - `_request` raises `Stopped` before sending when `stop()` is true.
    - New attributes: `started` (UTC ISO, set in `start`) and `model_seconds` (summed wall time inside `client.messages.create`).
- Produces in `record.py`:
  - `CallRecord` gains `started: str = ""`, `seconds: float = 0.0` and `model_seconds: float = 0.0`. The body's usage section adds the line `started <iso>, <seconds> s, model <model_seconds> s`, both to one decimal.
  - `PassRecord` gains:
    - `moves: dict`, default `{"archived": [], "revived": [], "restored": []}`, rendered as `## App moves`;
    - `chronicler: list[dict]`, each `{"call", "started", "seconds", "usage"}`, rendered as `## Chronicler calls`.
  - `debug_entry(rec: CallRecord) -> dict` returns `{"kind": "agent", "name", "role", "mode", "started", "seconds", "model_seconds", "usage": {"input", "output"}, "minimal", "reads": [{"path", "class"}], "written", "merged", "notes"}`.
- Produces in `call.py`:
  - `CallContext` gains `progress: Callable[[dict], None] = lambda e: None`, `stop: Callable[[], bool] = lambda: False` and `call_log: list[dict]` (default empty).
  - Before each call, `run_agent_call` and `run_continuity_call` emit `{"kind": "agent", "role": role, "mode": mode}`. They pass `stop` to the session, fill the timings and append `debug_entry(rec)` to `ctx.call_log`. A failed call appends its entry too, with `"failed": reason`.
- Produces in `tick.py`:
  - `App` gains `progress: Callable[[dict], None] = lambda e: None`, `stop: threading.Event` (a fresh one) and `call_log: list[dict]` (empty). `make_ctx` passes `app.progress`, `app.stop.is_set` and `app.call_log`.
  - `TickState` gains `moves: dict` (as `PassRecord.moves`, round-tripped by `to_dict`/`from_dict`, default when missing) and runtime-only `log_start: int = 0` (`len(app.call_log)` when the tick starts or continues).
  - `start_tick` records archived ids (from `archive_sweep`) and restored revival ids in `ts.moves`. `apply_verdict` adds approved revivals to `ts.moves["revived"]`.
  - `_pass_record` copies `ts.moves`, and takes `chronicler` from `app.call_log[ts.log_start:]` entries with `kind == "chronicler"`. `end_tick` appends `{"kind": "moves", **ts.moves}` to `app.call_log`.
- Produces in `step.py`: the step raises `Stopped` before starting its tick when `app.stop.is_set()`.

- [ ] **Step 1: Write the failing tests**

```python
def test_stop_before_request(world):
    box = ToolBox("factions", world, [], "tick", Limits())
    client = FakeClient([])
    s = AgentSession(client, "m", "ROLE=factions", box, Limits(), stop=lambda: True)
    with pytest.raises(Stopped):
        s.start("brief")
    assert client.calls == []

def test_call_timings_progress_and_log(ctx):
    events = []
    ctx.progress = events.append
    ctx.client = FakeClient(scripted_agent({"factions": quiet_with()}))
    rec = run_agent_call(ctx, "factions", {"mode": "tick"}, ["factions/karth.md"], [])
    assert events == [{"kind": "agent", "role": "factions", "mode": "tick"}]
    assert rec.started and rec.seconds >= rec.model_seconds >= 0
    assert ctx.call_log[-1]["name"] == rec.name and ctx.call_log[-1]["merged"] == ["factions/karth.md"]

def test_record_moves_and_timing(world):
    p = Period(WorldDate(100, 1, 1), WorldDate(110, 1, 1))
    rec = PassRecord(1, p, "", "", [_call("T1-1-factions", "factions", [])],
                     moves={"archived": ["old"], "revived": [], "restored": ["velm"]},
                     chronicler=[{"call": "end_of_tick", "started": "x", "seconds": 1.0,
                                  "usage": {"input": 1, "output": 2}}])
    text = render_record(rec)
    assert "## App moves" in text and "restored" in text and "## Chronicler calls" in text
    assert "started " in text and " s, model " in text

def test_stop_before_tick(app):
    app.client = FakeClient(scripted_agent(quiet_all()))
    app.stop.set()
    with pytest.raises(Stopped):
        run_step(app, Span(years=40))
    assert app.repo.call_branches() == []
```

- [ ] **Step 2: Run** `python -m pytest tests/test_runner.py tests/test_call.py tests/test_record.py tests/test_step.py -v`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the interfaces above.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: progress events, stop flag, call timings and app moves in pass records`.

---

### Task 3: The Chronicler call infrastructure (§15)

**Files:**
- Modify: `chronicler/runner.py`, `chronicler/tools.py`, `chronicler/tick.py`, `tests/conftest.py`, `tests/fakes.py`, `tests/test_tick.py` (the `app` fixture moves to conftest)
- Create: `chronicler/chron.py`, `prompts/Chronicler-<kind>-prompt.md` (one per kind), `tests/test_chron.py`

**Interfaces:**
- Produces in `runner.py`: `ChronSession(client, model: str, system: str, limits: Limits, effort: str | None = None, stop: Callable[[], bool] | None = None, tools: "RecallTools | None" = None)`.
  - `ask(content: str | list[dict], schema: dict | None) -> str` sends one user turn.
  - `reply(text: str) -> str` sends a follow-up turn.
  - Requests are those of `AgentSession`, with these differences:
    - `tools=RECALL_TOOL_SCHEMAS` only when `tools` is set;
    - no inserted first call;
    - `output_config.format` is the JSON schema when one is given.
  - With tools it loops like `AgentSession._loop`, with the same turn limit, cut-off handling, `Stopped` and `CallFailed` behaviour.
  - It keeps `usage`, `turns`, `started` and `model_seconds`.
- Produces in `tools.py`:
  - `RECALL_TOOL_SCHEMAS`: strict schemas for `find(name: str)` and `read_file(path: str)`.
  - `RecallTools(world: Path, index: Index, allow_ticks: bool)`:
    - `find(name) -> str` returns YAML of the `index.find` hits: active records as `{id, name, type, status, path, summary, as_of}` and tombstones as `{id, name, type, fate, epitaph, ended}`.
    - `read_file(path) -> str` allows entity files of domain folders, `canon/`, `technology/` and `chronicle/`, plus `ticks/` when `allow_ticks`. It refuses everything else, including `_archive/`, `state.yaml` and `genesis/`, with `ToolError`.
    - `reads: list[str]` logs each successful read.
- Produces in `chron.py`:
  - `KINDS = ("intake", "span", "boundary", "inquiry_block", "confirm_block", "end_of_tick", "chronicle", "explore_route", "recall", "genesis_turn", "genesis_world", "genesis_entities", "genesis_fix")`.
  - `@dataclass ChronEnv`: `client`, `models: dict`, `effort: dict`, `prompts_dir: Path`, `limits: Limits`, `progress: Callable[[dict], None]`, `stop: Callable[[], bool]`, `call_log: list[dict]`. `App.env -> ChronEnv` is a property in `tick.py`.
  - `prompt_path(prompts_dir: Path, kind: str) -> Path` gives `Chronicler-<kind>-prompt.md`.
  - `ask(env: ChronEnv, kind: str, payload: dict, schema: dict, *, check: Callable[[dict], list[str]] | None = None, images: list[tuple[str, bytes]] = (), tools: RecallTools | None = None) -> dict`:
    1. Emit `{"kind": "chronicler", "call": kind}`.
    2. The first user content is the text `Your input:\n\n```yaml\n<dump_yaml(payload)>```\n` followed by one base64 `image` block per image, typed by its media type.
    3. Parse the answer with `report.parse_report`, validate it against `schema` with jsonschema, then run `check`.
    4. Errors get `env.limits.report_corrections` replies of the form `Your answer is invalid. Fix these errors and return the whole JSON answer:\n- ...`, then `CallFailed("invalid_report", ...)`.
    5. Append `{"kind": "chronicler", "call": kind, "started", "seconds", "model_seconds", "usage": {"input", "output"}}` to `env.call_log`, failed or not. A failure adds `"failed": reason`.
    6. The model is `env.models["chronicler"]`.
  - `context(world: Path) -> dict` returns `{"world": <world.yaml>, "world_notes": <text>, "state": <state.yaml without paused>, "canon_general": <text>, "recent_chronicle": [<text of the last two chronicle entries by file name order>]}`.
- `tests/conftest.py`:
  - `prompts` fixture: writes `ROLE=<role>` files for every role, as `test_call.py` does today, and `ROLE=chronicler KIND=<kind>` for every `KINDS` entry.
  - `app` fixture: moved from `test_tick.py`, using `prompts`.
- `tests/fakes.py`:
  - `scripted_agent(script)` handles `ROLE=chronicler` calls by `script[f"chronicler:{kind}"](kwargs)`, which returns the list of responses of that call.
  - `chron_json(obj) -> response`: a text response holding `json.dumps(obj)`.
  - `chron_defaults() -> dict`: a quiet answer for every kind.
  - `payload_of(kwargs) -> dict`: the YAML payload of a chronicler call.

- [ ] **Step 1: Write the failing tests**

```python
SCHEMA = {"type": "object", "properties": {"x": {"type": "integer"}}, "required": ["x"],
          "additionalProperties": False}

def test_ask_validates_corrects_and_logs(app):
    app.client = FakeClient(scripted_agent({"chronicler:span": lambda kw: [chron_json({"x": "no"}),
                                                                           chron_json({"x": 3})]}))
    events = []
    app.progress = events.append
    out = ask(app.env, "span", {"q": 1}, SCHEMA, check=lambda d: [] if d["x"] > 0 else ["x: positive"])
    assert out == {"x": 3} and events == [{"kind": "chronicler", "call": "span"}]
    first = app.client.calls[0]
    assert first["output_config"]["format"]["schema"] == SCHEMA and "tools" not in first
    assert payload_of(first) == {"q": 1} and app.call_log[-1]["call"] == "span"

def test_ask_fails_after_correction(app):
    app.client = FakeClient(scripted_agent({"chronicler:span": lambda kw: [chron_json({}), chron_json({})]}))
    with pytest.raises(CallFailed):
        ask(app.env, "span", {}, SCHEMA)
    assert app.call_log[-1]["failed"] == "invalid_report"

def test_image_block(app):
    app.client = FakeClient(scripted_agent({"chronicler:genesis_turn": lambda kw: [chron_json({"x": 1})]}))
    ask(app.env, "genesis_turn", {}, SCHEMA, images=[("image/png", b"\x89PNG")])
    blocks = app.client.calls[0]["messages"][0]["content"]
    assert blocks[1]["type"] == "image" and blocks[1]["source"]["media_type"] == "image/png"

def test_recall_tools_policy(world):
    t = RecallTools(world, build_index(world), allow_ticks=False)
    assert "karth" in t.find("The Grain Kingdom") and t.read_file("factions/karth.md")
    for bad in ("state.yaml", "ticks/0001.md", "_archive/factions/x.md", "../x"):
        with pytest.raises(ToolError):
            t.read_file(bad)
    assert t.reads == ["factions/karth.md"]

def test_context_has_no_pause(app):
    s = load_state(app.main_world); s.paused = {"inquiry": {"question": "q"}}; save_state(app.main_world, s)
    c = context(app.main_world)
    assert "paused" not in c["state"] and c["world"]["name"] == "Testia"

def test_placeholder_prompts_exist():
    for k in KINDS:
        assert "Phase 5" in prompt_path(PROMPTS_DIR, k).read_text(encoding="utf-8")
```

- [ ] **Step 2: Run** `python -m pytest tests/test_chron.py -v`. Expected: FAIL, the module is missing.
- [ ] **Step 3: Implement** `ChronSession`, `RecallTools`, `chron.py`, the placeholder prompts and the fixtures.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: chronicler call infrastructure, recall tools and placeholder prompts`.

---

### Task 4: The engine to v10 (§9.2, §10.5, §10.9, §10.11)

**Files:**
- Modify: `chronicler/verdict.py`, `chronicler/decree.py`, `chronicler/tools.py`, `chronicler/state.py`, `chronicler/notes.py`, `chronicler/tick.py`, `chronicler/step.py`
- Modify tests: `tests/test_decree.py`, `tests/test_inquiry.py`, `tests/test_verdict.py`, `tests/test_tools.py`, `tests/test_state.py`, `tests/test_step.py`, `tests/fakes.py`

**Interfaces:**
- `verdict.py`: the preflight `status` enum gains `"unclear"`.
- `decree.py`:
  - `Decree(text, kind, until, about)` loses `owners`. `validate_decree(d, cal, today) -> list[str]` loses its magic and zero-time arguments.
  - `Answer(kind, text)`: `kind` ∈ {`define`, `veto`}, and `text` is required for both. The veto's text is the chosen option 4.
  - `parse_answer` is removed.
- `tools.py` and `tick.py`: the `"delegate"` mode and `delegate_proposal` are removed.
- `state.py`: `State` gains `last_span: dict | None = None` (`{"years", "months", "days"}`) and `ongoing_shown: list[dict]` (each `{"entity", "what"}`, default empty). Both are saved after `counters`.
- `notes.py`:
  - `@dataclass NoteChange`: `content: str` (the whole new `world_notes.md`) and `summary: str` (one line for the message).
  - `render_notes(notes: list[Note]) -> str`: one `- [id] text (source: src)` line per note, ending with a newline, or `""` when empty.
- `tick.py`:
  - `App` gains `end_of_tick: Callable[[TickState, CallContext], None] | None = None` and `end_of_step: Callable[[StepState], None] | None = None`.
  - `end_tick` calls `app.end_of_tick(ts, ctx)` for a tick (not a zero-time pass) after the date advances and before `save_state`.
  - `_maybe_pause` writes `step.span`, `step.tick` and `step.events` into `paused["step"]`.
  - `war_active` is removed.
- **One tick per step (§10.3, §10.10).** `Limits.tick_years` and `Limits.war_tick_years` are removed, and so are `calendar.split_ticks` and `split_until` with their tests.
  - `_run_ticks` becomes `_run_tick(app, cal, step, mandatory) -> PassRecord | Paused`. It runs one tick over `Period(today, end)`.
  - A `TickFailed` resets `master` to the head before the prompt and raises `StepError(f"{DISPLAY.get(role, 'Continuity')} failed ({reason}); the step was not simulated.")`. In `answer_inquiry` it resets to the pause tag, so the step stays paused.
  - `StepResult` loses `failure` and its `ticks` list becomes `tick: PassRecord | None`.
  - Plan 3 tests about several ticks per step (a failure in the second tick, a decree in the first tick only, war-length ticks) are deleted or rewritten for one tick.
- `step.py`:
  - `StepState` gains `span: dict` (`{"years", "months", "days"}`), `tick: int | None` (set when its tick finishes) and `events: list[dict]` (that tick's events, each `{id, date, summary, importance, caused_by}`).
  - `_finish(app, step, prompt) -> None`:
    1. Set `state.last_span = step.span`.
    2. Call `app.end_of_step(step)` when set.
    3. Commit `[<world>] P<prompt> <date> | end of step`.
    4. Tag and push.

    `run_step`, `run_intervention` and `answer_inquiry` call it instead of tagging directly. It is not called when the step paused, or when the prompt was abandoned.
  - `run_step(app, span: Span, *, note: NoteChange | None = None) -> StepResult`.
  - `run_intervention(app, span: Span, decree: Decree, replaces: list[str], *, note: NoteChange | None = None) -> StepResult`:
    - It runs no preflight; Task 8 does that before calling it.
    - A zero span raises `StepError`, so the zero-time decree branch is gone.
    - It takes the decree id, builds the item with `replaces`, commits `| decree D-<n>` and runs the tick.
  - Notes: right after the guard, both functions write `note.content` to `world_notes.md` and commit `[<world>] P<prompt> <date> | note`. The note is therefore inside the prompt and goes with it on Undo.
  - `answer_inquiry(app, answer: Answer) -> StepResult | Refused`:
    - Its first action emits `{"kind": "phase", "phase": "fate"}`. After the raising agent's revision, or at once for a veto, it emits `{"kind": "phase", "phase": "normal"}`.
    - A `define` is preflighted. `unclear`, `declined` and `needs_confirmation` each reset `master` to the head before the prompt and return `Refused(<status>, verdict.notes)`.
    - A `veto` builds `mandatory_item(id, "veto", answer.text, about, boundary=boundary)` and runs no preflight.
    - The `confirm` argument is gone.
  - `run_zero_pass` stays, for Explore only.

- [ ] **Step 1: Write the failing tests** (replace the zero-time decree, delegate, `parse_answer` and `confirm` tests of Plan 3)

```python
def test_zero_span_refused(app):
    with pytest.raises(StepError):
        run_intervention(app, Span(), Decree("Velm swears fealty.", "instant", None, ["velm"]), [])

def test_note_inside_prompt_and_rewound(app):
    app.client = FakeClient(scripted_agent(quiet_all()))
    note = NoteChange("- [n-01] Name towns in the old tongue. (source: P-0002)\n", "Noted.")
    r = run_step(app, Span(years=1), note=note)
    subjects = app.repo._m("log", "--format=%s", f"P-0001..P-{r.prompt:04d}").splitlines()
    assert any(s.endswith("| note") for s in subjects)
    assert "old tongue" in brief_of([c for c in app.client.calls if role_of(c) == "economy"][0])["world_notes"]
    app.repo.rewind()
    assert read_text(app.main_world / "world_notes.md") == ""

def test_last_span_and_hooks(app):
    seen = []
    app.end_of_tick = lambda ts, ctx: setattr(ctx.state, "open_threads", f"after {ts.tick}")
    app.end_of_step = lambda step: seen.append((step.tick, step.span))
    app.client = FakeClient(scripted_agent(quiet_all()))
    r = run_step(app, Span(years=60))
    s = load_state(app.main_world)
    assert s.last_span == {"years": 60, "months": 0, "days": 0} and s.open_threads == "after 1"
    assert seen == [(1, {"years": 60, "months": 0, "days": 0})] and r.tick.period.end == WorldDate(160, 1, 1)

def test_failed_tick_abandons_prompt(app):
    head, live = app.repo.head(), app.repo.live_prompts()
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": lambda f, kw: [response(stop="refusal")]}))
    with pytest.raises(StepError, match="Economy failed"):
        run_step(app, Span(years=10))
    assert app.repo.head() == head and app.repo.live_prompts() == live

def test_unclear_answer_stays_paused(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    run_step(app, Span(years=10))
    live = app.repo.live_prompts()
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": continuity_with(
        preflight={"status": "unclear", "conflicts": []})}))
    r = answer_inquiry(app, Answer("define", "Maybe clans, maybe kings?"))
    assert r == Refused("unclear", "") and load_state(app.main_world).paused is not None
    assert app.repo.live_prompts() == live

def test_veto_uses_chosen_text_and_fate_phase(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    run_step(app, Span(years=10))
    events = []
    app.progress = events.append
    answer_inquiry(app, Answer("veto", "The highlands stay without a lord this year."))
    assert first_brief(app.client, "culture")["mandatory"][-1]["text"] == \
        "The highlands stay without a lord this year."
    assert events[0] == {"kind": "phase", "phase": "fate"} and {"kind": "phase", "phase": "normal"} in events

def test_paused_step_keeps_span_ticks_events(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    r = run_step(app, Span(years=10))
    assert r.paused["step"]["span"] == {"years": 10, "months": 0, "days": 0} and r.paused["step"]["tick"] is None
```

`raise_once` moves from `tests/test_inquiry.py` to `tests/fakes.py`, and its delegate branch is dropped.

- [ ] **Step 2: Run** `python -m pytest tests/test_step.py tests/test_decree.py tests/test_inquiry.py -v`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the interfaces above. Delete the code and tests of the removed features.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: engine to v10 (no zero-time decree, no delegate, unclear answers, notes in the prompt)`.

---

### Task 5: Boundary comparison, end of tick and the chronicle entry (§7.5, §7.8, §10.3, §11)

**Files:**
- Create: `chronicler/narrate.py`, `tests/test_narrate.py`

**Interfaces:**
- Consumes: `chron.ask`, `chron.context`, `App` hooks, `StepState`, `TickState`, `canon_ids`, `parse_canon`.
- Produces:
  - `boundary_check(app, rec: CallRecord) -> list[dict]`:
    - Makes no call and returns `[]` when `canon/general.md` has no boundary lines.
    - Otherwise it asks `"boundary"` with `{"context", "report": {"events", "inquiries", "log"}, "boundaries": [{"id", "text"}]}`.
    - Schema `{"trips": [{"question", "boundary"}]}`. `check` requires each `boundary` to be a listed id.
    - Returns `trips`.
  - `end_of_tick(app, ts: TickState, ctx: CallContext) -> None`:
    - Asks `"end_of_tick"` with:
      - `context`
      - `period`
      - `events`: `ts.events`
      - `verdict_notes`: `ts.verdict["notes"]` or `""`
      - `texture_pool`
      - `ongoing`: every `ongoing` item of active entities, as `{"entity", "name", "what", "since"}`
    - Schema `{"digest", "open_threads", "texture": [event ids], "used_texture": [event ids], "ongoing_shown": [{"entity", "what"}]}`. `check` requires:
      - `texture` ids are in `ts.events`;
      - `used_texture` ids are in the pool;
      - `ongoing_shown` items are among `ongoing`, at most `limits.ongoing_shown`.
    - Then it sets `last_tick_digest` and `open_threads`, adds each texture id as `{"event", "summary", "added_tick": ts.tick}`, and calls `use_texture(used_texture)`.
    - `ongoing_shown` becomes every ongoing item when there are at most `limits.ongoing_shown`, else the model's list.
  - `end_of_step(app, step: StepState) -> None`:
    - Asks `"chronicle"` with:
      - `context`
      - `span`: `step.span`
      - `tick`: `{tick, period, digest}` from the pass record of `step.tick`
      - `events`: `step.events`
      - `texture_pool`
      - `narration`
    - Schema `{"title", "narrative", "facts_used": [ids]}`. `check`: every id in `facts_used` is in `step.events`, in the index (active or tombstone) or in `canon_ids`.
    - Writes `chronicle/P-<prompt:04d>-<date>.md`: frontmatter `{prompts: step.prompts, tick: step.tick, title, facts_used}`, then the narrative. `<prompt>` is `step.prompts[-1]` and `<date>` is `state.date`.
  - `chronicle_text(world: Path, prompt: int) -> str | None`: the narrative body of that prompt's entry.
  - `wire(app) -> None`: sets `app.boundary_check`, `app.end_of_tick` and `app.end_of_step` to the three functions above with `app` bound (`functools.partial(fn, app)`), matching the hook signatures of Task 4.

- [ ] **Step 1: Write the failing tests**

```python
def test_boundary_trip_pauses(app):
    wire(app)
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "chronicler:boundary": trip_on("population", "b-1", "Who holds the passes?")}))
    r = run_step(app, Span(years=10))
    assert r.paused["inquiry"]["agent"] == "population" and r.paused["inquiry"]["boundary"] == "b-1"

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
```

`trip_on(role, boundary, question)` returns a script that reports one trip only for the report of `role`. `EVT_ECO` is `evt-T1-eco-1` with importance 2. Both live in `tests/test_narrate.py`.

- [ ] **Step 2: Run** `python -m pytest tests/test_narrate.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `chronicler/narrate.py`.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: boundary comparison, tick digest and status items, chronicle entries`.

---

### Task 6: Choice blocks (§10.5, §10.9, §17.5)

**Files:**
- Create: `chronicler/blocks.py`, `tests/test_blocks.py`

**Interfaces:**
- Produces:
  - `@dataclass ChoiceBlock`: `kind: str` (`inquiry`, `confirm` or `cap`), `brief: str`, `options: list[str]` (exactly `limits.choice_options`), `ids: list[str]` (decree ids for `cap`, else empty), `error: str = ""`. `to_dict()` and `from_dict()`.
  - `@dataclass Choice`: `option: int` (1–4), `text: str`. For options 2–4, `text` is the option's text.
  - `choice_error(c: Choice) -> str | None`: `"Write your answer, or pick another option."` when option 1 has blank text, else `None`.
  - `check_block(brief: str, options: list[str], limits: Limits) -> list[str]`:
    - The brief has at most `limits.brief_sentences` sentences (a sentence ends at `.`, `!` or `?` followed by a space or the end) and ends with `?`.
    - There are exactly `limits.choice_options` options, each 1 to `limits.option_chars` characters, all different.
  - `inquiry_block(app, paused: dict) -> ChoiceBlock`:
    - Asks `"inquiry_block"` with `{"context", "question", "boundary": <id and text of the boundary line>, "lead_up": paused["lead_up"], "event": <raising event summary or "">}`.
    - Schema `{"brief", "definitions": [2 strings], "does_not_happen": str}`. Options are `[*definitions, does_not_happen]`. `check` is `check_block`.
  - `confirm_block(app, decree: Decree, verdict: Verdict) -> ChoiceBlock`:
    - Asks `"confirm_block"` with `{"context", "decree": {"text", "kind", "until", "about"}, "conflicts": [{"id", "text"} for canon ids, else {"id": c, "text": ""}], "notes": verdict.notes}`.
    - Schema `{"brief", "versions": [2 strings], "withdraw": str}`. Options are `[*versions, withdraw]`.
  - `cap_block(decree: Decree, lines: list[CanonLine], limits: Limits) -> ChoiceBlock`:
    - Code only, no model call.
    - The brief is `f"The world already holds {len(lines)} standing decrees, the most it can keep. Which one does this decree give way to?"`.
    - The options are the texts of up to `limits.choice_options` lines with the largest `len(set(line.about) & set(decree.about))`. Ties go to the earlier line. `ids` are their ids.
    - A cap block has fewer than three options only when the cap is configured below 3. It is not passed through `check_block`.
  - `match_decree(text: str, lines: list[CanonLine]) -> str | None`: a case-insensitive exact id (`d-4`), else the id of the only line whose text contains `text` (case-insensitive, at least 3 characters), else `None`.

- [ ] **Step 1: Write the failing tests**

```python
LIM = Limits()

@pytest.mark.parametrize("brief,opts,ok", [
    ("The clans stir. Who rules the highlands?", ["a", "b", "c"], True),
    ("One. Two. Three. Who rules?", ["a", "b", "c"], False),
    ("Who rules the highlands.", ["a", "b", "c"], False),
    ("Who rules?", ["a", "a", "c"], False),
    ("Who rules?", ["a", "b", "x" * 201], False),
    ("Who rules?", ["a", "b"], False),
])
def test_check_block(brief, opts, ok):
    assert (check_block(brief, opts, LIM) == []) is ok

def test_choice_error():
    assert choice_error(Choice(1, "  ")) and choice_error(Choice(1, "Clans.")) is None
    assert choice_error(Choice(4, "It does not happen.")) is None

def test_cap_block_and_match():
    lines = [CanonLine(f"d-{i}", about, f"Decree number {i}.", f"D-{i}", None)
             for i, about in enumerate([["velm"], ["karth"], ["karth", "velm"], [], ["karth"]], 1)]
    b = cap_block(Decree("Tithes end.", "permanent", None, ["karth"]), lines, LIM)
    assert b.ids == ["d-2", "d-3", "d-5"] and b.brief.endswith("?") and check_block(b.brief, b.options, LIM) == []
    assert match_decree("D-4", lines) == "d-4" and match_decree("number 3", lines) == "d-3"
    assert match_decree("Decree", lines) is None and match_decree("zz", lines) is None

def test_inquiry_block_from_model(app):
    app.client = FakeClient(scripted_agent({"chronicler:inquiry_block": lambda kw: [chron_json(
        {"brief": "The passes empty. Who rules the highlands?", "definitions": ["The clans.", "A king."],
         "does_not_happen": "No one claims them yet."})]}))
    b = inquiry_block(app, {"inquiry": {"question": "Who rules?", "boundary": "b-1", "event": None},
                            "lead_up": ["Snow fell."]})
    assert b.options == ["The clans.", "A king.", "No one claims them yet."]
    assert payload_of(app.client.calls[0])["boundary"]["id"] == "b-1"
```

Check the actual `CanonLine` field order in `canon.py` and adapt the constructor call.

- [ ] **Step 2: Run** `python -m pytest tests/test_blocks.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `chronicler/blocks.py`.
- [ ] **Step 4: Run** the same command. Expected: all pass.
- [ ] **Step 5: Commit** `feat: choice blocks for inquiries, confirmations and the decree cap`.

---

### Task 7: The message log (§17.4)

**Files:**
- Create: `chronicler/messages.py`, `tests/test_messages.py`

**Interfaces:**
- Produces:
  - `@dataclass Part`:
    - `type: str`, one of `text`, `note`, `narrative`, `error`, `failure`, `block`, `question`;
    - `prompt: int | None`;
    - `text: str = ""`;
    - `block: dict | None = None` (a `ChoiceBlock.to_dict()`);
    - `chosen: dict | None = None` (`{"option", "text", "prompt"}`);
    - `reply: str | None = None` (the answer to a `question` part).
  - `@dataclass Message`:
    - `id: int`;
    - `kind: str`, one of `genesis`, `observe`, `intervene`, `explore`;
    - `text: str`;
    - `prompts: list[int]`;
    - `after: int | None` (the highest live prompt when it started);
    - `state: str`, one of `running`, `done`, `failed`, `paused`, `abandoned`;
    - `parts: list[Part]`;
    - `debug: list[dict]`.
  - `ABANDONED = "Abandoned when the Chronicler was closed."`
  - `MessageLog(path: Path)`:
    - Attribute `items: list[Message]`. It loads on construction; a missing file is an empty log.
    - `save()` rewrites the whole file, one JSON object per line, through a temporary file and `os.replace`.
    - `add(kind, text, after) -> Message` gives a new id, state `running`, and saves.
    - `last() -> Message | None`.
    - `prune(live: list[int]) -> None`:
      1. Find the first message whose first prompt is not live, or which has no prompts and whose `after` is not live. Drop it and every later message.
      2. In the kept messages, drop prompt numbers and parts whose `prompt` is not live, and clear `chosen` whose `prompt` is not live.
      3. A message left with an unanswered `block` part becomes `paused`.
    - `abandon_running() -> None`: each `running` message becomes `abandoned` with `parts = [Part("failure", None, ABANDONED)]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_round_trip(tmp_path):
    log = MessageLog(tmp_path / "m.jsonl")
    m = log.add("observe", "Observe: 23 years", after=1)
    m.prompts.append(2); m.parts.append(Part("narrative", 2, "Time passed.")); m.state = "done"
    log.save()
    again = MessageLog(tmp_path / "m.jsonl")
    assert again.items == log.items and again.last().parts[0].text == "Time passed."

def test_prune_undo_answer_and_pause(tmp_path):
    log = MessageLog(tmp_path / "m.jsonl")
    a = log.add("observe", "Observe: 10 years", after=1)
    a.prompts = [2, 3]
    a.parts = [Part("block", 2, block={"kind": "inquiry"}, chosen={"option": 1, "text": "Clans.", "prompt": 3}),
               Part("narrative", 3, "Ten years.")]
    a.state = "done"
    b = log.add("explore", "Who rules?", after=3); b.state = "done"
    log.prune([1, 2])                                  # the answer, P-0003, was undone
    assert [m.id for m in log.items] == [a.id] and a.prompts == [2] and a.state == "paused"
    assert a.parts[0].chosen is None and len(a.parts) == 1
    log.prune([1])                                     # the pause, P-0002, was undone
    assert log.items == []

def test_abandon_running(tmp_path):
    log = MessageLog(tmp_path / "m.jsonl")
    log.add("intervene", "The king dies.", after=1)
    log.abandon_running()
    assert log.last().state == "abandoned" and log.last().parts[0].text == ABANDONED
```

- [ ] **Step 2: Run** `python -m pytest tests/test_messages.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `chronicler/messages.py`.
- [ ] **Step 4: Run** the same command. Expected: all pass.
- [ ] **Step 5: Commit** `feat: the message log of the Chronicle panel`.

---

### Task 8: Observe and Intervene (§10.2, §10.5, §10.11)

**Files:**
- Create: `chronicler/actions.py`, `tests/test_actions.py`

**Interfaces:**
- Consumes: `run_step`, `run_intervention`, `preflight_call`, `zero_pass_state`, `make_ctx`, `decree_cap_lines`, `canon_ids`, blocks, `NoteChange`, `parse_notes`, `validate_notes`, `render_notes`.
- Produces:
  - `@dataclass Intake`: `decree: Decree | None`, `note: str | None`, `replaces_note: str | None`.
  - `intake(app, text: str, *, decree_only: bool = False) -> Intake`:
    - Asks `"intake"` with `{"context", "text", "decree_only"}`.
    - Schema `{"decree": {"text", "kind", "until": str|null, "about": [ids]} | null, "note": {"text", "replaces": str|null} | null}`.
    - `check` requires:
      - at least one of the two (with `decree_only`, the decree, and the note is ignored);
      - `validate_decree` passes;
      - every `about` id is active in the index;
      - `replaces` is an existing note id.
  - `choose_span(app, decree_text: str | None) -> Span`:
    - Asks `"span"` with `{"context", "decree": decree_text, "limits": time_scale_limits}`.
    - Schema `{"years", "months", "days": non-negative ints, "reason"}`. `check` rejects an all-zero span.
    - A span outside the limits is clamped to the nearer limit by code. Emits `{"kind": "span", "years", "months", "days"}`.
  - `span_words(span: Span) -> str`: the non-zero parts as `"<n> year(s)"`, `"<n> month(s)"`, `"<n> day(s)"`. Two parts are joined by `" and "`, three by `", "` and then `" and "`. `ui/texts.py` re-exports it.
  - `check_span(app, span: Span) -> str | None`:
    - `"Choose a span longer than zero."` for zero.
    - `f"Choose a span between {min} and {max}."` outside `time_scale_limits`, both written with `span_words`.
    - `None` otherwise.
  - `write_notes(app, notes: list[IntakeNote], prompt: int) -> NoteChange`: no model call (v10 §10.11).
    - Calls `notes.apply_notes(existing, [(text, replaces)], prompt, limits)`: a replacing note keeps the id and place of the note it replaces, any other takes the number above the highest; all get source `P-<prompt:04d>`; the summary is `Noted: <text>` or `Note n-NN replaced: <text>`, joined by spaces.
    - `intake` passes `note_limits: {"max", "chars"}` and its `check` adds `notes.check_wishes`: non-empty text of at most `note_chars`, an existing and unrepeated `replaces`, and at most `notes_max` notes after the additions.
  - `class InputRejected(Exception)` with `message: str`.
  - `@dataclass Outcome`: `result: StepResult`, `note_summary: str | None`, `withdrawn: bool`.
  - `class Declined(Exception)` with `message: str`.
  - `run_observe(app, span: Span | None) -> Outcome`: inside `app.repo.lock()`. Choose the span if it is `None` (emitting the span event), otherwise emit the span event for the user's span. Then `run_step`.
  - `run_intervene(app, text: str, span: Span | None, ask: Callable[[ChoiceBlock], Choice]) -> Outcome`, inside `app.repo.lock()`, in the order of §10.5:
    1. Guard; `StepError` when paused. Run `intake(text)`.
    2. Decree:
       - `preflight_call` on a zero-pass context for prompt `repo.next_prompt()`.
       - `declined` raises `Declined(notes)`. `unclear` raises `InputRejected(notes)`.
       - `needs_confirmation` builds `confirm_block` once, then loops:
         - `choice = ask(block)`; option 4 means withdrawn, so no decree.
         - Otherwise run `intake(choice.text, decree_only=True)`, then preflight once (`limits.confirm_preflights`).
         - `accepted` leaves the loop.
         - `unclear` or `needs_confirmation` sets `block.error = notes` and asks again.
         - `declined` raises `Declined`.
       - The `replaces` are the conflicts that are canon ids.
    3. Cap: for a timed or permanent decree, when `decree_cap_lines` is non-empty, run `cap_block` and `ask`:
       - Options 2–4 map to `ids[option-2]`.
       - Option 1 goes through `match_decree`; `None` sets `block.error = "No standing decree matches that text."` and asks again.
       - The match joins `replaces`.
    4. Span: `choose_span` with the final decree text when `span` is `None`, then emit the span event.
    5. Notes: `write_notes(...)` when intake returned notes.
    6. `run_intervention(app, span, decree, replaces, note=...)`, or `run_step(app, span, note=...)` when there is no decree (withdrawn, or note only).

    `ask` may raise `Stopped`, which propagates. Nothing was committed before step 6.

- [ ] **Step 1: Write the failing tests** (`Asker(*choices)` in `tests/fakes.py` returns the given `Choice`s in order and records each block it was shown)

```python
def test_observe_lets_chronicler_choose_and_clamps(app):
    events = []
    app.progress = events.append
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "chronicler:span": lambda kw: [chron_json({"years": 500, "months": 0, "days": 0, "reason": "quiet"})]}))
    o = run_observe(app, None)
    assert {"kind": "span", "years": 100, "months": 0, "days": 0} in events
    assert o.result.date == "200-01-01"

def test_span_choice_zero_is_corrected(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "chronicler:span": lambda kw: [chron_json({"years": 0, "months": 0, "days": 0, "reason": ""}),
                                       chron_json({"years": 0, "months": 0, "days": 3, "reason": ""})]}))
    assert run_observe(app, None).result.date == "100-01-04"

def test_check_span(app):
    assert check_span(app, Span()) and check_span(app, Span(years=101)) and check_span(app, Span(days=1)) is None

def test_confirmation_then_cap_then_step(app):
    app.cfg = replace(app.cfg, limits=replace(app.cfg.limits, canon_decrees=1))
    asker = Asker(Choice(2, "The council abolishes tithes."), Choice(2, "Tithes are paid in grain."))
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "continuity": preflights("needs_confirmation", "accepted"),
        "chronicler:intake": intakes(DECREE("Tithes end.", "permanent"), DECREE("The council abolishes tithes.", "permanent")),
        "chronicler:confirm_block": lambda kw: [chron_json({"brief": "Canon says tithes are grain. Abolish them, or change their form?",
            "versions": ["The council abolishes tithes.", "Tithes are paid in silver."], "withdraw": "The council debates; nothing changes."})]}))
    o = run_intervene(app, "Tithes end.", Span(years=1), asker)
    assert [b.kind for b in asker.shown] == ["confirm", "cap"]
    item = first_brief(app.client, "economy")["mandatory"][0]
    assert item["text"] == "The council abolishes tithes." and "d-1" in item["replaces"]
    assert not any("Tithes are paid in silver" in json.dumps(c) for c in app.client.calls[app.client.calls.index(
        next(c for c in app.client.calls if role_of(c) == "chronicler" and kind_of(c) == "confirm_block")) + 1:])

def test_withdraw_observes_and_keeps_note(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "continuity": preflights("needs_confirmation"),
        "chronicler:intake": intakes(DECREE("Dragons rise.", "instant"), note="Name dragons after rivers.")}))
    o = run_intervene(app, "Dragons rise; name them after rivers.", Span(years=1), Asker(Choice(4, "Nothing stirs.")))
    assert o.result.tick and "rivers" in read_text(app.main_world / "world_notes.md")
    assert first_brief(app.client, "economy")["mandatory"] == []

def test_unclear_and_declined_commit_nothing(app):
    head = app.repo.head()
    for status, exc in (("unclear", InputRejected), ("declined", Declined)):
        app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
            "continuity": preflights(status), "chronicler:intake": intakes(DECREE("x y z.", "instant"), note="n")}))
        with pytest.raises(exc):
            run_intervene(app, "x y z", Span(years=1), Asker())
        assert app.repo.head() == head and read_text(app.main_world / "world_notes.md") == ""

def test_stop_while_asking(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "continuity": preflights("needs_confirmation"), "chronicler:intake": intakes(DECREE("Tithes end.", "permanent"))}))
    head = app.repo.head()
    with pytest.raises(Stopped):
        run_intervene(app, "Tithes end.", Span(years=1), Asker(raise_=Stopped()))
    assert app.repo.head() == head and app.repo.live_prompts() == [1]
```

`preflights(*statuses)` (a Continuity script returning the statuses in turn for preflights, quiet for audits), `intakes(*decrees, note=None)`, `DECREE(text, kind)` and `kind_of(kwargs)` go into `tests/fakes.py`.

- [ ] **Step 2: Run** `python -m pytest tests/test_actions.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `chronicler/actions.py`.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: observe and intervene with intake, span choice, confirmation and the decree cap`.

---

### Task 9: Explore (§10.6)

**Files:**
- Create: `chronicler/explore.py`, `tests/test_explore.py`
- Modify: `chronicler/tick.py`

**Interfaces:**
- Produces in `tick.py`:
  - `TickState` gains `mode: str = "tick"` and `question: str | None = None`, both round-tripped. `_brief_and_dossier` builds the brief with `mode=ts.mode` and `question=ts.question`. `run_agents` passes `mode=ts.mode` to `run_agent_call`.
  - `run_detail(app, cal, prompt: int, roles: list[str], question: str) -> PassRecord`:
    1. Run a zero pass with `mode="explore"`.
    2. Audit. On a failed audit, `apply_verdict` serves the revisions, then the audit runs again.
    3. A second failure raises `TickFailed("continuity", "explore_failed", <violation rules>)`.
    4. The record is `ticks/P-<prompt:04d>-explore.md`.
- Produces in `explore.py`:
  - `@dataclass Route`: `path: str`, `question: str`, `owners: list[str]`, `answer: str`, `records: bool`.
  - `route(app, text: str, reply: str | None = None) -> Route`:
    - Asks `"explore_route"` with `{"context", "text", "clarification": reply, "paused": bool}`.
    - Schema `{"path": enum(clarify, unclear, recall, boundary, not_recorded, future, detail), "question", "owners", "answer", "records": bool}`.
    - `check`:
      - `clarify` needs a question and is allowed only without `reply`;
      - `unclear` needs an answer (the one-line explanation) and is allowed only with `reply`;
      - `detail` needs 1–2 domain owners in pipeline order, not `arcana` without magic;
      - `boundary`, `not_recorded` and `future` need an answer.
    - While paused, code turns `detail` into `recall`.
  - `recall(app, text: str, *, newly: list[str] = (), detail_failed: bool = False, records: bool = False) -> str`:
    - Asks `"recall"` with `RecallTools(main_world, index, allow_ticks=records)` and `{"context", "text", "today", "newly_established": newly, "detail_failed": detail_failed}`.
    - Schema `{"answer"}`.
    - Each read is appended as `<UTC iso> recall <path>` to `repo.local_dir/"app.log"`, and the paths as `{"kind": "recall", "reads": [...]}` to `app.call_log`.
  - `@dataclass ExploreOutcome`: `answer: str`, `prompt: int | None`, `gave_up: bool`, `question: str | None` (the clarifying question asked, if any).
  - `run_explore(app, text: str, ask_question: Callable[[str], str]) -> ExploreOutcome`, inside `app.repo.lock()`:
    1. Guard, then `route`.
    2. `clarify` calls `ask_question(q)`, then `route(text, reply)`. An `unclear` route then ends the action with `gave_up=True` and `answer` = its explanation; nothing is recorded.
    3. `boundary`, `not_recorded` and `future` answer with `route.answer`.
    4. `recall` answers with `recall(...)`.
    5. `detail`:
       - Take `prompt = next_prompt()` and `base = head()`, then run `run_detail`.
       - On success, tag and push, then `recall(text, newly=<merged paths>)`.
       - On `TickFailed`, `reset_main(base)` and run `recall(text, detail_failed=True)` with `prompt=None`.

- [ ] **Step 1: Write the failing tests**

```python
def test_recall_path(app):
    app.client = FakeClient(scripted_agent({**chron_defaults(),
        "chronicler:explore_route": routes({"path": "recall"}),
        "chronicler:recall": lambda kw: [response(tool("read_file", {"path": "factions/karth.md"}, "r1"), stop="tool_use"),
                                         chron_json({"answer": "Karth is a grain kingdom."})]}))
    o = run_explore(app, "What is Karth?", lambda q: pytest.fail("no question expected"))
    assert o.answer == "Karth is a grain kingdom." and o.prompt is None
    assert "recall factions/karth.md" in read_text(app.repo.local_dir / "app.log")
    assert app.repo.live_prompts() == [1]

def test_clarify_once_then_give_up(app):
    app.client = FakeClient(scripted_agent({**chron_defaults(),
        "chronicler:explore_route": routes({"path": "clarify", "question": "Which Velm, the hold or the river?"},
                                           {"path": "unclear", "answer": "Still unclear what you ask."})}))
    asked = []
    o = run_explore(app, "Tell me about Velm.", lambda q: asked.append(q) or "both")
    assert asked == ["Which Velm, the hold or the river?"] and o.answer == "Still unclear what you ask." and o.gave_up

def test_detail_tags_and_marks_new(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "chronicler:explore_route": routes({"path": "detail", "owners": ["population"]}),
        "chronicler:recall": lambda kw: [chron_json({"answer": f"New: {payload_of(kw)['newly_established']}"})]}))
    o = run_explore(app, "What do people eat in Karth City?", lambda q: "")
    assert o.prompt == 2 and app.repo.live_prompts() == [1, 2]
    assert (app.main_world / "ticks/P-0002-explore.md").exists()
    b = first_brief(app.client, "population")
    assert b["mode"] == "explore" and b["question"] == "What do people eat in Karth City?"

def test_detail_fails_twice_resets(app):
    head = app.repo.head()
    bad = {"violations": [{"agent": "population", "file": "population/karth-city.md", "rule": "r", "stands": "s", "fix": "f"}]}
    app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "continuity": continuity_with(audit=bad),
        "chronicler:explore_route": routes({"path": "detail", "owners": ["population"]})}))
    o = run_explore(app, "What do people eat?", lambda q: "")
    assert o.prompt is None and app.repo.head() == head
    assert payload_of([c for c in app.client.calls if kind_of(c) == "recall"][-1])["detail_failed"] is True

def test_paused_forces_recall(app):
    s = load_state(app.main_world); s.paused = {"inquiry": {}}; save_state(app.main_world, s)
    app.repo.commit_main("pause"); app.repo.tag_prompt(2)
    app.client = FakeClient(scripted_agent({**chron_defaults(),
        "chronicler:explore_route": routes({"path": "detail", "owners": ["population"]})}))
    assert run_explore(app, "What do people eat?", lambda q: "").prompt is None
```

`routes(*partials)` fills the missing route fields with defaults and returns them in turn.

- [ ] **Step 2: Run** `python -m pytest tests/test_explore.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `run_detail` and `chronicler/explore.py`.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: explore with clarification, recall and detail`.

---

### Task 10: Genesis (§5, §10.8, §17.2)

**Files:**
- Create: `chronicler/world.py`, `chronicler/genesis.py`, `tests/test_genesis.py`
- Modify: `chronicler/lint.py`, `tests/test_lint.py`

**Interfaces:**
- Produces in `lint.py`: `lint_world(world: Path, limits: Limits) -> list[LintError]`. It applies the parse, entity, duplicate, link, date, tech and canon-cap rules to every file of the world folder, and the path rule through `policy.normalize_path`. There are no write-area, mode or `as_of` rules. Paths outside the §6 layout are errors.
- Produces in `world.py`:
  - `SHEET_SCHEMA` has these fields:
    - `name`, `tone`;
    - `magic` ∈ {none, low, medium, high};
    - `magic_notes`, `prolog`;
    - `world_notes`: [str];
    - `calendar`: `{months: [{name, days}], seasons: [{name, months: [month names]}], start_date}`.
  - `check_sheet(sheet: dict, name: str, limits: Limits) -> list[str]`:
    - `sheet["name"] == name`;
    - `Calendar.from_world({"calendar": ...})` works and `start_date` is a valid date in it;
    - every season month exists;
    - world notes respect `notes_max` and `note_chars`;
    - the prolog is non-empty.
  - `validate_world_yaml(data: dict, sheet: dict) -> list[str]`:
    - The fields of §5 are present.
    - `time_scale_limits.min` and `max` parse as spans, `min` is not zero and `min <= max`.
    - `name`, `tone`, `magic`, `magic_notes`, `prolog`, `start_date` and `calendar` equal the sheet's.
  - `notes_lines(world_notes: list[str]) -> str`: renders `- [n-01] text (source: P-0001)` lines with `render_notes`.
- Produces in `genesis.py`:
  - `@dataclass Premise`: `name: str`, `description: str`, `image: tuple[str, bytes] | None` (media type and bytes).
  - `@dataclass Question`: `text: str`. `@dataclass Sheet`: `data: dict`.
  - `class GenesisFailed(Exception)`, with a message for the user.
  - `GenesisFlow(settings: Settings, client, progress: Callable[[dict], None], stop: threading.Event)`. Its `env` is a `ChronEnv` from the settings, with its own `call_log`.
    - `start(p: Premise) -> Question | Sheet`:
      - `ValueError` for an empty name or description, a name `world_id` rejects, or an id that exists in `worlds_home`.
      - Otherwise asks `"genesis_turn"`.
    - `answer(text: str) -> Question | Sheet`: `ValueError` for blank text.
    - `deny(changes: str) -> Question | Sheet`: `ValueError` for blank text. The question count starts again.
    - `genesis_turn`:
      - Payload `{"name", "description", "qa": [{"question", "answer"}], "changes": [str], "may_ask": bool}`, plus the image.
      - `may_ask` is false once the round has `limits.genesis_questions` questions.
      - Schema `{"question": str|null, "sheet": SHEET|null}`. `check` requires exactly one of them, a sheet when `may_ask` is false, and `check_sheet` on a sheet.
      - No denied sheet is ever part of a payload.
    - `confirm() -> str`: the world id. It works through these steps, then deletes the marker and returns:
      1. Run `clean_unfinished`, then `Repo.init` and write the marker.
      2. Ask `"genesis_world"` with `{premise, qa, changes, sheet}` and the image.
         - Schema `{"files": [{"path", "content"}]}`.
         - `check` requires exactly these paths: `world.yaml`, `state.yaml`, the 8 `canon/*.md` of §6 and the 7 `technology/*.yaml`.
         - `world.yaml` must pass `validate_world_yaml`, `state.yaml` must have `date == start_date`, and the canon must parse within its caps.
      3. Write the files and `world_notes.md` from `notes_lines`.
      4. Ask `"genesis_entities"` with `{sheet, files: <the world files>}`. Schema `{"files": [...]}`, where `check` allows only entity files of domain folders, each passing `validate_entity`.
      5. Write them and run `lint_world`. Errors go to one `"genesis_fix"` call (`{"errors", "files": <current text of the named files>}`), whose files replace them. Then lint again.
      6. Commit `[<id>] P1 <start> | genesis files`, then `setup_agent_folder`.
      7. Run one Continuity audit through `run_continuity_call(ctx, brief, "audit", changed_domains=DOMAIN_ROLES, roles_in_pass=list(DOMAIN_ROLES), mandatory_ids=set())`. The brief is `build_continuity_brief("audit", world_notes=..., packet={"pass": "P1", "period": None, "mandatory": [], "calls": [], "pending": [], "index": <all records>, "findings": {}, "genesis": True})`.
      8. Violations get one `"genesis_fix"` with them, then `lint_world`.
      9. Write `genesis/premise.md` (name and description), `genesis/map.<ext>` (if any), `genesis/questions.md` (every Q&A and change, in order) and `genesis/sheet.yaml`.
      10. Write the index, `chronicle/P-0001-<start>.md` (frontmatter `{prompts: [1], tick: None, title: <name>, facts_used: []}`, body = prolog) and `ticks/P-0001-genesis.md` (a `PassRecord` with the audit call).
      11. Commit `[<id>] P1 <start> | genesis`, tag `P-0001`, push.

      Any failure, including a lint still failing after its correction, deletes the world and agent folders and raises `GenesisFailed`. The flow keeps its confirmed sheet, so the UI can go back to it.

- [ ] **Step 1: Write the failing tests** (`SHEET` is a valid sheet for "Valdoria" with the conftest calendar; `WORLD_FILES` and `ENTITY_FILES` build the file lists from the `world` fixture's content)

```python
def test_questions_capped_then_sheet(settings, client_for):
    turns = [{"question": f"Q{i}?", "sheet": None} for i in range(1, 4)] + [{"question": None, "sheet": SHEET}]
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq(*turns)}), print, threading.Event())
    step = flow.start(Premise("Valdoria", "A grain world.", None))
    for _ in range(3):
        assert isinstance(step, Question)
        step = flow.answer("Yes.")
    assert isinstance(step, Sheet)
    assert payload_of(flow.client.calls[-1])["may_ask"] is False

def test_deny_never_sends_old_sheet(settings, client_for):
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq(
        {"question": None, "sheet": SHEET}, {"question": None, "sheet": {**SHEET, "tone": "grim"}})}), print, threading.Event())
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

def test_confirm_creates_world(settings, client_for):
    flow = GenesisFlow(settings, client_for({**quiet_continuity(), "chronicler:genesis_turn": seq({"question": None, "sheet": SHEET}),
        "chronicler:genesis_world": seq({"files": WORLD_FILES}), "chronicler:genesis_entities": seq({"files": ENTITY_FILES})}),
        print, threading.Event())
    flow.start(Premise("Valdoria", "A grain world.", ("image/png", b"\x89PNG")))
    wid = flow.confirm()
    r = Repo(settings.worlds_home / wid, settings.worlds_home / ".agents" / wid)
    w = r.main / "worlds" / wid
    assert r.live_prompts() == [1] and (w / "genesis/map.png").exists() and (w / "ticks/P-0001-genesis.md").exists()
    assert read_text(next((w / "chronicle").glob("P-0001-*.md"))).endswith(SHEET["prolog"] + "\n")
    assert not (r.local_dir / GENESIS_MARKER).exists() and [x.id for x in list_worlds(settings)] == ["valdoria"]

def test_confirm_failure_cleans_up(settings, client_for):
    flow = GenesisFlow(settings, client_for({"chronicler:genesis_turn": seq({"question": None, "sheet": SHEET}),
        "chronicler:genesis_world": seq({"files": []}, {"files": []})}), print, threading.Event())
    flow.start(Premise("Valdoria", "A grain world.", None))
    with pytest.raises(GenesisFailed):
        flow.confirm()
    assert not (settings.worlds_home / "valdoria").exists() and not (settings.worlds_home / ".agents/valdoria").exists()
```

`settings`, `existing_world` (a finished `testia` world in the home), `client_for`, `seq` and `quiet_continuity` are fixtures and helpers in `tests/test_genesis.py` and `tests/fakes.py`.

- [ ] **Step 2: Run** `python -m pytest tests/test_genesis.py tests/test_lint.py -v`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** `lint_world`, `chronicler/world.py` and `chronicler/genesis.py`.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: genesis with questions, the world sheet, files, checks and audit`.

---

### Task 11: The world session (§17.3, §17.4, §17.7)

**Files:**
- Create: `chronicler/session.py`, `tests/test_session.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `class SessionError(Exception)`.
  - `@dataclass Status`: `line: str`, `ongoing: list[str]` (`"<entity name>: <what>"`), `paused: bool`, `can_undo: bool`, `busy: bool`.
  - `status_line(name: str, date: str, last_span: dict | None) -> str`:
    - Always `f"{name} Year {Y}"`.
    - Then `f" Month {M}"` when `months` or `days` is non-zero.
    - Then `f" Day {D}"` when `days` is non-zero.
    - `M` and `D` are the numbers of the date.
  - `@dataclass Rejected`: `error: str`, `text: str` (unclear Intervene text, back to the input).
  - `@dataclass UndoNotice`: `text: str`, for example `"Undone: Observe: 23 years. The world is back at 3876-01-01; 14 commits removed."`.
  - `WorldSession`:
    - `open(settings, world_id, client, progress) -> WorldSession` (classmethod):
      1. `world_config`, then `Repo`, then `setup_agent_folder` (created when missing).
      2. Enter `repo.lock()` and keep it until `close`.
      3. Guard. A failure releases the lock and raises `SessionError(reason)`; a `LockError` is turned into a `SessionError` too.
      4. Build `App(cfg, repo, client, progress=progress)` and run `narrate.wire(app)`.
      5. Load `MessageLog(repo.local_dir / "messages.jsonl")`, run `prune(live)` and `abandon_running()`.
      6. If the log is empty, add the Genesis message: kind `genesis`, text = name, prompts `[1]`, one `narrative` part with the prolog, state `done`.
    - `close()`, `stop()` (sets `app.stop`), `name`, `messages: MessageLog`, `status() -> Status` and `check_span(span) -> str | None` (`actions.check_span`).
  - Actions: each runs on the calling (worker) thread. It creates its message with `after = live[-1]`, points `app.call_log` at `message.debug`, and saves the log and emits `{"kind": "message", "id": m.id}` after every change.
    - `observe(span: Span | None) -> Message`: text `f"Observe: {span_words(span)}"`, or `"Observe: the Chronicler decides"`.
    - `intervene(text: str, span: Span | None, ask: Callable[[ChoiceBlock], Choice]) -> Message | Rejected`:
      - The message text is the description, then `" — "` and the span words, or `" — the Chronicler decides"`.
      - Each block that `ask` is shown is first appended as a `block` part with `prompt=None`. After the answer its `chosen` is set, and its `prompt` is set to the result prompt when the step tags.
      - `InputRejected` removes the message and returns `Rejected`.
      - `Declined` gives an `error` part and state `failed`.
    - `explore(text: str, ask_question: Callable[[str], str]) -> Message`:
      - A clarifying question becomes a `question` part with its `reply`.
      - The answer becomes a `text` part, with `prompt` set when Detail tagged.
      - `gave_up` gives state `done` with the explanation as text.
    - `answer_inquiry(choice: Choice) -> Message`:
      - Works on the paused last message. Option 4 becomes `Answer("veto", text)`; options 1–3 become `Answer("define", text)`.
      - `Refused` sets the block's `error` to the notes and leaves the state `paused`.
      - Success sets `chosen = {option, text, prompt}`.
    - `undo() -> UndoNotice`: under the lock, guard, then `repo.rewind()`, then `messages.prune(live)`. `SessionError` when only Genesis is live.
  - Results, for every step action:
    - A `note` part (the note summary) comes first when there is one.
    - Then the `narrative` part from `narrate.chronicle_text`.
    - A pause makes `inquiry_block(app, paused)` a `block` part with the pause's prompt, and the state `paused`.
    - A `StepError` or `CallFailed` becomes an `error` part and state `failed`.
    - `Stopped` propagates, and the message stays `running` in the log.

- [ ] **Step 1: Write the failing tests** (fixture `session` opens a `WorldSession` on a home holding the conftest world as `testia`, with remote and prompts set up as in `repo`)

```python
def test_status_line():
    assert status_line("Valdoria", "3899-11-07", None) == "Valdoria Year 3899"
    assert status_line("Valdoria", "3899-11-07", {"years": 23, "months": 0, "days": 0}) == "Valdoria Year 3899"
    assert status_line("Valdoria", "3899-11-07", {"years": 0, "months": 6, "days": 0}) == "Valdoria Year 3899 Month 11"
    assert status_line("Valdoria", "3899-11-07", {"years": 2, "months": 0, "days": 3}) == "Valdoria Year 3899 Month 11 Day 7"

def test_genesis_message_and_lock(session, settings):
    assert session.messages.items[0].kind == "genesis" and session.messages.items[0].state == "done"
    with pytest.raises(SessionError):
        WorldSession.open(settings, "testia", FakeClient([]), print)

def test_observe_message(session):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **narrating("Ten quiet years.")}))
    m = session.observe(Span(years=10))
    assert m.text == "Observe: 10 years" and m.state == "done" and m.parts[-1].text == "Ten quiet years.\n"
    assert any(d["kind"] == "agent" for d in m.debug) and any(d["kind"] == "chronicler" for d in m.debug)

def test_inquiry_options_never_recorded(session):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **narrating("N."),
        "economy": raise_once("economy"), "chronicler:inquiry_block": lambda kw: [chron_json(
            {"brief": "Snow fell. Who rules the highlands?", "definitions": ["SECRET-A rules.", "SECRET-B rules."],
             "does_not_happen": "SECRET-C: nobody."})]}))
    m = session.observe(Span(years=10))
    assert m.state == "paused" and m.parts[-1].block["options"][0] == "SECRET-A rules."
    m = session.answer_inquiry(Choice(1, "The clans rule."))
    assert m.state == "done"
    repo = session.app.repo
    blob = repo._m("log", "-p", "--format=%s%n%b", "--all")
    assert not any(s in blob for s in ("SECRET-A", "SECRET-B", "SECRET-C"))
    later = session.app.client.calls[[kind_of(c) for c in session.app.client.calls].index("inquiry_block") + 1:]
    assert not any("SECRET" in json.dumps(c["messages"]) for c in later)

def test_unclear_answer_keeps_block(session):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **narrating("N."), "economy": raise_once("economy")}))
    session.observe(Span(years=10))
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "continuity": preflights("unclear", notes="Say who rules.")}))
    m = session.answer_inquiry(Choice(1, "maybe?"))
    assert m.state == "paused" and m.parts[-1].block["error"] == "Say who rules." and m.parts[-1].chosen is None

def test_undo_answer_returns_to_pause(session):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **narrating("N."), "economy": raise_once("economy")}))
    session.observe(Span(years=10))
    session.answer_inquiry(Choice(4, "Nobody claims them."))
    notice = session.undo()
    m = session.messages.last()
    assert m.state == "paused" and m.parts[-1].chosen is None and session.status().paused
    assert notice.text.startswith("Undone:")

def test_stop_during_block_abandons(session, settings):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "continuity": preflights("needs_confirmation"), "chronicler:intake": intakes(DECREE("Tithes end.", "permanent"))}))
    with pytest.raises(Stopped):
        session.intervene("Tithes end.", Span(years=1), Asker(raise_=Stopped()))
    session.close()
    again = WorldSession.open(settings, "testia", FakeClient([]), print)
    assert again.messages.last().state == "abandoned" and again.messages.last().parts[0].text == ABANDONED
    assert again.app.repo.live_prompts() == [1]

def test_rejected_intervention_drops_message(session):
    session.app.client = FakeClient(scripted_agent({**quiet_all(), **chron_defaults(),
        "continuity": preflights("unclear", notes="Which king?"), "chronicler:intake": intakes(DECREE("The king dies.", "instant"))}))
    r = session.intervene("The king dies.", Span(years=1), Asker())
    assert r == Rejected("Which king?", "The king dies.") and len(session.messages.items) == 1
```

`narrating(text)` gives `chron_defaults()` with a chronicle answer of `text`. `preflights` gains a `notes` keyword.

- [ ] **Step 2: Run** `python -m pytest tests/test_session.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `chronicler/session.py`.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: world session over the engine with the message log`.

---

### Task 12: Desktop shell: texts, worker, start menu, Load world (§17.1, §17.2)

**Files:**
- Modify: `pyproject.toml` (PySide6 runtime; `pytest-qt` dev; `[project.gui-scripts] chronicler = "chronicler.ui.app:main"`; `packages = ["chronicler", "chronicler.ui"]`)
- Create: `chronicler/__main__.py`, `chronicler/ui/__init__.py`, `chronicler/ui/texts.py`, `chronicler/ui/runner.py`, `chronicler/ui/app.py`, `tests/ui/conftest.py`, `tests/ui/fake_session.py`, `tests/ui/test_texts.py`, `tests/ui/test_app.py`

**Interfaces:**
- Produces in `ui/texts.py`:
  - `WAITING` is a dict from role to the §17.3 text. `"chronicler"`, `"default"` and every non-role event map to "The Chronicler thinks about philosophy...".
  - `waiting_text(event: dict | None, phase: str) -> str`: `"The Chronicler thinks about Fate"` while `phase == "fate"`; otherwise the role of an `agent` event, or the default.
  - `span_words`, re-exported from `actions.py` (Task 8).
  - `header_text(span: Span | None) -> str`: `"Choosing time span duration"` for `None`, else `f"Generating the chronicle for next {span_words(span)}"`.
- Produces in `ui/runner.py`, `Runner(QObject)`:
  - Signals: `progress(dict)`, `finished(object)`, `failed(str)`, `asked(object)`.
  - `start(fn: Callable[[], object]) -> None`: runs `fn` on a `threading.Thread` and emits `finished` with its result, or `failed` with the exception text. `Stopped` emits nothing.
  - `busy: bool`.
  - `ask(obj) -> object`: called on the worker thread. It emits `asked(obj)` and blocks on a `queue.Queue` until `answer(value)`. A stop puts a sentinel, and `ask` raises `Stopped`.
  - `answer(value) -> None`.
  - `stop(set_flag: Callable[[], None]) -> None`: calls `set_flag` and releases a waiting `ask`.
  - `emit_progress(event)`: thread-safe.
- Produces in `ui/app.py`:
  - `main() -> int`:
    1. Load the settings and create the `QApplication`.
    2. Set the font with `app.setFont(QFont("Verdana"))` plus `setStyleSheet("* { font-family: Verdana, sans-serif; }")`.
    3. Run `clean_unfinished`, show `MainWindow` and run the event loop.
    4. Build `anthropic.Anthropic()` through a factory in `runner.py`, `make_client() -> object`, so `ui` does not import `anthropic`.
  - `MainWindow(settings, client_factory, session_factory=WorldSession.open, genesis_factory=GenesisFlow)`: a `QStackedWidget` holding `StartMenu`, `LoadWorld`, `GenesisView` and `WorldView`.
    - `closeEvent`: while a `Runner` is busy, it asks the §17.1 close question. Yes stops, closes the session and accepts; No ignores.
  - `StartMenu`: buttons "New world", "Load world", "Exit".
    - Without `ANTHROPIC_API_KEY` in the environment it shows "Set ANTHROPIC_API_KEY to start." and disables the first two.
  - `LoadWorld`: a list of `list_worlds` rows as `"<name> — <date> (changed <changed>)"`, and "Back".
    - The list's maximum height is `limits.load_rows` rows; it scrolls beyond that.
    - Activating a row opens the world through `session_factory`. A `SessionError` shows its text under the list, and the row stays.
- `tests/ui/fake_session.py`: `FakeSession` implements the `WorldSession` methods used by the UI with canned `Message`s and records calls.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("span,words", [(Span(23), "23 years"), (Span(0, 6), "6 months"), (Span(1), "1 year"),
                                        (Span(29, 2, 3), "29 years, 2 months and 3 days"), (Span(0, 1, 1), "1 month and 1 day")])
def test_span_words(span, words):
    assert span_words(span) == words

def test_waiting_and_header():
    assert waiting_text({"kind": "agent", "role": "conflict"}, "normal") == "The Chronicler thinks about war..."
    assert waiting_text({"kind": "agent", "role": "continuity"}, "normal") == \
        "The Chronicler thinks about the future and the past..."
    assert waiting_text({"kind": "chronicler", "call": "intake"}, "normal") == "The Chronicler thinks about philosophy..."
    assert waiting_text({"kind": "agent", "role": "economy"}, "fate") == "The Chronicler thinks about Fate"
    assert header_text(None) == "Choosing time span duration"
    assert header_text(Span(23)) == "Generating the chronicle for next 23 years"

def test_runner_ask_and_stop(qtbot):
    r = Runner()
    got = []
    r.asked.connect(lambda obj: r.answer(obj * 2))
    r.finished.connect(got.append)
    r.start(lambda: r.ask(21))
    qtbot.waitUntil(lambda: got == [42])
    flag = threading.Event()
    r.asked.disconnect()
    r.start(lambda: r.ask(1))
    qtbot.waitUntil(lambda: r.busy)
    r.stop(flag.set)
    qtbot.waitUntil(lambda: not r.busy)
    assert flag.is_set() and got == [42]

def test_start_menu_without_key(qtbot, monkeypatch, settings):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    w = MainWindow(settings, lambda: None); qtbot.addWidget(w)
    assert not w.start.new_button.isEnabled() and "ANTHROPIC_API_KEY" in w.start.notice.text()

def test_load_world_scrolls_and_font(qtbot, settings, monkeypatch, many_worlds):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    w = MainWindow(settings, lambda: None); qtbot.addWidget(w)
    w.start.load_button.click()
    lst = w.load.list
    assert lst.count() == 7 and lst.maximumHeight() <= lst.sizeHintForRow(0) * 5 + 2 * lst.frameWidth() + 1
    assert QApplication.instance().font().family() == "Verdana" or "Verdana" in QApplication.instance().styleSheet()

def test_close_while_busy_asks(qtbot, settings, monkeypatch):
    w = MainWindow(settings, lambda: None); qtbot.addWidget(w)
    w.runner.busy = True
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)
    ev = QCloseEvent(); w.closeEvent(ev)
    assert not ev.isAccepted()
```

`many_worlds` creates 7 finished worlds in the home folder.

- [ ] **Step 2: Run** `python -m pytest tests/ui -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the files above and install the new dependencies (`pip install -e .[dev]`).
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: desktop shell with start menu, load list, worker thread and texts`.

---

### Task 13: Genesis screens (§17.2)

**Files:**
- Create: `chronicler/ui/genesis_view.py`, `tests/ui/test_genesis_view.py`

**Interfaces:**
- Consumes: `GenesisFlow` (through `genesis_factory`), `Runner`, `Premise`, `Question`, `Sheet`, `GenesisFailed`.
- Produces: `GenesisView(window: MainWindow)` with pages:
  - **Premise:**
    - `name_edit`, with tooltip "World name cannot be changed";
    - `description_edit` (multi-line);
    - `map_button`, which picks PNG, JPEG, GIF or WebP through `QFileDialog` and shows `map_preview`, a scaled `QLabel` pixmap;
    - `send_button`, enabled only while name and description are non-blank;
    - `back_button`.
  - **Thinking:** a label "Thinking...", shown while the runner works.
  - **Question:** the question text, `answer_edit` (Send enabled when non-blank) and Back.
  - **Sheet:** read-only labels for name, tone, magic level, magic notes, prolog, world notes (one per line) and calendar (months with days, seasons, start date), plus `confirm_button` and `deny_button`. Deny shows `changes_edit` at the top, labelled "Things to change", with its own Send (enabled when non-blank).
  - An error from `ValueError` or `GenesisFailed` is shown in red on the page it came from. `GenesisFailed` returns to the Sheet page.
  - Back on any page before Confirm discards the flow and shows the start menu.
  - A successful confirm opens the World screen for the new id.

- [ ] **Step 1: Write the failing tests** (`FakeFlow` scripts the `GenesisFlow` methods; `window` builds a `MainWindow` whose `genesis_factory` returns it)

```python
def test_premise_page(qtbot, window):
    g = window.show_genesis()
    assert g.name_edit.toolTip() == "World name cannot be changed" and not g.send_button.isEnabled()
    g.name_edit.setText("Valdoria"); g.description_edit.setPlainText("A grain world.")
    assert g.send_button.isEnabled()

def test_question_then_sheet_then_deny(qtbot, window, fake_flow):
    fake_flow.steps = [Question("How long are ticks?"), Sheet(SHEET), Sheet({**SHEET, "tone": "grim"})]
    g = window.show_genesis()
    g.name_edit.setText("Valdoria"); g.description_edit.setPlainText("A grain world.")
    g.send_button.click()
    qtbot.waitUntil(lambda: g.current() == "question")
    assert g.question_label.text() == "How long are ticks?"
    g.answer_edit.setPlainText("Default."); g.answer_send.click()
    qtbot.waitUntil(lambda: g.current() == "sheet")
    assert g.sheet_fields["prolog"].text() == SHEET["prolog"]
    g.deny_button.click()
    assert g.changes_label.text() == "Things to change" and g.changes_edit.isVisible()
    g.changes_edit.setPlainText("Grimmer."); g.changes_send.click()
    qtbot.waitUntil(lambda: g.sheet_fields["tone"].text() == "grim")
    assert fake_flow.calls == [("start", "Valdoria"), ("answer", "Default."), ("deny", "Grimmer.")]

def test_thinking_shown(qtbot, window, fake_flow):
    fake_flow.block = threading.Event()
    g = window.show_genesis()
    g.name_edit.setText("V"); g.description_edit.setPlainText("d"); g.send_button.click()
    qtbot.waitUntil(lambda: g.current() == "thinking")
    assert g.thinking_label.text() == "Thinking..."
    fake_flow.block.set()

def test_confirm_failure_returns_to_sheet(qtbot, window, fake_flow):
    fake_flow.steps = [Sheet(SHEET)]; fake_flow.confirm_error = GenesisFailed("Canon too long.")
    g = window.show_genesis()
    g.name_edit.setText("Valdoria"); g.description_edit.setPlainText("x"); g.send_button.click()
    qtbot.waitUntil(lambda: g.current() == "sheet")
    g.confirm_button.click()
    qtbot.waitUntil(lambda: "Canon too long." in g.error_label.text())
    assert g.current() == "sheet"

def test_back_returns_to_start(qtbot, window):
    g = window.show_genesis(); g.back_button.click()
    assert window.stack.currentWidget() is window.start
```

- [ ] **Step 2: Run** `python -m pytest tests/ui/test_genesis_view.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `chronicler/ui/genesis_view.py`.
- [ ] **Step 4: Run** the same command. Expected: all pass.
- [ ] **Step 5: Commit** `feat: genesis screens`.

---

### Task 14: World screen: the Chronicle panel, messages and status (§17.3, §17.4)

**Files:**
- Create: `chronicler/ui/world_view.py`, `tests/ui/test_world_view.py`

**Interfaces:**
- Consumes: `WorldSession` (or `FakeSession`), `Runner`, `texts`, `Message`, `Status`.
- Produces: `WorldView(window, session)`:
  - **`ChroniclePanel`:** a header `QLabel("Chronicle")` over a `QListWidget` with one row per message, showing the message text on one line (elided). It scrolls when needed.
    - The selection drives the `MessageView`. Sending a new message selects it.
    - While the last message is running, its row shows an hourglass: the row's icon text alternates "⏳"/"⌛" every 500 ms on a `QTimer`, and stops when it is no longer running.
  - **`MessageView`:** the selected message's text and its parts, in order:
    - `note`, `narrative` and `text` as paragraphs;
    - `error` and `failure` in red;
    - `question` as the question and the reply;
    - `block` as a `ChoiceBlockWidget` (Task 15). It is read-only when chosen or when this is not the last message; a chosen option is shown checked.
  - **For the last message only:**
    - the header label (`texts.header_text`), visible while an Observe or Intervene message runs;
    - `waiting_label` (`texts.waiting_text`), visible while it runs;
    - `StatusArea`: `status_label` with `Status.line`, then "Ongoing events:" and one label per `Status.ongoing` entry;
    - the `NextActions` block (Task 15), visible when not running.
  - An older selected message shows only its text and parts: no header, waiting text, status or Next actions.
  - `debug_button` on any selected message with parts (Task 16).
  - Progress events update the header, the waiting text and the phase. `{"kind": "message"}` reloads the message from the session.
  - `notice_label` shows an `UndoNotice` under the last message until the next action starts.

- [ ] **Step 1: Write the failing tests**

```python
def test_panel_header_and_selection(qtbot, world_view, fake_session):
    v = world_view
    assert v.panel.header.text() == "Chronicle" and v.panel.list.count() == len(fake_session.messages.items)
    assert v.panel.list.currentRow() == v.panel.list.count() - 1

def test_status_only_on_last(qtbot, world_view, fake_session):
    fake_session.status_value = Status("Valdoria Year 3899 Month 11", ["Karth: famine"], False, True, False)
    world_view.refresh()
    assert world_view.status.status_label.text() == "Valdoria Year 3899 Month 11"
    assert [l.text() for l in world_view.status.ongoing_labels] == ["Karth: famine"]
    world_view.panel.list.setCurrentRow(0)
    assert not world_view.status.isVisible() and not world_view.actions.isVisible()

def test_waiting_header_and_hourglass(qtbot, world_view, fake_session):
    fake_session.block = threading.Event()
    world_view.actions.run_observe(None)
    qtbot.waitUntil(lambda: world_view.header_label.text() == "Choosing time span duration")
    world_view.runner.progress.emit({"kind": "span", "years": 23, "months": 0, "days": 0})
    world_view.runner.progress.emit({"kind": "agent", "role": "factions", "mode": "tick"})
    qtbot.waitUntil(lambda: world_view.waiting_label.text() == "The Chronicler thinks about politics...")
    assert world_view.header_label.text() == "Generating the chronicle for next 23 years"
    world_view.panel.list.setCurrentRow(0)
    qtbot.waitUntil(lambda: world_view.panel.hourglass_text() in ("⏳", "⌛"))
    assert not world_view.waiting_label.isVisible()
    fake_session.block.set()
    qtbot.waitUntil(lambda: world_view.panel.hourglass_text() == "")

def test_older_message_has_no_actions(qtbot, world_view, fake_session):
    world_view.panel.list.setCurrentRow(0)
    assert world_view.actions.isHidden() and world_view.debug_button.isVisible()
```

- [ ] **Step 2: Run** `python -m pytest tests/ui/test_world_view.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `chronicler/ui/world_view.py`.
- [ ] **Step 4: Run** the same command. Expected: all pass.
- [ ] **Step 5: Commit** `feat: world screen with the Chronicle panel, waiting texts and status`.

---

### Task 15: Next actions, the span input and choice blocks (§17.3, §17.5)

**Files:**
- Create: `chronicler/ui/actions_view.py`, `tests/ui/test_actions_view.py`

**Interfaces:**
- Consumes: `WorldView`, `Runner.ask`, `Choice`, `ChoiceBlock`, `check_span`, `UndoNotice`, `Rejected`.
- Produces:
  - **`SpanInput(QWidget)`:**
    - The label "Choose time span", then `years_edit` with "years". `months_edit` and `days_edit` are hidden at first.
    - Clicking (focusing) `years_edit` puts "0" in it when empty and shows `months_edit` ("months"). Clicking `months_edit` does the same and shows `days_edit` ("days").
    - A typed digit replaces a lone "0". Days have no default.
    - The edits accept digits only (`QIntValidator(0, 100000)`).
    - `span() -> Span | None`: `None` while `years_edit` has never been clicked; else years, months and days, with empty fields as 0.
    - `proceed_text() -> str`: "Let the Chronicler decide" while `span()` is `None`, else "Proceed".
  - **`NextActions(QWidget)`:**
    - The title "Next actions" and radio buttons "a) Observe", "b) Intervene", "c) Explore", "d) Undo".
    - While `Status.paused`, only Explore and Undo are enabled. Undo is disabled when `Status.can_undo` is false.
    - Observe shows `SpanInput` with `proceed_button` (its text follows `proceed_text()`) and `back_button`.
      - Proceed runs `session.check_span(span)` when the span is not `None`. An error shows in `span_error` and nothing runs.
      - Otherwise it runs `session.observe(span)` on the runner.
    - Intervene shows "Describe the intervention", `intervene_edit` (Proceed enabled when non-blank) and Back.
      - Proceed shows the same span page, whose Back returns to the description.
      - Proceed there runs `session.intervene(text, span, runner.ask)`.
      - A `Rejected` result returns to the description with `rejected.text` filled in and the error in red.
    - Explore shows `explore_edit` (non-blank), Proceed and Back. It runs `session.explore(text, runner.ask)`. A `str` asked object is a clarifying question, shown as a `QuestionWidget` (question, answer field non-blank, Send) in the message area.
    - Undo opens `QMessageBox.question` with "This action will erase the previous step progress. Are you sure?". Yes runs `session.undo()`; the notice goes to `WorldView.notice_label`.
    - Back always returns to the radio buttons.
  - **`ChoiceBlockWidget(QWidget)`:**
    - Shows the brief, an error label (red, hidden when empty) and four radio buttons. Option 1 has `own_edit` beside it; options 2–4 show the option texts. Then `proceed_button`.
    - Proceed with option 1 and blank text shows `choice_error`'s text and does nothing.
    - Otherwise it emits `chosen(Choice)`.
    - `read_only(chosen: dict | None)` disables everything and checks the chosen option.
  - Routing of asked objects, from `runner.asked` in `WorldView`:
    - A `ChoiceBlock` is shown as a `ChoiceBlockWidget` in the last message; its `chosen` goes to `runner.answer`.
    - A `str` is shown as a `QuestionWidget`; its text goes to `runner.answer`.
    - For a paused last message, the block's `chosen` runs `session.answer_inquiry(choice)` on the runner.

- [ ] **Step 1: Write the failing tests**

```python
def test_span_input_reveal_and_defaults(qtbot):
    s = SpanInput(); qtbot.addWidget(s); s.show()
    assert s.span() is None and s.proceed_text() == "Let the Chronicler decide" and not s.months_edit.isVisible()
    qtbot.mouseClick(s.years_edit, Qt.LeftButton)
    assert s.years_edit.text() == "0" and s.months_edit.isVisible() and not s.days_edit.isVisible()
    qtbot.keyClicks(s.years_edit, "23")
    assert s.years_edit.text() == "23"
    qtbot.mouseClick(s.months_edit, Qt.LeftButton)
    assert s.months_edit.text() == "0" and s.days_edit.isVisible() and s.days_edit.text() == ""
    assert s.span() == Span(23, 0, 0) and s.proceed_text() == "Proceed"

def test_zero_span_error(qtbot, actions, fake_session):
    actions.observe_radio.click()
    qtbot.mouseClick(actions.span_input.years_edit, Qt.LeftButton)
    fake_session.span_error = "Choose a span longer than zero."
    actions.proceed_button.click()
    assert actions.span_error.text() == "Choose a span longer than zero." and fake_session.calls == []

def test_intervene_flow_and_rejection(qtbot, actions, fake_session):
    fake_session.intervene_result = Rejected("Which king?", "The king dies.")
    actions.intervene_radio.click()
    assert actions.intervene_label.text() == "Describe the intervention" and not actions.intervene_proceed.isEnabled()
    actions.intervene_edit.setPlainText("The king dies.")
    actions.intervene_proceed.click()
    actions.proceed_button.click()                     # span left to the Chronicler
    qtbot.waitUntil(lambda: actions.intervene_error.text() == "Which king?")
    assert actions.intervene_edit.toPlainText() == "The king dies."
    assert fake_session.calls[0][:3] == ("intervene", "The king dies.", None)

def test_choice_block_validation(qtbot):
    w = ChoiceBlockWidget(ChoiceBlock("inquiry", "Who rules?", ["A.", "B.", "C."], [], "Say who rules."))
    qtbot.addWidget(w)
    got = []
    w.chosen.connect(got.append)
    assert w.error_label.text() == "Say who rules." and [b.text() for b in w.option_buttons[1:]] == ["A.", "B.", "C."]
    w.option_buttons[0].click(); w.proceed_button.click()
    assert got == [] and w.error_label.text() == "Write your answer, or pick another option."
    w.option_buttons[3].click(); w.proceed_button.click()
    assert got == [Choice(4, "C.")]

def test_undo_dialog(qtbot, actions, fake_session, monkeypatch):
    seen = []
    monkeypatch.setattr(QMessageBox, "question", lambda parent, title, text, *a: seen.append(text) or QMessageBox.No)
    actions.undo_radio.click()
    assert seen == ["This action will erase the previous step progress. Are you sure?"] and fake_session.calls == []

def test_paused_allows_only_explore_and_undo(qtbot, actions, fake_session):
    fake_session.status_value = Status("V Year 1", [], True, True, False)
    actions.refresh()
    assert not actions.observe_radio.isEnabled() and not actions.intervene_radio.isEnabled()
    assert actions.explore_radio.isEnabled() and actions.undo_radio.isEnabled()
```

- [ ] **Step 2: Run** `python -m pytest tests/ui/test_actions_view.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `chronicler/ui/actions_view.py` and connect it to `WorldView`.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: next actions, span input, choice blocks and undo`.

---

### Task 16: Debug view (§17.6)

**Files:**
- Create: `chronicler/ui/debug_view.py`, `tests/ui/test_debug_view.py`

**Interfaces:**
- Consumes: `Message.debug` entries: the `agent` entries of Task 2, the `chronicler` entries of Task 3, `moves`, and the `recall` entries of Task 9.
- Produces:
  - `debug_rows(debug: list[dict]) -> list[list[str]]`, pure. One row per entry, columns `["What", "Mode", "Started", "Seconds", "Model s", "Tokens in/out", "Read", "Extra reads", "Written", "Merged", "Notes"]`:
    - **agent:** What = display name, Read = minimal files joined by `"\n"`, Extra reads = `path (class)` for reads not in the minimal set, Notes = the notes plus `failed: <reason>`.
    - **chronicler:** What = `"Chronicler: <call>"`.
    - **moves:** What = `"App moves"` and Notes = `archived: ..., revived: ..., restored: ...`.
    - **recall:** What = `"Recall"` and Extra reads = the paths.
  - `DebugDialog(message: Message)`: a `QDialog` with a read-only `QTableWidget` filled from `debug_rows`, titled `f"Debug: {message.text}"`. `WorldView.debug_button` opens it for the selected message.

- [ ] **Step 1: Write the failing tests**

```python
def test_debug_rows():
    rows = debug_rows([
        {"kind": "agent", "name": "T1-1-economy", "role": "economy", "mode": "tick", "started": "2026-12-07T10:00:00",
         "seconds": 12.34, "model_seconds": 10.0, "usage": {"input": 100, "output": 20},
         "minimal": ["world.yaml"], "reads": [{"path": "world.yaml", "class": "canon"},
                                              {"path": "factions/velm.md", "class": "foreign"}],
         "written": ["economy/x.md"], "merged": ["economy/x.md"], "notes": [], "failed": "refusal"},
        {"kind": "chronicler", "call": "intake", "started": "s", "seconds": 1.0, "model_seconds": 0.9,
         "usage": {"input": 5, "output": 6}},
        {"kind": "moves", "archived": ["old"], "revived": [], "restored": ["velm"]}])
    assert rows[0][0] == "Economy" and rows[0][3] == "12.3" and rows[0][5] == "100/20"
    assert rows[0][7] == "factions/velm.md (foreign)" and "failed: refusal" in rows[0][10]
    assert rows[1][0] == "Chronicler: intake" and rows[2][10] == "archived: old, revived: , restored: velm"

def test_debug_dialog_opens(qtbot, world_view):
    world_view.panel.list.setCurrentRow(world_view.panel.list.count() - 1)
    world_view.debug_button.click()
    d = world_view.debug_dialog
    assert d.table.columnCount() == 11 and d.windowTitle().startswith("Debug: ")
```

- [ ] **Step 2: Run** `python -m pytest tests/ui/test_debug_view.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `chronicler/ui/debug_view.py`.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: debug view of a message's calls, timings and file moves`.

---

## Spec coverage of this plan

| Spec | Task |
|---|---|
| §5 world id, `prolog`, name immutable | 1, 10 |
| §6 one repository per world, `.git/chronicler/`, agent folder, optional remote, access limited to the open world | 1, 11 |
| §7.5 `ongoing_shown`, `last_span` | 4, 5 |
| §7.7 call timings, app moves, Chronicler calls in pass records | 2 |
| §7.8 chronicle entries, entry 0 | 5, 10 |
| §7.9 / §10.11 notes in an Intervene prompt | 4, 8 |
| §9.2 `unclear`, preflight notes | 4, 8, 11 |
| §10.2 actions, span rules, span choice, intake | 8 |
| §10.3 digest, open threads, texture, boundary comparison | 5 |
| §10.5 confirmation block, decree cap block, no zero-time decree, order of calls | 4, 6, 8 |
| §10.6 Explore with clarification, Recall, Detail | 9 |
| §10.7 Undo, messages after it | 7, 11, 15 |
| §10.8 Genesis | 10, 13 |
| §10.9 Inquiry block, Fate, veto as option 4 | 4, 6, 11, 15 |
| §11 narration | 5 |
| §15 generated options stay out of the record | 6, 8, 10, 11 |
| §17.1 PySide6, Verdana, worker thread, API key, close while working | 12 |
| §17.2 start menu, Load world, Genesis screens | 12, 13 |
| §17.3 World screen, status line, waiting texts, header, Next actions, span input | 11, 14, 15 |
| §17.4 message log | 7, 11 |
| §17.5 choice blocks | 6, 15 |
| §17.6 debug view | 2, 16 |
| §17.7 progress, stopping, unanswered blocks, Undo notice | 2, 7, 11, 12, 15 |

Decisions this plan makes where the spec is silent:
- **The worker's user questions block.** The worker thread stops and waits for the user's answer to a confirmation, decree-cap or Explore question (`Runner.ask`). An Inquiry is the exception: it ends the action and resumes in a new one, because it is the only block that survives a restart.
- **Debug data lives in the message log.** The debug view reads each message's `debug` entries there, not from pass records. Those entries hold timings, file lists and usage, never model output text.
- **Preflights and other untagged calls show in the debug view.** A preflight, intake or block call made before the step appears only there, not in a pass record, because no pass is open yet.
- **One Chronicler model for every kind.** All Chronicler calls use `models["chronicler"]`, each with its own placeholder system prompt.
- **Explore gives up through a seventh path.** The route has a path `unclear`, allowed only after the user's reply to the one clarifying question; it is how the Chronicler gives up (§10.6).
- **One tick per step.** Because a step is one tick, a failed tick abandons the whole prompt; there is no early end with a partial chronicle (§10.10).
- **The status line's month follows its day.** A span with days but no months still shows the month, as v10 §17.3 says: a shown day always brings its month.

Left for Phase 5: the text of every Chronicler prompt and the revised domain and Continuity prompts. That includes the `unclear` status, the `genesis` audit brief, the explore mode brief, and the rule that a narrative never suggests the user's next action.
