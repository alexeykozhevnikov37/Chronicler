# Chronicler Plan 2: Agent Runner and One Tick Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run a Step of the seven domain agents through the SDK tool loop: briefs, report validation, one agent call from branch to `master`, pass records, ticks and the tag at the end. There is no audit yet.

**Architecture:** `runner.py` is the only module that knows about the Anthropic SDK. It drives one conversation over the `ToolBox` from Plan 1 and returns the agent's final text. `call.py` wraps it in the git and lint steps of §10.1. `tick.py` orders the agents and moves state between ticks. Every test uses a scripted fake client. No test calls a model or the network.

**Tech Stack:** Python 3.11+, PyYAML, `anthropic` (official SDK), pytest, git.

**Spec:** `docs/specs/chronicler-v9.md`. § numbers refer to it. Plan 1 (`docs/superpowers/plans/2026-12-07-chronicler-plan-1-core-mechanics.md`) built the modules this plan uses. Read their code for exact behaviour.

## Global Constraints

- Everything in Plan 1's Global Constraints still holds: every numeric limit lives in `Limits`, only `gitops.py` runs git, dates are `Y-MM-DD`, world paths are POSIX and relative to the world folder, text is UTF-8 with `\n`.
- Only `chronicler/runner.py` imports `anthropic`. Other modules get a `client` object passed in.
- Tests never touch the network or a real model. They use `tests/fakes.py`.
- The model for a role is `cfg.models[role]` (§3.2). Defaults, overridable in `[models]`: the seven domain roles use `claude-haiku-5-5`; `continuity` and `chronicler` (the Chronicler model, used from Plan 4) use `claude-sonnet-5-5`.
- A system prompt is loaded as-is from `cfg.prompts_dir / f"{role.capitalize()}-system-prompt.md"`. This plan does not change the prompt text (Plan 5 does).
- Request shape (§14 says the design must not force a tool call): `tool_choice` is never set. Requests use `system=[{"type": "text", "text": prompt, "cache_control": {"type": "ephemeral"}}]`, top-level `cache_control={"type": "ephemeral"}`, `tools=TOOL_SCHEMAS`, `max_tokens=limits.max_tokens`, and `output_config={"effort": e}` only when `cfg.effort` has an entry for the role. Each assistant turn is appended to `messages` exactly as returned (`response.content`, thinking blocks included).
- Commit subjects follow §10.1: `[<world>] T<tick> <end date> | <Role>: <summary>`.
- Run tests with `python -m pytest`.

## Review Focus

1. A model wraps its YAML report in a ```` ```yaml ```` fence or puts a sentence before it. The report still parses. If the text holds more than one fence, the last one counts. → Task 2.
2. The output is cut off at `max_tokens` in the middle of a tool call. No tool runs. Every `tool_use` block gets an error result asking for fewer files per turn, and the loop goes on. → Task 4.
3. A call fails after the agent has written files (refusal, turn limit, report still invalid). The agent folder is clean, no `call/` branch is left and `master` is unchanged. → Task 6.
4. An ended entity is still linked from an active one across several ticks. Exactly one pending `unlink` item exists per (target, linker, ended entity), not one more each tick. → Task 7.
5. A report answers an inbox id that is not addressed to the agent, or sends a request to a later agent or to a skipped Arcana. Validation names the field, and the agent gets its one correction. → Tasks 2 and 6.

## File Structure

```
chronicler/
  config.py     + Limits fields, AppConfig.prompts_dir, AppConfig.effort
  calendar.py   + split_until
  tools.py      + ToolBox.begin_revision, render_minimal
  report.py     Report, parse_report, validate_report, normalize_role
  brief.py      build_brief, render_brief, select_recently_ended
  runner.py     Usage, CallFailed, AgentSession (the SDK tool loop)
  record.py     CallRecord, PassRecord, render/write/read of ticks/*.md
  call.py       CallContext, run_agent_call, commit_subject, load_system_prompt
  tick.py       App, StepError, StepResult, run_tick, run_step, war_active
tests/
  fakes.py      FakeClient, block and response builders, scripted agents
  test_report.py test_brief.py test_runner.py test_record.py test_call.py test_tick.py
```

---

### Task 1: Config, calendar and tool additions

**Files:**
- Modify: `pyproject.toml`, `chronicler/config.py`, `chronicler/calendar.py`, `chronicler/tools.py`
- Test: `tests/test_config.py`, `tests/test_calendar.py`, `tests/test_tools.py`

**Interfaces:**
- Produces:
  - New `Limits` fields: `max_tokens=16000`, `calls_per_tick=16`, `report_corrections=1`, `lint_revisions=1`.
  - `AppConfig.prompts_dir: Path = Path("prompts")` and `AppConfig.effort: dict[str, str]` (default empty). `load_config` reads `prompts_dir` from `[app]` and a table `[effort]`.
  - `DEFAULT_MODELS: dict[str, str]` in `config.py`: each of `DOMAIN_ROLES` → `"claude-haiku-5-5"`; `"continuity"` and `"chronicler"` → `"claude-sonnet-5-5"`. `AppConfig.models` defaults to a copy of it. `load_config` lays `[models]` over the defaults. A key in `[models]` or `[effort]` that is not a role or `chronicler` raises `ValueError` naming the key.
  - `split_until(cal: Calendar, start: WorldDate, end: WorldDate, max_years: int) -> list[Period]`: equal ticks from `start` to `end`, the same arithmetic as `split_ticks`. `split_ticks` becomes `split_until(cal, start, cal.add(start, span), max_years)`, with `[]` for a zero span.
  - `ToolBox.begin_revision() -> None`: sets `mode = "revision"` and starts a new count of distinct files for the `revision_files` cap. `written` and `read_log` keep their history.
  - `render_minimal(files: dict[str, str]) -> str` in `tools.py`: for each path in order, `=== <path> ===\n<text>`, with text ending in `\n`. An empty file shows `(empty)`. The runner uses it for the `read_necessary_files` result.
- Dependency: add `anthropic` to `[project].dependencies`.

- [ ] **Step 1: Write the failing tests**

```python
def test_new_limits_and_config(tmp_path):
    from chronicler.config import Limits, load_config
    l = Limits()
    assert (l.max_tokens, l.calls_per_tick, l.report_corrections, l.lint_revisions) == (16000, 16, 1, 1)
    p = tmp_path / "c.toml"
    p.write_text('[app]\nrepo="r"\nagent="a"\nworld="t"\nprompts_dir="p"\n[effort]\neconomy="low"\n')
    c = load_config(p)
    assert c.prompts_dir.name == "p" and c.effort == {"economy": "low"}

def test_default_models_and_overrides(tmp_path):
    from chronicler.config import AppConfig, load_config
    import pytest
    m = AppConfig(repo=tmp_path, agent=tmp_path, world="t").models
    assert m["economy"] == m["conflict"] == "claude-haiku-5-5"
    assert m["continuity"] == m["chronicler"] == "claude-sonnet-5-5"
    p = tmp_path / "c.toml"
    p.write_text('[app]\nrepo="r"\nagent="a"\nworld="t"\n[models]\neconomy="claude-sonnet-5-5"\n')
    c = load_config(p)
    assert c.models["economy"] == "claude-sonnet-5-5" and c.models["factions"] == "claude-haiku-5-5"
    p.write_text('[app]\nrepo="r"\nagent="a"\nworld="t"\n[models]\nbard="x"\n')
    with pytest.raises(ValueError, match="bard"):
        load_config(p)

def test_split_until_matches_split_ticks():
    from chronicler.calendar import Calendar, Span, WorldDate, split_ticks, split_until
    cal = Calendar([(f"M{i:02d}", 30) for i in range(1, 13)], [])
    s = WorldDate(100, 1, 1)
    assert split_until(cal, s, cal.add(s, Span(years=50)), 20) == split_ticks(cal, s, Span(years=50), 20)
    assert len(split_until(cal, s, WorldDate(110, 1, 1), 5)) == 2

def test_begin_revision_resets_cap_only(world):
    from chronicler.config import Limits
    from chronicler.tools import ToolBox, ToolError
    import pytest
    box = ToolBox("factions", world, [], "tick", Limits())
    for n in range(4):
        box.write_file(f"factions/x{n}.md", "x\n")
    box.begin_revision()
    for n in range(3):
        box.write_file(f"factions/y{n}.md", "y\n")
    with pytest.raises(ToolError):
        box.write_file("factions/y3.md", "y\n")
    assert len(box.written) == 7

def test_render_minimal():
    from chronicler.tools import render_minimal
    assert render_minimal({"a.md": "x", "b.md": ""}) == "=== a.md ===\nx\n=== b.md ===\n(empty)\n"
```

- [ ] **Step 2: Run** `python -m pytest tests/test_config.py tests/test_calendar.py tests/test_tools.py -v`. Expected: the five new tests FAIL.
- [ ] **Step 3: Implement** the fields, `DEFAULT_MODELS`, `split_until`, `begin_revision`, `render_minimal` and the dependency. Run `pip install -e .[dev]`.
- [ ] **Step 4: Run** the same command. Expected: all pass, earlier tests included.
- [ ] **Step 5: Commit** `feat: limits, default models, split_until and revision mode for tools`.

---

### Task 2: Report parsing and validation (§8.3)

**Files:**
- Create: `chronicler/report.py`, `tests/test_report.py`

**Interfaces:**
- Consumes: `Calendar`, `Period`, `parse_date`, `roles.DOMAIN_ROLES`, `roles.CODE`.
- Produces:
  - `class ReportError(ValueError)`.
  - `parse_report(text: str) -> dict`: if the text holds one or more ```` ``` ```` fences (an optional `yaml` tag is allowed), parse the last fenced block. Otherwise parse the whole text. Use `textio.load_yaml`. Raise `ReportError` if the YAML is invalid or is not a mapping.
  - `normalize_role(name: str) -> str | None`: casefold and strip, then map `"culture & religion"`, `"culture and religion"` → `culture` and `"conflicts"` → `conflict`. Any of the seven domain roles maps to itself. Anything else gives `None`.
  - `@dataclass Report`: `events: list[dict]`, `inbox_done: list[dict]`, `inbox_out: list[dict]`, `schedule: list[dict]`, `shared_proposals: list[dict]`, `inquiries: list[dict]`, `log: str`. `inbox_out[i]["to"]` holds the normalized role.
  - `validate_report(data: dict, *, role: str, tick: int, mode: str, period: Period | None, cal: Calendar, ran_before: list[str], pending_ids: set[str]) -> tuple[Report | None, list[str]]`. It returns `(report, [])` or `(None, errors)`. Each error starts with its field path, such as `events[1].date:`.

Rules (a missing list means `[]`; `log` may be a string or a list of strings joined with `\n`; unknown top-level keys are errors):
- `events`: `id` matches `^evt-T{tick}-{CODE[role]}-\d+$` and is unique. `date` is a valid calendar date, inside `period` when there is one. `summary` is a non-empty string. `caused_by` and `affects` are lists of strings. `importance` is an int from 1 to 5, not a bool. In `explore` mode the list must be empty.
- `inbox_done`: `id` is in `pending_ids`. `result` is `done` or `rejected`. `rejected` needs a non-empty `note`.
- `inbox_out`: `to` normalizes to a role in `ran_before`. `kind` is `effect`. `about` is a list of strings. `when` is a valid date. `urgent` is a bool. `text` is non-empty. The optional `source` is the id of an event in this report.
- `schedule`: `date` is valid and later than `period.end`. `about` is a list. `what` is non-empty.
- `shared_proposals`: `target` is `canon` or `technology`. `text` and `reason` are non-empty.
- `inquiries`: `question` is non-empty. `boundary` is a string.

- [ ] **Step 1: Write the failing tests** (`CAL` has 12 months of 30 days. `P = Period(WorldDate(100,1,1), WorldDate(110,1,1))`. `ok()` returns a valid factions report dict for tick 3 with one event `evt-T3-fac-1` dated `105-03-10`. `validate(d, mode="tick", period=P)` calls `validate_report(d, role="factions", tick=3, mode=mode, period=period, cal=CAL, ran_before=["environment", "population", "economy", "culture"], pending_ids={"req-T1-1"})`.)

```python
def test_parse_fenced_and_prose():
    assert parse_report("Done.\n```yaml\nlog: a\n```\n")["log"] == "a"
    assert parse_report("```\nlog: a\n```\ntext\n```yaml\nlog: b\n```")["log"] == "b"
    assert parse_report("log: plain\n")["log"] == "plain"
    with pytest.raises(ReportError): parse_report("- a list\n")
    with pytest.raises(ReportError): parse_report("events: [\n")

def test_valid_report_normalizes():
    d = ok(); d["inbox_out"] = [{"to": "Population", "kind": "effect", "about": ["karth-city"],
            "when": "105-04-01", "urgent": False, "text": "Levy raised.", "source": "evt-T3-fac-1"}]
    r, errs = validate(d)
    assert errs == [] and r.inbox_out[0]["to"] == "population" and r.schedule == []

@pytest.mark.parametrize("mutate,field", [
    (lambda d: d["events"][0].update(id="evt-T2-fac-1"), "events[0].id"),
    (lambda d: d["events"][0].update(date="111-01-01"), "events[0].date"),
    (lambda d: d["events"][0].update(date="105-13-01"), "events[0].date"),
    (lambda d: d["events"][0].update(importance=True), "events[0].importance"),
    (lambda d: d.update(inbox_done=[{"id": "req-T1-9", "result": "done", "note": ""}]), "inbox_done[0].id"),
    (lambda d: d.update(inbox_done=[{"id": "req-T1-1", "result": "rejected", "note": ""}]), "inbox_done[0].note"),
    (lambda d: d.update(inbox_out=[{"to": "conflict", "kind": "effect", "about": [], "when": "105-01-01", "urgent": False, "text": "x"}]), "inbox_out[0].to"),
    (lambda d: d.update(inbox_out=[{"to": "arcana", "kind": "effect", "about": [], "when": "105-01-01", "urgent": False, "text": "x"}]), "inbox_out[0].to"),
    (lambda d: d.update(schedule=[{"date": "109-01-01", "about": [], "what": "x"}]), "schedule[0].date"),
    (lambda d: d.update(bogus=1), "bogus"),
])
def test_invalid_fields_named(mutate, field):
    d = ok(); mutate(d)
    r, errs = validate(d)          # ran_before=["environment","population","economy","culture"], pending={"req-T1-1"}
    assert r is None and any(e.startswith(field) for e in errs)

def test_explore_forbids_events():
    r, errs = validate(ok(), mode="explore", period=None)
    assert r is None and errs[0].startswith("events")
```

- [ ] **Step 2: Run** `python -m pytest tests/test_report.py -v`. Expected: FAIL, `ModuleNotFoundError: chronicler.report`.
- [ ] **Step 3: Implement** `chronicler/report.py` with the interfaces above.
- [ ] **Step 4: Run** `python -m pytest tests/test_report.py -v`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: report parsing and validation`.

---

### Task 3: Brief for a domain agent (§8.1)

**Files:**
- Create: `chronicler/brief.py`, `tests/test_brief.py`

**Interfaces:**
- Consumes: `Dossier`, `InboxItem`, `State`, `Index`, `Record`, `Tombstone`, `Calendar`, `Period`, `textio.dump_yaml`.
- Produces:
  - `build_brief(*, mode: str, cal: Calendar, period: Period | None, mandatory: list[dict], inbox: list[InboxItem], state: State, world_notes: str, upstream: list[dict], dossier: Dossier, recently_ended: list[dict], revision: list[str] | None = None, question: str | None = None, date: str | None = None) -> dict`. Keys are in the order of §8.1: `mode`, `period`, `mandatory`, `inbox`, `open_threads`, `last_tick_digest`, `world_notes`, `upstream_events`, `dossier`, `recently_ended`, then `revision`, `question` and `date`, each only when not `None`.
    - `period`: `{"from": str(cal.add_days(period.start, 1)), "to": str(period.end)}`, or `None`. `Period.start` is exclusive, so the brief shows the first day that is inside.
    - `inbox`: one dict per item with `id, from, kind, about, when, urgent, text`.
    - `upstream_events`: one string per event, `"<id> (<date>, importance <n>) <summary>"`, in the given order. The caller has already applied the limit.
    - `dossier`: `{"own": [{"path", "reason"}], "foreign": {"summaries": [...], "paths": [...]}}`.
  - `render_brief(brief: dict) -> str`: `"Your brief:\n\n```yaml\n" + dump_yaml(brief) + "```\n"`. The result is the same for the same input, so prompt caching works.
  - `select_recently_ended(index: Index, ended_ids: set[str], role: str, wanted: set[str]) -> list[dict]`: records and tombstones whose id is in `ended_ids` and that are owned by `role` or in `wanted` (seeds and upstream `affects`). Each is `{"id", "name", "type", "fate", "ended"}`, where `ended` is the tombstone's `ended` or the record's `as_of`. Sorted by id.

- [ ] **Step 1: Write the failing tests**

```python
def test_brief_keys_and_period(world):
    b = build_brief(mode="tick", cal=CAL, period=Period(WorldDate(100,1,1), WorldDate(110,1,1)),
                    mandatory=[], inbox=[], state=State(date="100-01-01"), world_notes="",
                    upstream=[{"id": "evt-T1-env-1", "date": "101-02-03", "importance": 4, "summary": "Floods."}],
                    dossier=Dossier([DossierItem("karth", "factions/karth.md", "ongoing")], [], []),
                    recently_ended=[])
    assert list(b) == ["mode", "period", "mandatory", "inbox", "open_threads", "last_tick_digest",
                       "world_notes", "upstream_events", "dossier", "recently_ended"]
    assert b["period"] == {"from": "100-01-02", "to": "110-01-01"}
    assert b["upstream_events"] == ["evt-T1-env-1 (101-02-03, importance 4) Floods."]
    assert b["dossier"]["own"] == [{"path": "factions/karth.md", "reason": "ongoing"}]

def test_revision_key_only_when_given(world):
    b = build_brief(..., revision=["factions/karth.md: summary too long"])   # other args as above
    assert b["revision"] == ["factions/karth.md: summary too long"] and "question" not in b

def test_render_is_stable():
    b = {"mode": "tick", "inbox": []}
    assert render_brief(b) == render_brief(dict(b)) and render_brief(b).startswith("Your brief:\n\n```yaml\n")

def test_select_recently_ended(world):
    # mark velm ended in the index, then select
    ix = build_index(world); ix.active["velm"].status = "ended"
    got = select_recently_ended(ix, {"velm"}, "factions", set())
    assert [g["id"] for g in got] == ["velm"]
    assert select_recently_ended(ix, {"velm"}, "economy", set()) == []
    assert [g["id"] for g in select_recently_ended(ix, {"velm"}, "economy", {"velm"})] == ["velm"]
```

- [ ] **Step 2: Run** `python -m pytest tests/test_brief.py -v`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement** `chronicler/brief.py`.
- [ ] **Step 4: Run** `python -m pytest tests/test_brief.py -v`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: briefs for domain agents`.

---

### Task 4: The SDK tool loop (§8.4, §10.1 steps 3–4)

**Files:**
- Create: `chronicler/runner.py`, `tests/fakes.py`, `tests/test_runner.py`

**Interfaces:**
- Consumes: `ToolBox`, `ToolError`, `TOOL_SCHEMAS`, `render_minimal`, `Limits`.
- Produces:
  - `@dataclass Usage(input: int = 0, output: int = 0, cache_read: int = 0, cache_write: int = 0)` with `add(u) -> None`. It reads `input_tokens`, `output_tokens`, `cache_read_input_tokens` and `cache_creation_input_tokens` from `response.usage`, treating a missing or `None` value as 0.
  - `class CallFailed(Exception)` with `reason: str`, one of `"turn_limit"`, `"refusal"`, `"api"`, `"invalid_report"`, and `detail: str`.
  - `class AgentSession(client, model: str, system: str, box: ToolBox, limits: Limits, effort: str | None = None, inline_minimal: bool = False)` with attributes `messages: list`, `usage: Usage`, `turns: int`, and these methods:
    - `start(brief_text: str) -> str`. The first user message is `brief_text`. Then comes the inserted call: an assistant message `[{"type": "tool_use", "id": "toolu_minimal", "name": "read_necessary_files", "input": {}}]` and a user message `[{"type": "tool_result", "tool_use_id": "toolu_minimal", "content": render_minimal(box.read_necessary_files())}]`. With `inline_minimal=True` (§16 item 8), nothing is inserted: the rendered files follow the brief in the first user message. Then the loop runs. It returns the final text.
    - `reply(text: str) -> str`: append a user message, run the loop, return the final text. It is used for the report correction and the lint revision.
  - `client` is anything with `client.messages.create(**kwargs) -> response`. In production that is `anthropic.Anthropic()`.

Loop. Each `start` or `reply` allows at most `limits.max_turns` model requests:
- Make the request with the shape in Global Constraints. `anthropic.APIError` raises `CallFailed("api")`.
- `stop_reason == "refusal"` raises `CallFailed("refusal")`.
- Append the assistant content. If it has `tool_use` blocks, answer **all** of them in **one** user message, in order:
  - if `stop_reason == "max_tokens"`, every block gets `is_error: true` with the text `"Your output was cut off before this call was complete. Nothing was run. Repeat it, writing fewer files per turn."`;
  - otherwise `read_necessary_files` gets the rendered minimal set, and `read_file` / `write_file` call the box (a write's result is `"written <path>"`). `ToolError`, an unknown tool name or input of the wrong type gets `is_error: true` with the message.
- With no `tool_use`: if `stop_reason == "max_tokens"`, append the user message `"Your report was cut off. Return the whole report again."` and go on. Otherwise return the joined `text` blocks.
- When the requests run out, raise `CallFailed("turn_limit")`.

`tests/fakes.py` provides `text(s)`, `tool(name, input, id)`, `response(*blocks, stop="end_turn", usage=None)` (SimpleNamespace objects with `.type` and the fields the SDK uses), and `FakeClient(responder)`. `responder` is either a list of responses served in order or a callable `kwargs -> response`. `FakeClient.messages.create` stores a deep copy of each kwargs in `client.calls`.

- [ ] **Step 1: Write the failing tests**

```python
def test_inserted_first_call_and_request_shape(world):
    c = FakeClient([response(text("log: ok"))])
    s = AgentSession(c, "m", "SYS", box(world), Limits(), effort="low")
    assert s.start("Your brief") == "log: ok"
    kw = c.calls[0]
    assert kw["messages"][1]["content"][0]["name"] == "read_necessary_files"
    assert kw["messages"][2]["content"][0]["content"].startswith("=== world.yaml ===")
    assert kw["system"][0]["cache_control"] == {"type": "ephemeral"} and "tool_choice" not in kw
    assert kw["output_config"] == {"effort": "low"} and kw["max_tokens"] == 16000

def test_inline_minimal(world):
    c = FakeClient([response(text("log: ok"))])
    AgentSession(c, "m", "S", box(world), Limits(), inline_minimal=True).start("B")
    m = c.calls[0]["messages"]
    assert len(m) == 1 and "=== world.yaml ===" in m[0]["content"]

def test_parallel_tools_one_result_message_and_errors(world):
    c = FakeClient([response(tool("read_file", {"path": "factions/velm.md"}, "a"),
                             tool("write_file", {"path": "canon/general.md", "content": "x"}, "b"),
                             stop="tool_use"),
                    response(text("log: ok"))])
    s = AgentSession(c, "m", "S", box(world), Limits()); s.start("B")
    results = c.calls[1]["messages"][-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["a", "b"]
    assert not results[0].get("is_error") and results[1]["is_error"]

def test_cut_off_tool_call_runs_nothing(world):
    c = FakeClient([response(tool("write_file", {"path": "factions/new.md"}, "a"), stop="max_tokens"),
                    response(text("log: ok"))])
    b = box(world); AgentSession(c, "m", "S", b, Limits()).start("B")
    assert b.written == [] and "cut off" in c.calls[1]["messages"][-1]["content"][0]["content"]

def test_turn_limit_refusal_api(world):
    loop = lambda kw: response(tool("read_file", {"path": "factions/velm.md"}, "x"), stop="tool_use")
    with pytest.raises(CallFailed) as e:
        AgentSession(FakeClient(loop), "m", "S", box(world), Limits(max_turns=3)).start("B")
    assert e.value.reason == "turn_limit"
    with pytest.raises(CallFailed) as e:
        AgentSession(FakeClient([response(stop="refusal")]), "m", "S", box(world), Limits()).start("B")
    assert e.value.reason == "refusal"
    class Boom(anthropic.APIError):
        def __init__(self): Exception.__init__(self, "boom")
    def boom(kw): raise Boom()
    with pytest.raises(CallFailed) as e:
        AgentSession(FakeClient(boom), "m", "S", box(world), Limits()).start("B")
    assert e.value.reason == "api"

def test_reply_continues_and_usage_sums(world):
    u = SimpleNamespace(input_tokens=10, output_tokens=5, cache_read_input_tokens=None, cache_creation_input_tokens=2)
    c = FakeClient([response(text("bad"), usage=u), response(text("log: ok"), usage=u)])
    s = AgentSession(c, "m", "S", box(world), Limits())
    s.start("B"); assert s.reply("fix it") == "log: ok"
    assert (s.usage.input, s.usage.output, s.usage.cache_write, s.turns) == (20, 10, 4, 2)
```

- [ ] **Step 2: Run** `python -m pytest tests/test_runner.py -v`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement** `chronicler/runner.py` and `tests/fakes.py`.
- [ ] **Step 4: Run** `python -m pytest tests/test_runner.py -v`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: agent session tool loop over the SDK`.

---

### Task 5: Pass records (§7.7) and tick memory

Each pass record opens with a YAML frontmatter block that the app reads back. It feeds the dossier rule (§10.4) the last call's reads, the entities changed in the last 3 ticks and the entities that ended in the last 5 ticks. `state.yaml` keeps its §7.5 fields unchanged.

**Files:**
- Create: `chronicler/record.py`, `tests/test_record.py`

**Interfaces:**
- Consumes: `ReadEntry`, `Usage`, `Period`, `textio`.
- Produces:
  - `@dataclass CallRecord`: `name: str`, `role: str`, `mode: str`, `brief: dict`, `minimal: list[str]`, `reads: list[ReadEntry]`, `written: list[str]`, `report: dict | None`, `merged: list[str]`, `usage: Usage`, `turns: int`, `notes: list[str]` (field default empty).
  - `@dataclass PassRecord`: `tick: int`, `period: Period`, `open_threads: str`, `digest: str`, `calls: list[CallRecord]`, `changed: list[str]`, `ended: list[str]`, `notes: list[str]` (list fields default empty).
  - `render_record(rec: PassRecord) -> str`. The frontmatter is `---\n` + YAML + `---\n` with exactly the keys `tick`, `period: {start, end}`, `calls` (count), `reads: {role: [paths]}` (all read-log paths of that role's calls this tick, first-read order), `changed`, `ended`. The body has:
    - `# Tick <n>`, then `## Header` with the period, open threads, digest and call counter;
    - per call, `## <name>` with `### Brief` (YAML fence), `### Minimal set` (list), `### Read log` (table: path | class), `### Written` (list), `### Merged` (list), `### Report` (YAML fence, or `(none)`), `### Usage` (one line: input, output, cache read, cache write, turns) and `### Notes` when there are any;
    - `## Reads` (table: agent | minimal set size | extra reads);
    - `## Chronicler notes`;
    - `## Verdict` with the line `No audit in this version.`.
  - `record_path(tick: int) -> str`: `f"ticks/{tick:04d}.md"`.
  - `write_record(world: Path, rec: PassRecord) -> str`: writes the file and returns its world path.
  - `read_recent(world: Path, tick: int, n: int) -> list[dict]`: the frontmatter of `ticks/{t:04d}.md` for `t = tick-1 … tick-n`, newest first. Missing files are skipped. A file whose frontmatter does not parse is skipped too.
  - `last_reads(recent: list[dict], role: str) -> list[str]`: the `reads[role]` of the newest record that has the role, or `[]`.
  - `ids_in(recent: list[dict], key: str, n: int) -> set[str]`: the union of `key` (`changed` or `ended`) over the first `n` records.

- [ ] **Step 1: Write the failing tests**

```python
def test_round_trip_frontmatter(world):
    rec = PassRecord(4, Period(WorldDate(100,1,1), WorldDate(110,1,1)), "", "", [
        CallRecord("T4-1-factions", "factions", "tick", {"mode": "tick"}, ["world.yaml"],
                   [ReadEntry("population/karth-city.md", "foreign")], ["factions/karth.md"],
                   {"log": "ok"}, ["factions/karth.md"], Usage(1, 2, 3, 4), 2)],
        changed=["karth"], ended=["velm"])
    assert write_record(world, rec) == "ticks/0004.md"
    got = read_recent(world, 5, 3)
    assert got[0]["tick"] == 4 and got[0]["reads"] == {"factions": ["population/karth-city.md"]}
    text = (world / "ticks/0004.md").read_text(encoding="utf-8")
    for h in ("## T4-1-factions", "### Read log", "## Reads", "## Verdict"):
        assert h in text

def test_recent_helpers(world):
    for t, ch, en in ((1, ["a"], []), (2, ["b"], ["x"]), (3, ["c"], [])):
        write_record(world, PassRecord(t, Period(WorldDate(100,1,1), WorldDate(101,1,1)), "", "", [], ch, en))
    (world / "ticks/0002.md").write_text("---\n: bad\n---\n", encoding="utf-8")   # broken frontmatter is skipped
    r = read_recent(world, 4, 5)
    assert [x["tick"] for x in r] == [3, 1]
    assert ids_in(r, "changed", 1) == {"c"} and last_reads(r, "economy") == []
```

- [ ] **Step 2: Run** `python -m pytest tests/test_record.py -v`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement** `chronicler/record.py`.
- [ ] **Step 4: Run** `python -m pytest tests/test_record.py -v`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: pass records with frontmatter for tick memory`.

---

### Task 6: One agent call (§10.1)

**Files:**
- Create: `chronicler/call.py`, `tests/test_call.py`
- Modify: `tests/fakes.py` (add scripted agents)

**Interfaces:**
- Consumes: `Repo` (`commit_main`, `start_call`, `commit_call`, `changed_files`, `merge_call`, `finish_call`, `discard_call`), `ToolBox`, `minimal_set`, `lint_call`, `passing_files`, `AgentSession`, `CallFailed`, `parse_report`, `validate_report`, `Inbox`, `State`, `build_index`, `write_index`, `save_inbox`, `save_state`, `render_brief`, `CallRecord`.
- Produces:
  - `@dataclass CallContext`: `cfg: AppConfig`, `repo: Repo`, `client`, `cal: Calendar`, `tick: int`, `period: Period`, `index: Index`, `inbox: Inbox`, `state: State`, `ran: list[str]`, `call_no: int = 0`. `ran` lists the roles that have run this tick. The main and agent world folders are `cfg.repo / cfg.world_rel` and `cfg.agent / cfg.world_rel`.
  - `DISPLAY: dict[str, str]`: `Environment`, `Arcana`, `Population`, `Economy`, `Culture & Religion`, `Factions`, `Conflict`.
  - `commit_subject(world: str, tick: int, end: str, role: str, events: list[dict]) -> str`: the summary is that of the highest-importance event (the first one on a tie), or `quiet period.` when there are none.
  - `load_system_prompt(prompts_dir: Path, role: str) -> str`.
  - `run_agent_call(ctx: CallContext, role: str, brief: dict, dossier_own: list[str], dossier_foreign: list[str], mode: str = "tick") -> CallRecord`.

`run_agent_call`, in order:
1. `ctx.call_no += 1` and `name = f"T{tick}-{call_no}-{role}"`. Commit the app's pending changes with `commit_main(f"[{world}] T{tick} {end} | app")` (this does nothing when the tree is clean). Then run `start_call(name)`.
2. Build the `ToolBox` on the agent world folder with `minimal_set(role, dossier_own, dossier_foreign)`. Start an `AgentSession` with `cfg.models[role]`, the loaded prompt and `cfg.effort.get(role)`. Call `start(render_brief(brief))`.
3. Parse and validate the report with `ran_before = ctx.ran` and `pending_ids` = the ids of `ctx.inbox.pending_for(role)`. Up to `limits.report_corrections` times, `reply("Your report is invalid. Fix these errors and return the whole report:\n- ...")`. If it is still invalid, raise `CallFailed("invalid_report")`.
4. `commit_call`. `changed = changed_files(name, under=cfg.world_rel)`. Run `lint_call` against the main world folder (before) and the agent world folder (after).
5. On lint errors, up to `limits.lint_revisions` times: `box.begin_revision()`, then `reply("The lint found these errors. Fix only these, in at most 3 files, then return the whole report again:\n- <path>: <rule>: <message>")`. If the new report is valid it replaces the old one; if not, keep the old one and add a note. Then `commit_call` and lint again. If errors remain, `merged = passing_files(changed, errors)` and add the note `"lint failed after revision; merged only passing files"`.
6. `merge_call(name, commit_subject(...), only=merged if partial else None, under=cfg.world_rel)`, then `finish_call(name)`.
7. File the report into the main folder, without committing (the next call's step 1 commits it):
   - each `inbox_done` → `inbox.answer`;
   - each `inbox_out` → `inbox.add(tick, role, to, "effect", about, when, source or name, urgent, text)`;
   - `schedule` → `state.add_schedule(entries, by=role)`;
   - save the inbox and state, rebuild and write the index, and set `ctx.index` to the new one. Append `role` to `ctx.ran`.
8. On `CallFailed` or any other exception from steps 2–6, call `discard_call(name)` and re-raise. `master` and the main tree stay as they were before step 1.

Scripted agents in `tests/fakes.py`: `scripted_agent(script)` returns a responder. `script` maps a role to a function `(files: dict[str, str], kwargs) -> list[response]`, where `files` is the parsed minimal-set result. The role is read from the system prompt. Tests write `prompts/<Role>-system-prompt.md` files containing `ROLE=<role>` under `tmp_path`. Also add `bump_as_of(files, paths, end) -> list[tool block]`, which rewrites `as_of` with `parse_entity` and `dump_entity`; `report_text(**fields) -> str`, a valid YAML report with empty lists for the fields not given; and `quiet_with(**fields)`, a script function that bumps every `dossier.own` file in one turn and then returns `report_text(**fields)`.

- [ ] **Step 1: Write the failing tests** (fixture `ctx` builds a `CallContext` on the `repo` fixture with tick 1, period `100-01-01`→`110-01-01`, models for every role and `prompts_dir` holding the role files)

```python
def test_call_merges_and_files(ctx):
    ctx.ran[:] = ["environment", "population"]
    ctx.client = FakeClient(scripted_agent({"factions": quiet_with(
        inbox_out=[{"to": "Population", "kind": "effect", "about": ["karth-city"], "when": "105-01-01",
                    "urgent": False, "text": "Levy of 500 men."}],
        schedule=[{"date": "112-01-01", "about": ["karth"], "what": "Council elections."}])}))
    rec = run_agent_call(ctx, "factions", {"mode": "tick"}, ["factions/karth.md"], [])
    assert rec.merged == ["factions/karth.md"] and ctx.repo.call_branches() == []
    assert ctx.repo._m("log", "-1", "--format=%s").startswith("[testia] T1 110-01-01 | Factions:")
    assert ctx.inbox.pending_for("population")[0].text == "Levy of 500 men."
    assert ctx.state.schedule[0]["by"] == "factions" and ctx.index.active["karth"].as_of == "110-01-01"
    assert ctx.ran[-1] == "factions"

def test_invalid_report_gets_one_correction(ctx):
    ctx.client = FakeClient(scripted_agent({"factions": lambda f, kw: [response(text("events: [")), response(text(report_text()))]}))
    run_agent_call(ctx, "factions", {"mode": "tick"}, [], [])
    assert "Your report is invalid" in ctx.client.calls[1]["messages"][-1]["content"]

def test_failed_call_leaves_master_and_folder_clean(ctx):
    head = ctx.repo.head()
    ctx.client = FakeClient(scripted_agent({"factions": lambda f, kw: [
        response(*bump_as_of(f, ["factions/karth.md"], "110-01-01"), stop="tool_use"),
        response(text("bad")), response(text("still bad"))]}))
    with pytest.raises(CallFailed) as e:
        run_agent_call(ctx, "factions", {"mode": "tick"}, ["factions/karth.md"], [])
    assert e.value.reason == "invalid_report"
    assert ctx.repo.head() == head and ctx.repo.call_branches() == []
    assert not ctx.repo._a("status", "--porcelain").strip()

def test_lint_revision_fixes(ctx):
    # turn 1 writes karth.md with a 300-char summary; the revision rewrites it correctly
    ...
    rec = run_agent_call(ctx, "factions", {"mode": "tick"}, ["factions/karth.md"], [])
    assert rec.merged == ["factions/karth.md"] and rec.notes == []
    assert "The lint found these errors" in ctx.client.calls[-2]["messages"][-1]["content"]

def test_lint_fails_twice_merges_passing_only(ctx):
    # writes velm.md correctly and karth.md with a long summary, both times
    ...
    rec = run_agent_call(ctx, "factions", {"mode": "tick"}, ["factions/karth.md", "factions/velm.md"], [])
    assert rec.merged == ["factions/velm.md"] and "merged only passing files" in rec.notes[0]

def test_commit_subject():
    ev = [{"importance": 2, "summary": "a"}, {"importance": 5, "summary": "Grain crisis in Karth."}]
    assert commit_subject("valdoria", 37, "431-06-30", "economy", ev) == \
        "[valdoria] T37 431-06-30 | Economy: Grain crisis in Karth."
    assert commit_subject("v", 1, "1-01-01", "culture", []).endswith("Culture & Religion: quiet period.")
```

The two `...` tests are written with the same helpers. Their scripts are described in the comments, and their assertions are as shown.

- [ ] **Step 2: Run** `python -m pytest tests/test_call.py -v`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement** `chronicler/call.py` and the fake helpers.
- [ ] **Step 4: Run** `python -m pytest tests/test_call.py -v`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: one agent call from branch to master`.

---

### Task 7: Tick and Step (§10.3 without follow-ups or audit)

**Files:**
- Create: `chronicler/tick.py`, `tests/test_tick.py`

**Interfaces:**
- Consumes: everything above, plus `archive_sweep`, `build_dossier`, `select_upstream_events`, `select_recently_ended`, `read_recent`, `last_reads`, `ids_in`, `split_until`, `within_limits`, `Repo.lock/guard/next_prompt/tag_prompt/push_prompt`.
- Produces:
  - `@dataclass App`: `cfg: AppConfig`, `repo: Repo`, `client`. Properties `main_world` and `agent_world`.
  - `class StepError(Exception)`.
  - `@dataclass StepResult`: `prompt: int`, `ticks: list[PassRecord]`, `date: str`.
  - `war_active(index: Index) -> bool`: an active record owned by `conflict` with `type == "war"`.
  - `run_tick(app: App, cal: Calendar, period: Period) -> PassRecord`.
  - `run_step(app: App, span: Span) -> StepResult`.

`run_tick`:
1. **Start.** Load the state and take a tick number (`state.take("tick")`). Load the inbox. Build the index and run `archive_sweep`. Each unlink `(owner, linker, ended)` becomes an `unlink` item from `archive` to `owner`, with `about=[linker, ended]` and the text `"<ended> has ended; move your link from <linker> to refs."`. An item is not added when a pending `unlink` with the same `to` and `about` already exists. Each entry of `state.pop_due(period)` becomes a `due` item from `schedule` to `entry["by"]`, with `when=entry["date"]`, `source="schedule"` and `text=entry["what"]`. Save, rebuild and write the index, and `commit_main(f"[{world}] T{tick} {end} | start")`. Keep `start_index`. `recent = read_recent(main_world, tick, max(limits.recent_change_ticks, limits.recently_ended_ticks))`.
2. **Agents 1–7** in `DOMAIN_ROLES` order. Skip `arcana` when `world.yaml` `magic` is `none`. Stop, adding a note, when `call_no` reaches `limits.calls_per_tick`. For each role:
   - `seeds` = the `about` ids of its pending inbox items. `upstream_ids` = the `affects` of every event so far this tick. `regions` = the regions of `upstream_ids` found in the index.
   - Build the dossier with `build_dossier(role, index, cal, period.start, limits, seeds=..., regions=..., recently_changed=list(ids_in(recent, "changed", limits.recent_change_ticks)), upstream=upstream_ids, last_reads=last_reads(recent, role))`.
   - `upstream = select_upstream_events(events, seeds, [i.id for i in dossier.own], limits)`. `recently_ended = select_recently_ended(index, ids_in(recent, "ended", limits.recently_ended_ticks), role, set(seeds) | set(upstream_ids))`.
   - Build the brief with `mode="tick"`, `mandatory=[]`, the world notes text and the rest. Call `run_agent_call`. Add the report's events to `events`.
   - A report's `inquiries` are only recorded in this version (the pause comes in Plan 3).
3. **End.** `changed` = the index ids of every path merged this tick. `ended` = ids active in `start_index` and `ended` (or archived) now. Set `state.date = str(period.end)` and `state.age_texture(tick, limits)`, then save. `write_record`. Write the index. `commit_main(f"[{world}] T{tick} {end} | end of tick")`. Return the record.

`run_step`:
- Inside `repo.lock()`: run `guard()`. If it is not `ok`, raise `StepError(reason)`. If `state.paused` is set, raise `StepError("a step is paused waiting on an Inquiry")`.
- `start = parse_date(state.date)`. `end = cal.add(start, span)`. Refuse a span that is zero or outside `time_scale_limits` with `StepError` before anything is committed.
- `prompt = repo.next_prompt()`. While `cur < end`: `limit = war_years if war_active(index) else tick_years`, `period = split_until(cal, cur, end, limit)[0]`, `run_tick`, `cur = period.end`. Splitting again before each tick lets a war that starts mid-step shorten the ticks that follow.
- Then `tag_prompt(prompt)` and `push_prompt(prompt)`, and return the result.
- Exceptions propagate. Recovery (§10.10) is Plan 3; the next guard abandons unfinished work.

- [ ] **Step 1: Write the failing tests** (fixture `app` builds an `App` on `repo` with the role prompt files. `quiet` is a scripted agent for every role that brings each `dossier.own` file to the period end and reports no events.)

```python
def test_one_step_one_tick(app):
    app.client = FakeClient(scripted_agent(quiet_all()))
    r = run_step(app, Span(years=10))
    roles = [role_of(c) for c in app.client.calls if is_first_turn(c)]
    assert roles == list(DOMAIN_ROLES)                       # magic low: arcana runs
    assert r.prompt == 2 and app.repo.live_prompts()[-1] == 2 and r.date == "110-01-01"
    st = load_state(app.main_world)
    assert st.date == "110-01-01" and st.counters["tick"] == 2
    assert read_recent(app.main_world, 2, 1)[0]["tick"] == 1

def test_span_split_and_war(app):
    app.client = FakeClient(scripted_agent(quiet_all()))
    assert len(run_step(app, Span(years=30)).ticks) == 2
    add_war_entity(app)                                       # conflicts/great-war.md, type war, committed by the Chronicler
    assert [str(t.period.end) for t in run_step(app, Span(years=10)).ticks] == ["135-01-01", "140-01-01"]

def test_magic_none_skips_arcana(app_no_magic):
    app_no_magic.client = FakeClient(scripted_agent(quiet_all()))
    run_step(app_no_magic, Span(years=1))
    assert "arcana" not in [role_of(c) for c in app_no_magic.client.calls]

def test_upstream_reaches_later_agent(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "environment": quiet_with(events=[
        {"id": "evt-T1-env-1", "date": "103-01-01", "summary": "The river Karth floods.",
         "caused_by": [], "affects": ["karth"], "importance": 5}])}))
    run_step(app, Span(years=10))
    assert "evt-T1-env-1" in first_user_text(app.client, "factions")

def test_request_and_due_cross_ticks(app):
    # tick 1: conflict sends factions a request; economy schedules 112-01-01
    # tick 2: factions sees the request in its inbox and answers done; economy sees a due item
    ...
    assert "req-T1-1" in first_user_text(app.client, "factions", tick=2)
    assert "kind: due" in first_user_text(app.client, "economy", tick=2)
    assert load_inbox(app.main_world).pending_for("factions") == []

def test_unlink_not_duplicated(app):
    end_entity(app, "velm"); link(app, "karth", "velm")      # karth stays linked to ended velm
    app.client = FakeClient(scripted_agent(quiet_all()))
    run_step(app, Span(years=10)); run_step(app, Span(years=10))
    items = [i for i in load_inbox(app.main_world).items if i.kind == "unlink"]
    assert len(items) == 1 and items[0].about == ["karth", "velm"]

def test_ceiling_and_refusals(app):
    app.cfg = replace(app.cfg, limits=replace(app.cfg.limits, calls_per_tick=3))
    app.client = FakeClient(scripted_agent(quiet_all()))
    rec = run_step(app, Span(years=1)).ticks[0]
    assert len(rec.calls) == 3 and rec.notes
    head = app.repo.head()
    with pytest.raises(StepError): run_step(app, Span(years=101))
    with pytest.raises(StepError): run_step(app, Span())
    assert app.repo.head() == head

def test_call_failure_propagates(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": lambda f, kw: [response(stop="refusal")]}))
    with pytest.raises(CallFailed):
        run_step(app, Span(years=1))
    assert app.repo.guard().abandoned is not None
```

`role_of`, `is_first_turn`, `first_user_text(client, role, tick=1)`, `quiet_all`, `quiet_with`, `add_war_entity`, `end_entity` and `link` are test helpers in `tests/fakes.py` or `tests/test_tick.py`. Helpers that change the world commit through `repo.commit_main` and push, so the guard stays satisfied.

- [ ] **Step 2: Run** `python -m pytest tests/test_tick.py -v`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement** `chronicler/tick.py`.
- [ ] **Step 4: Run** `python -m pytest tests/test_tick.py -v`. Expected: all pass.
- [ ] **Step 5: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 6: Commit** `feat: ticks and steps of the domain agents`.

---

## Spec coverage of this plan

| Spec | Task |
|---|---|
| §8.3 report schema and validation, one correction | 2, 6 |
| §8.1 brief, upstream events, `recently_ended` | 3, 7 |
| §8.4 inserted `read_necessary_files`, tools in the loop, 50-turn guard; §16 item 8 fallback | 4 |
| §7.7 pass records | 5 |
| §10.4 dossier inputs across ticks (last reads, recent changes) | 5, 7 |
| §10.1 one agent call: commit, branch, lint, one revision, partial merge, filing, squash merge, subject | 6 |
| §7.6 requests filed, answered, `due` and `unlink` items | 6, 7 |
| §7.5 date, schedule, texture ageing, tick counter | 6, 7 |
| §10.3 tick order, Arcana skip, tick splitting with war limit, call ceiling, tag and push | 7 |

Left for later plans:
- Plan 3: follow-up round; packet, audit and verdict revisions; preflight; mandatory items and decrees; Inquiry pause and resume; failure handling (§10.10), including the retry of a failed call.
- Plan 4: the Chronicler model calls (boundary comparison, digest and open threads, texture picks, chronicle entry, narrative and `facts_used`), intake, Explore, Note, Genesis and the CLI.
- Plan 5: prompts revised for v9.
