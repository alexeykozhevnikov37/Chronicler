# Chronicler Plan 3: Audit, Follow-ups, Decrees, Inquiries and Failures Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the tick of §10.3: the follow-up round, the Continuity audit with its packet and verdict revisions, failure handling (§10.10), decrees with preflight (§10.5, §9.2) and the Inquiry pause and resume (§10.9).

**Architecture:** `call.py` gets a second entry point, `run_continuity_call`, built on the same tool loop, lint and merge as domain calls, plus `call_with_retry`. `tick.py` is split into stages (start, agents, follow-ups, audit, verdict, end) over a serializable `TickState`, so a tick can stop at an Inquiry and continue in a later prompt. The prompt-level flows (Step, Intervention, Inquiry answer, early end after a failure) move to a new `step.py`. Decisions only the user can make arrive as typed arguments and callbacks; intake and the CLI that produce them are Plan 4.

**Tech Stack:** Python 3.11+, PyYAML, jsonschema, `anthropic`, pytest, git.

**Spec:** `docs/specs/chronicler-v9.md`. § numbers refer to it. Plans 1 and 2 in `docs/superpowers/plans/` built the modules used here; read their code for exact behaviour.

## Global Constraints

- Everything in the Global Constraints of Plans 1 and 2 still holds: every numeric limit lives in `Limits`; only `gitops.py` runs git; only `runner.py` imports `anthropic`; dates are `Y-MM-DD`; world paths are POSIX and relative to the world folder; text is UTF-8 with `\n`; tests use `tests/fakes.py` and never the network.
- Every sub-agent output is JSON checked against a schema (§14): the verdict goes through `VERDICT_SCHEMA` as `output_config.format`, then through `validate_verdict`. An invalid verdict gets `limits.report_corrections` corrections, as a report does.
- A pass has a `pass_id`: `T<tick>` for a tick, `P<prompt>` for a zero-time pass (no zero padding). Event ids are `evt-<pass_id>-<code>-<n>`, call names `<pass_id>-<n>-<role>`, commit subjects `[<world>] <pass_id> <date> | ...`.
- Decree ids are `D-<n>`, Inquiry ids `I-<n>`, taken from `state.counters` (`decree`, `inquiry`).
- Every sub-agent call attempt counts against `limits.calls_per_tick` (16), retries included. One slot is always kept for the audit.
- A model is never asked to decide what code can: the decree cap, which requests are urgent enough to serve, which violations get a revision, what to restore and what to reset are code.
- Commit subjects added by this plan: `| Continuity: pass` or `| Continuity: fail, <n> violations`; `| paused for I-<n>`; `| reset tick to before <Role>`; `| decree D-<n>`; `| end of pass`.
- Run tests with `python -m pytest`.

## Review Focus

1. Continuity names a violation for an agent that did not run in the pass (Arcana in a world without magic, or an agent the ceiling cut). Validation names `violations[i].agent` and the verdict gets its one correction. → Task 2.
2. A violation's `file` is a canon file, a path of another domain or a file that does not exist. The revision call still runs with an empty dossier, and nothing crashes. → Task 6.
3. The resumed tick after an Inquiry answer fails twice. The answer prompt is abandoned and the world stays paused at the pause tag, so the user can answer again. → Task 9.
4. A paused step survives a restart of the application: `state.paused` round-trips through `state.yaml` and the tick continues with the same tick number, events, `ran` list and call count. → Tasks 5 and 9.
5. An urgent request whose `source` is a call name, not an event id. It has importance 0 and is still served in the follow-up round. → Task 5.

## File Structure

```
chronicler/
  config.py   + Limits: followups_per_tick, audit_revisions, inquiries_per_step, call_retries
  roles.py    + DISPLAY (moved from call.py), role_of_event
  inbox.py    + kind "violation" (from continuity)
  gitops.py   + Repo.commit_diff, Repo.restore_tree
  report.py   validate_report takes pass_id instead of tick
  tools.py    + "delegate" mode refuses writes like "preflight"
  verdict.py  VERDICT_SCHEMA, Verdict, validate_verdict              (new)
  call.py     + run_continuity_call, call_with_retry, TickFailed; CallRecord.base/commit
  packet.py   build_packet, mechanical_findings, changed_domains      (new)
  brief.py    + build_continuity_brief, about_status
  record.py   + PassRecord.name/verdict/revivals/paused; resumed records
  tick.py     TickState and the stages of a tick and of a zero-time pass
  step.py     StepState, StepResult, StepError, Refused, run_step, run_intervention,
              answer_inquiry, parse_answer                            (new; run_step moves here)
  decree.py   Decree, Answer, validate_decree, decree_cap_lines, mandatory_item, preflight (new)
tests/
  fakes.py    + verdict_text, continuity_with; quiet_all includes continuity
  test_verdict.py test_packet.py test_continuity_call.py test_followup.py test_audit.py
  test_step.py test_decree.py test_inquiry.py
```

---

### Task 1: Foundations: limits, roles, inbox, git, pass ids

**Files:**
- Modify: `chronicler/config.py`, `chronicler/roles.py`, `chronicler/inbox.py`, `chronicler/gitops.py`, `chronicler/report.py`, `chronicler/call.py`, `chronicler/tick.py`, `chronicler/tools.py`
- Test: `tests/test_config.py`, `tests/test_inbox.py`, `tests/test_gitops.py`, `tests/test_report.py`, `tests/test_call.py`, `tests/test_tools.py`

**Interfaces:**
- Produces:
  - `Limits`: `followups_per_tick=3`, `audit_revisions=3`, `inquiries_per_step=2`, `call_retries=1`.
  - `roles.DISPLAY` (the dict now in `call.py`; `call.py` imports it from `roles`). `roles.role_of_event(event_id: str) -> str | None`: the role whose `CODE` is the third dash-separated part of `evt-<pass>-<code>-<n>`, else `None`.
  - `inbox.KINDS` gains `"violation"`. `Inbox.add` accepts `kind="violation"` only with `from_="continuity"` and `to` in `DOMAIN_ROLES`; any other source for it raises `ValueError`.
  - `Repo.commit_diff(sha: str, paths: list[str]) -> str`: `git diff --no-renames <sha>^ <sha> -- <paths>` in the main folder, paths repo-relative; `""` when nothing changed or `paths` is empty.
  - `Repo.restore_tree(ref: str, under: str, subject: str) -> str | None`: make `under/` in the main folder equal to its content at `ref` (files added since are removed), commit with `subject` and return the new head, or `None` when nothing differs. History moves forward; nothing is reset, so the result can be pushed without force.
  - `validate_report(..., pass_id: str, ...)` replaces `tick: int`; the event id pattern is `evt-{pass_id}-{CODE[role]}-\d+` and the error text says `must match evt-{pass_id}-<code>-<n>`.
  - `CallContext.pass_id: str = ""`; `__post_init__` sets it to `f"T{tick}"` when empty. Call names use it. `commit_subject(world: str, pass_id: str, end: str, role: str, events: list[dict]) -> str`.
  - `ToolBox.write_file` refuses in mode `"delegate"` with the same message form as `"preflight"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_plan3_limits():
    l = Limits()
    assert (l.followups_per_tick, l.audit_revisions, l.inquiries_per_step, l.call_retries) == (3, 3, 2, 1)

def test_role_of_event():
    assert role_of_event("evt-T37-eco-2") == "economy" and role_of_event("evt-P4-con-1") == "conflict"
    assert role_of_event("x-1") is None and role_of_event("evt-T1-zzz-1") is None

def test_violation_kind():
    ib = Inbox()
    it = ib.add(2, "continuity", "economy", "violation", ["karth"], "110-01-01", "audit-T2", False, "Fix it.")
    assert it.kind == "violation" and ib.pending_for("economy") == [it]
    with pytest.raises(ValueError):
        ib.add(2, "factions", "economy", "violation", [], "110-01-01", "x", False, "t")
    with pytest.raises(ValueError):
        ib.add(2, "continuity", "continuity", "violation", [], "110-01-01", "x", False, "t")

def test_commit_diff_and_restore_tree(repo):
    w = repo.main / "worlds/testia"
    base = repo.head()
    (w / "factions/new.md").write_text("x\n", encoding="utf-8")
    sha = repo.commit_main("add new")
    assert "factions/new.md" in repo.commit_diff(sha, ["worlds/testia/factions"])
    assert repo.commit_diff(sha, ["worlds/testia/economy"]) == ""
    head = repo.restore_tree(base, "worlds/testia", "reset")
    assert head is not None and not (w / "factions/new.md").exists()
    assert repo._m("rev-list", "--count", f"{base}..HEAD").strip() == "2"
    assert repo.restore_tree(base, "worlds/testia", "again") is None

def test_report_pass_id():
    d = ok(); d["events"][0]["id"] = "evt-P4-fac-1"
    r, errs = validate_report(d, role="factions", pass_id="P4", mode="tick", period=P, cal=CAL,
                              ran_before=[], pending_ids=set())
    assert errs == []

def test_delegate_mode_refuses_writes(world):
    box = ToolBox("factions", world, [], "delegate", Limits())
    with pytest.raises(ToolError, match="delegate"):
        box.write_file("factions/x.md", "x\n")
```

Update the existing calls of `validate_report` (`tick=3` → `pass_id="T3"`) and `commit_subject` (`37` → `"T37"`) in the tests.

- [ ] **Step 2: Run** `python -m pytest tests/test_config.py tests/test_inbox.py tests/test_gitops.py tests/test_report.py tests/test_call.py tests/test_tools.py -v`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the interfaces above. In `tick.py`, pass `ctx.pass_id` where `tick` was passed.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: pass ids, violation inbox kind, commit diffs and tree restore`.

---

### Task 2: The verdict (§9.1, §9.2)

**Files:**
- Create: `chronicler/verdict.py`, `tests/test_verdict.py`

**Interfaces:**
- Consumes: `report._obj`, `report._arr`, `report.schema_errors`-style path formatting (reuse `_path`), `Index`, `DOMAIN_ROLES`.
- Produces:
  - `VERDICT_SCHEMA`, strict (every key required, no extra keys):
    `mode` ∈ {audit, preflight}; `result` ∈ {pass, fail}; `violations[]` {`agent` ∈ DOMAIN_ROLES, `file`, `rule`, `stands`, `fix`}; `mandatory[]` {`id`, `reflected`: bool}; `proposals[]` {`from` ∈ DOMAIN_ROLES, `target` ∈ {canon, technology}, `accepted`: bool, `reason`, `written`}; `revivals[]` {`id`, `approved`: bool, `reason`}; `canon_changes[]` {`file`, `action` ∈ {added, deleted, merged, replaced, pinned}, `id`}; `inquiries[]` {`event`, `boundary`}; `pending`: [str]; `preflight` {`status` ∈ {accepted, declined, needs_confirmation, none}, `conflicts`: [str]}; `notes`: str.
  - `@dataclass Verdict` with those fields (`preflight` a dict).
  - `validate_verdict(data: dict, *, mode: str, roles_in_pass: list[str], mandatory_ids: set[str], index: Index) -> tuple[Verdict | None, list[str]]`. Errors start with the field path. Rules beyond the schema:
    - `mode` equals the `mode` argument.
    - audit: `result` is `fail` exactly when `violations` is non-empty; each `violations[i].agent` and `proposals[i].from` is in `roles_in_pass`; the set of `mandatory[i].id` equals `mandatory_ids`; each `revivals[i].id` is a tombstone in `index`; each `inquiries[i].event` has a role by `role_of_event` that is in `roles_in_pass`; `preflight.status` is `none`.
    - preflight: `preflight.status` is not `none`; `violations`, `canon_changes` and `revivals` are empty.

- [ ] **Step 1: Write the failing tests** (`audit_ok()` returns a passing audit dict with empty lists, `preflight.status="none"`, `notes="None."`; `check(d, mode="audit")` calls `validate_verdict(d, mode=mode, roles_in_pass=["environment", "economy"], mandatory_ids=set(), index=Index())`.)

```python
def test_valid_audit_and_preflight():
    v, errs = check(audit_ok())
    assert errs == [] and v.result == "pass"
    d = audit_ok(); d.update(mode="preflight", preflight={"status": "needs_confirmation", "conflicts": ["d-1"]})
    v, errs = check(d, mode="preflight")
    assert errs == [] and v.preflight["conflicts"] == ["d-1"]

@pytest.mark.parametrize("mutate,field", [
    (lambda d: d.update(result="fail"), "result"),
    (lambda d: d.update(result="fail", violations=[{"agent": "arcana", "file": "arcana/x.md",
                                                    "rule": "r", "stands": "s", "fix": "f"}]), "violations[0].agent"),
    (lambda d: d.update(mandatory=[{"id": "D-9", "reflected": True}]), "mandatory"),
    (lambda d: d.update(revivals=[{"id": "ghost", "approved": True, "reason": ""}]), "revivals[0].id"),
    (lambda d: d.update(inquiries=[{"event": "evt-T1-fac-1", "boundary": "b-1"}]), "inquiries[0].event"),
    (lambda d: d.update(mode="preflight"), "mode"),
    (lambda d: d.update(extra=1), "(root)"),
])
def test_invalid_verdicts_named(mutate, field):
    d = audit_ok(); mutate(d)
    v, errs = check(d)
    assert v is None and any(e.startswith(field) for e in errs)

def test_preflight_needs_status():
    d = audit_ok(); d["mode"] = "preflight"
    v, errs = check(d, mode="preflight")
    assert v is None and errs[0].startswith("preflight.status")
```

- [ ] **Step 2: Run** `python -m pytest tests/test_verdict.py -v`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement** `chronicler/verdict.py`.
- [ ] **Step 4: Run** `python -m pytest tests/test_verdict.py -v`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: verdict schema and validation`.

---

### Task 3: Continuity calls and retries

**Files:**
- Modify: `chronicler/call.py`, `chronicler/record.py`, `tests/fakes.py`
- Create: `tests/test_continuity_call.py`

**Interfaces:**
- Consumes: `VERDICT_SCHEMA`, `validate_verdict`, `minimal_set(..., changed_domains=...)`, everything `run_agent_call` uses.
- Produces:
  - `CallRecord` gains `base: str = ""` (master head at `start_call`) and `commit: str | None = None` (the merge commit, `None` when nothing merged). `run_agent_call` fills both.
  - `run_agent_call(ctx, role, brief, dossier_own, dossier_foreign, mode="tick", *, ordinary: bool = False, file_report: bool = True) -> CallRecord`. `ordinary=True` files every `inbox_out` with `urgent=False` (requests raised in a follow-up, §10.3). `file_report=False` skips step 7 of Plan 2 (filing) and the append to `ctx.ran`; used for the delegate call of Task 9. A `mode="revision"` call builds its `ToolBox` in `revision` mode.
  - Refactor: the parse-validate-correct loop and the lint-revise-merge sequence become private helpers shared by both entry points. Domain behaviour is unchanged; Plan 2's tests stay green.
  - `run_continuity_call(ctx: CallContext, brief: dict, mode: str, *, changed_domains: list[str], roles_in_pass: list[str], mandatory_ids: set[str]) -> tuple[Verdict, CallRecord]`:
    - `ctx.call_no += 1`, name `<pass_id>-<n>-continuity`, `commit_main` the app's changes, `start_call`.
    - `ToolBox("continuity", agent_world, minimal_set("continuity", [], [], changed_domains), mode, limits)`, the Continuity prompt, `cfg.models["continuity"]`, `output_schema=VERDICT_SCHEMA`; corrections as for reports, then `CallFailed("invalid_report")`.
    - `mode="audit"`: lint (`role="continuity"`, `dossier_own=[]`), one lint revision, partial merge on a second failure, all as in `run_agent_call`. Subject `[<world>] <pass_id> <end> | Continuity: pass` or `... | Continuity: fail, <n> violations`.
    - `mode="preflight"`: nothing is committed or merged; `discard_call(name)` always.
    - On any exception: `discard_call` and re-raise. `ctx.ran` is not changed. `CallRecord.report` is `asdict(verdict)`.
  - `class TickFailed(Exception)` with `role: str`, `reason: str`, `detail: str`.
  - `call_with_retry(ctx: CallContext, role: str, fn: Callable[[], T], notes: list[str]) -> T`: runs `fn`; on `CallFailed` appends `"<role> call failed (<reason>); retried"` to `notes` and runs it again, up to `limits.call_retries` times; then raises `TickFailed(role, reason, detail)`. Each attempt starts from scratch, because `run_*_call` already discarded its branch.
- `tests/fakes.py`:
  - `verdict_text(**fields) -> str`: a valid passing audit verdict as JSON, with `fields` laid over it; `result` becomes `"fail"` when `violations` is given and `result` is not.
  - `continuity_with(audit=None, preflight=None, writes=None)`: a script function for `scripted_agent`. It reads the brief's `mode`; for `audit` it first writes each `(path, content)` in `writes` in one turn, then returns `verdict_text(**(audit or {}))`; for `preflight` it returns `verdict_text(mode="preflight", preflight=preflight or {"status": "accepted", "conflicts": []})`.
  - `quiet_all()` adds `"continuity": continuity_with()`.

- [ ] **Step 1: Write the failing tests** (fixture `ctx` as in `tests/test_call.py`)

```python
def test_audit_merges_canon_and_returns_verdict(ctx):
    line = "- [c-2] (about: karth) Karth mints silver. (source: evt-T1-eco-1)\n"
    general = (ctx.cfg.repo / ctx.cfg.world_rel / "canon/general.md").read_text(encoding="utf-8")
    new = general.replace("## Boundaries", line + "\n## Boundaries")
    ctx.client = FakeClient(scripted_agent({"continuity": continuity_with(writes=[("canon/general.md", new)])}))
    v, rec = run_continuity_call(ctx, {"mode": "audit"}, "audit", changed_domains=["economy"],
                                 roles_in_pass=["economy"], mandatory_ids=set())
    assert v.result == "pass" and rec.merged == ["canon/general.md"] and rec.commit
    assert ctx.repo._m("log", "-1", "--format=%s").endswith("| Continuity: pass")
    assert ctx.ran == [] and ctx.repo.call_branches() == []

def test_preflight_writes_nothing(ctx):
    head = ctx.repo.head()
    ctx.client = FakeClient(scripted_agent({"continuity": lambda f, kw: [
        response(tool("write_file", {"path": "canon/general.md", "content": "x\n"}, "w"), stop="tool_use"),
        response(text(verdict_text(mode="preflight", preflight={"status": "accepted", "conflicts": []})))]}))
    v, rec = run_continuity_call(ctx, {"mode": "preflight"}, "preflight", changed_domains=[],
                                 roles_in_pass=[], mandatory_ids=set())
    assert v.preflight["status"] == "accepted" and rec.written == []
    assert "preflight" in ctx.client.calls[1]["messages"][-1]["content"][0]["content"]
    assert ctx.repo.head() == head and ctx.repo.call_branches() == []

def test_invalid_verdict_twice_fails(ctx):
    ctx.client = FakeClient(scripted_agent({"continuity": lambda f, kw: [response(text("{}")), response(text("{}"))]}))
    with pytest.raises(CallFailed) as e:
        run_continuity_call(ctx, {"mode": "audit"}, "audit", changed_domains=[], roles_in_pass=[], mandatory_ids=set())
    assert e.value.reason == "invalid_report"

def test_retry_then_success_and_double_failure(ctx):
    attempts = []
    def fn():
        attempts.append(1)
        if len(attempts) == 1:
            raise CallFailed("refusal")
        return "ok"
    notes = []
    assert call_with_retry(ctx, "economy", fn, notes) == "ok" and "retried" in notes[0]
    with pytest.raises(TickFailed) as e:
        call_with_retry(ctx, "economy", lambda: (_ for _ in ()).throw(CallFailed("api", "down")), [])
    assert (e.value.role, e.value.reason) == ("economy", "api")

def test_ordinary_files_requests_not_urgent(ctx):
    ctx.ran[:] = ["population"]
    ctx.client = FakeClient(scripted_agent({"factions": quiet_with(inbox_out=[
        {"to": "population", "kind": "effect", "about": ["karth-city"], "when": "105-01-01", "urgent": True, "text": "Now."}])}))
    run_agent_call(ctx, "factions", {"mode": "tick"}, ["factions/karth.md"], [], ordinary=True)
    assert ctx.inbox.pending_for("population")[0].urgent is False
```

- [ ] **Step 2: Run** `python -m pytest tests/test_continuity_call.py -v`. Expected: FAIL on imports.
- [ ] **Step 3: Implement** the refactor, `run_continuity_call`, `TickFailed`, `call_with_retry` and the fakes.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: continuity calls, call retries and ordinary follow-up requests`.

---

### Task 4: The packet and the Continuity briefs (§8.2, §9.1)

**Files:**
- Create: `chronicler/packet.py`, `tests/test_packet.py`
- Modify: `chronicler/brief.py`, `tests/test_brief.py`

**Interfaces:**
- Consumes: `CallRecord`, `Repo.commit_diff`, `Inbox`, `Index`, `parse_canon`, `expired`, `orphaned`, `FOLDER`, `DOMAIN_ROLES`.
- Produces:
  - `call_summary(rec: CallRecord) -> dict`: the YAML-safe part of a call that the packet and a paused tick need: `name`, `role`, `mode`, `period` (the call brief's `period`), `mandatory` (ids from the call brief), `events`, `inquiries`, `tagged_log` (lines of `report.log` containing `[contradiction]` or `[high]`), `shared_proposals`, `read_log` (`{"path", "class"}`), `merged`, `base`, `commit`. Calls of Continuity also get a summary but the packet leaves them out.
  - `changed_domains(summaries: list[dict]) -> list[str]`: domain roles with a non-empty `merged`, in pipeline order, each once.
  - `mechanical_findings(world: Path, index: Index, inbox: Inbox, tick: int, today: WorldDate, limits: Limits, merged: list[str]) -> dict` with keys:
    - `expired`: ids of canon lines (all files under `canon/`) whose `until` is before `today`;
    - `orphaned`: ids whose `about` entities are none of them active;
    - `tombstone_mentions`: `{"path", "id"}` for each tombstone id found as a whole word (`\b<id>\b`) in the text of a merged entity path, skipping the file's own id;
    - `overdue`: `{"id", "to", "created_tick"}` from `inbox.overdue(tick, limits)`;
    - `pinned`: ids of canon lines whose `source` starts with `pin` (convention: Continuity writes a pin as `(source: pin-T<tick>)`; Plan 5 puts it in the prompt);
    - `carried`: ids of pending inbox items of kind `violation`.
  - `build_packet(*, repo: Repo, cfg: AppConfig, world: Path, pass_id: str, period: dict | None, calls: list[dict], inbox: Inbox, index: Index, tick: int, today: WorldDate) -> dict` with keys in this order: `pass`, `period`, `calls`, `pending`, `index`, `findings`. `calls` are `call_summary` dicts, so calls made before an Inquiry pause are audited too.
    - `calls`: one dict per domain call (Continuity left out): the summary's `name, role, mode, period, mandatory, events, inquiries, tagged_log, shared_proposals, read_log`, plus `diff` (`repo.commit_diff(commit, [<world_rel>/<folder> for each domain folder] + [<world_rel>/technology])`, `""` when `commit` is `None`).
    - `pending`: each pending inbox item as `{"id", "from", "to", "kind", "about", "when", "urgent", "text"}`.
    - `index`: `{"records": [...], "tombstones": [...]}`. Records: every index record whose path is in some call's `merged`, plus the records they link to; fields `id, name, type, owner, status, region, summary, links, ongoing, as_of`. Tombstones: those referenced by the records' `refs` or `links`, fields `id, name, type, region, fate, epitaph, ended`. Sorted by id.
    - `findings`: `mechanical_findings(...)` over all merged paths.
  - In `brief.py`:
    - `about_status(index: Index, ids: list[str]) -> list[dict]`: `{"id", "status"}` with status `active`, `ended` (ended but not archived), `tombstone` or `unknown`.
    - `build_continuity_brief(mode: str, *, world_notes: str, packet: dict | None = None, text: str | None = None, kind: str | None = None, about: list[dict] | None = None, date: str | None = None) -> dict`. Audit: `{"mode": "audit", **packet, "world_notes": world_notes}`. Preflight: `{"mode": "preflight", "text", "kind", "about", "date", "world_notes"}`.

- [ ] **Step 1: Write the failing tests**

```python
def test_findings(world):
    g = world / "canon/general.md"
    g.write_text(g.read_text(encoding="utf-8").replace(
        "## Decrees\n", "## Decrees\n- [d-2] (about: karth) A fair each spring. (source: D-2) [until: 101-01-01]\n"
        "- [d-3] (about: ghost) Ghost law. (source: D-3)\n- [p-1] (about: karth) Pinned. (source: pin-T1)\n"), encoding="utf-8")
    ix = build_index(world)
    ix.tombstones["old-king"] = Tombstone("old-king", "Old King", [], "person", "factions", "lowlands",
                                          "died", "a king", "99-01-01", "_archive/factions/old-king.md")
    (world / "factions/karth.md").write_text((world / "factions/karth.md").read_text(encoding="utf-8")
                                             + "Heir of old-king.\n", encoding="utf-8")
    ib = Inbox(); ib.add(1, "conflict", "factions", "effect", [], "100-01-01", "x", False, "t")
    ib.add(3, "continuity", "economy", "violation", [], "100-01-01", "x", False, "t")
    f = mechanical_findings(world, ix, ib, 4, WorldDate(110, 1, 1), Limits(), ["factions/karth.md"])
    assert f["expired"] == ["d-2"] and f["orphaned"] == ["d-3"] and f["pinned"] == ["p-1"]
    assert f["tombstone_mentions"] == [{"path": "factions/karth.md", "id": "old-king"}]
    assert [o["id"] for o in f["overdue"]] == ["req-T1-1"] and f["carried"] == ["req-T3-1"]

def test_packet_groups_calls(ctx):
    ctx.client = FakeClient(scripted_agent({"factions": quiet_with(
        events=[{"id": "evt-T1-fac-1", "date": "105-01-01", "summary": "A new council.", "caused_by": [],
                 "affects": ["karth"], "importance": 3}], log="[contradiction] the river was dry\nfine")}))
    rec = run_agent_call(ctx, "factions", {"mode": "tick", "mandatory": [{"id": "D-1"}]}, ["factions/karth.md"], [])
    s = load_yaml(dump_yaml(call_summary(rec)))              # summaries survive state.yaml
    p = build_packet(repo=ctx.repo, cfg=ctx.cfg, world=ctx.cfg.repo / ctx.cfg.world_rel, pass_id="T1",
                     period={"from": "100-01-02", "to": "110-01-01"}, calls=[s], inbox=ctx.inbox,
                     index=ctx.index, tick=1, today=WorldDate(110, 1, 1))
    assert list(p) == ["pass", "period", "calls", "pending", "index", "findings"]
    c = p["calls"][0]
    assert c["mandatory"] == ["D-1"] and c["tagged_log"] == ["[contradiction] the river was dry"]
    assert "factions/karth.md" in c["diff"]
    assert {r["id"] for r in p["index"]["records"]} == {"karth", "karth-city"}
    assert changed_domains([s]) == ["factions"] and s["commit"] == rec.commit

def test_continuity_briefs(world):
    ix = build_index(world)
    b = build_continuity_brief("preflight", world_notes="", text="Velm falls.", kind="instant",
                               about=about_status(ix, ["velm", "nowhere"]), date="110-01-01")
    assert list(b) == ["mode", "text", "kind", "about", "date", "world_notes"]
    assert b["about"] == [{"id": "velm", "status": "active"}, {"id": "nowhere", "status": "unknown"}]
    assert build_continuity_brief("audit", world_notes="n", packet={"pass": "T1"}) == \
        {"mode": "audit", "pass": "T1", "world_notes": "n"}
```

- [ ] **Step 2: Run** `python -m pytest tests/test_packet.py tests/test_brief.py -v`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** `chronicler/packet.py` and the brief functions.
- [ ] **Step 4: Run** the same command. Expected: all pass.
- [ ] **Step 5: Commit** `feat: audit packet, mechanical findings and continuity briefs`.

---

### Task 5: Tick stages, resumable records and the follow-up round (§10.3 step 3)

**Files:**
- Modify: `chronicler/tick.py`, `chronicler/record.py`, `tests/test_record.py`, `tests/test_tick.py`
- Create: `tests/test_followup.py`

**Interfaces:**
- Consumes: `run_agent_call(..., ordinary=True)`, `call_with_retry`, `Inbox.urgent_for_followup`.
- Produces in `record.py`:
  - `PassRecord` gains `name: str | None = None` (path override such as `ticks/P-0004-decree.md`), `verdict: dict | None = None`, `revivals: list[str]` (default empty), `paused: bool = False`. Frontmatter adds `revivals` and `paused` after `ended`. The title is `# Tick <n>`, or `# Pass <name stem>` when `name` is set. The `## Verdict` section holds the verdict as a YAML fence, or `(none)`.
  - `write_record(world, rec, resume: bool = False) -> str`. With `resume=True` and an existing file: the new frontmatter merges the old one (`reads` per role in first-read order, `changed` and `ended` unions in order, `calls` summed, `revivals` union, `paused` from the new record) and the body is the old body, then `\n# Tick <n>, resumed\n\n`, then the new body without its title.
- Produces in `tick.py`:
  - `@dataclass TickState`: `tick: int`, `pass_id: str`, `period: Period`, `zero_time: bool`, `mandatory: list[dict]`, `roles: list[str]`, `events: list[dict]`, `ran: list[str]`, `call_no: int`, `start_active: list[str]`, `next_role: str | None`, `notes: list[str]`, `revivals: list[str]`, `verdict: dict | None`, `done: list[dict]` (the `call_summary` of every finished call of the pass, in order), and runtime-only `calls: list[CallRecord]` (calls of this run only, for the pass record body). `to_dict() -> dict` (YAML-safe, no `calls`, period as `{"start", "end"}`) and `TickState.from_dict(d) -> TickState` (empty `calls`). Every stage appends each finished call to both `calls` and `done`; `end_tick` computes `changed` from `done`.
  - `make_ctx(app, cal, ts) -> CallContext`: loads inbox, state and index from the main world; `ran` and `call_no` come from `ts` and are written back by each stage.
  - `start_tick(app, cal, period, mandatory: list[dict]) -> TickState`: Plan 2's start step. `roles` = `DOMAIN_ROLES` without `arcana` when magic is `none`. `start_active` = ids active in the index after the sweep.
  - `run_agents(app, cal, ts, ctx) -> list[dict]`: Plan 2's agent loop from `ts.next_role` (or the first role) to the end of `ts.roles`. Every brief carries `mandatory=ts.mandatory`, and the `about` ids of the mandatory items join the dossier seeds (§10.4 rule 1). A zero-time pass (`ts.zero_time`) builds briefs with `period=None` and `date=<today>`. Calls go through `call_with_retry`. It returns the Inquiry triggers raised so far (each `{"question", "boundary", "agent", "event": "", "late": False}` from report `inquiries`); this task only notes them in `ts.notes` as `inquiry from <role>: <question>` and returns `[]`. Task 9 makes it stop and return them.
  - `run_followups(app, cal, ts, ctx) -> None`: `importance[item.id]` = the importance of the event in `ts.events` whose id equals `item.source`, else 0. `items = ctx.inbox.urgent_for_followup(ctx.ran, importance, limits.followups_per_tick)`. Before each, stop with the note `"call ceiling reached; follow-ups left for the next tick"` when `ctx.call_no + 1 >= limits.calls_per_tick`. Each item is served by `run_agent_call(ctx, item.to, brief, own, foreign, mode="revision", ordinary=True)`, where the brief has `mode="tick"`, `inbox=[item]`, `revision=[f"Apply the urgent request {item.id} now: {item.text}"]` and a dossier built with `seeds=item.about`.
  - `end_tick(app, cal, ts, ctx) -> PassRecord`: Plan 2's end step, writing `verdict` and `revivals` into the record.
  - `run_tick(app, cal, period, mandatory=()) -> PassRecord`: `start_tick`, `run_agents`, `run_followups`, `end_tick`. `run_step` stays in `tick.py` until Task 7.
  - Domain agents stop at `limits.calls_per_tick` as in Plan 2; the audit reserve comes in Task 6.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_record.py
def test_resumed_record_merges(world):
    p = Period(WorldDate(100, 1, 1), WorldDate(110, 1, 1))
    a = PassRecord(1, p, "", "", [_call("T1-1-factions", "factions", ["population/karth-city.md"])],
                   changed=["karth"], paused=True)
    write_record(world, a)
    b = PassRecord(1, p, "", "", [_call("T1-2-economy", "economy", ["factions/velm.md"])],
                   changed=["velm"], verdict={"result": "pass"})
    write_record(world, b, resume=True)
    fm = read_recent(world, 2, 1)[0]
    assert fm["calls"] == 2 and fm["changed"] == ["karth", "velm"] and fm["paused"] is False
    assert fm["reads"] == {"factions": ["population/karth-city.md"], "economy": ["factions/velm.md"]}
    text = (world / "ticks/0001.md").read_text(encoding="utf-8")
    assert text.count("# Tick 1") == 2 and "# Tick 1, resumed" in text and "result: pass" in text

def test_named_record(world):
    rec = PassRecord(0, Period(WorldDate(99, 12, 30), WorldDate(100, 1, 1)), "", "", [], name="ticks/P-0004-decree.md")
    assert write_record(world, rec) == "ticks/P-0004-decree.md"
    assert (world / "ticks/P-0004-decree.md").read_text(encoding="utf-8").count("# Pass P-0004-decree") == 1

# tests/test_followup.py
def test_urgent_request_served_same_tick(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "conflict": quiet_with(
        events=[{"id": "evt-T1-con-1", "date": "105-01-01", "summary": "Velm is conquered.",
                 "caused_by": [], "affects": ["velm"], "importance": 5}],
        inbox_out=[{"to": "factions", "kind": "effect", "about": ["velm"], "when": "105-01-01",
                    "urgent": True, "text": "Velm is now ruled by Karth.", "source": "evt-T1-con-1"}])}))
    run_step(app, Span(years=10))
    firsts = [c for c in app.client.calls if is_first_turn(c) and role_of(c) == "factions"]
    assert len(firsts) == 2 and "Apply the urgent request req-T1-1" in firsts[1]["messages"][0]["content"]
    assert brief_of(firsts[1])["inbox"][0]["id"] == "req-T1-1"

def test_followups_capped_one_per_agent_and_call_name_source(app):
    out = [{"to": r, "kind": "effect", "about": [], "when": "105-01-01", "urgent": True, "text": f"to {r} {n}"}
           for r in ("environment", "population", "economy", "factions") for n in (1, 2)]
    app.client = FakeClient(scripted_agent({**quiet_all(), "conflict": quiet_with(inbox_out=out)}))
    rec = run_step(app, Span(years=1)).ticks[0]
    served = [c.role for c in rec.calls if c.mode == "revision"]
    assert len(served) == 3 and len(set(served)) == 3       # sources are call names: importance 0, still served

def test_followup_requests_are_ordinary(app):
    # factions' follow-up raises an urgent request to population; it is filed with urgent False
    ...
    assert all(not i.urgent for i in load_inbox(app.main_world).pending_for("population"))

def test_tick_state_round_trip():
    ts = TickState(3, "T3", Period(WorldDate(100, 1, 1), WorldDate(105, 1, 1)), False, [{"id": "D-1"}],
                   ["environment", "economy"], [{"id": "evt-T3-env-1"}], ["environment"], 2, ["karth"],
                   "economy", [], [], None, [{"name": "T3-1-environment", "merged": []}], calls=[])
    d = load_yaml(dump_yaml(ts.to_dict()))
    assert TickState.from_dict(d) == ts
```

The `...` test scripts factions with one turn on its first call and, on its revision call, a report whose `inbox_out` has `urgent: true`.

- [ ] **Step 2: Run** `python -m pytest tests/test_record.py tests/test_followup.py -v`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the record changes, `TickState` and the stages.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: tick stages, resumable pass records and the follow-up round`.

---

### Task 6: Audit and verdict application (§9.1, §10.3 step 4)

**Files:**
- Modify: `chronicler/tick.py`, `tests/test_tick.py`
- Create: `tests/test_audit.py`

**Interfaces:**
- Consumes: `build_packet`, `changed_domains`, `build_continuity_brief`, `run_continuity_call`, `call_with_retry`, `restore`, `owner_of`.
- Produces:
  - Domain agents stop when `ctx.call_no >= limits.calls_per_tick - 1`, keeping one slot for the audit (update `test_ceiling_and_refusals`: with `calls_per_tick=3` the record has two domain calls and the audit).
  - `run_audit(app, cal, ts, ctx) -> Verdict`: packet over `ts.done`, `call_with_retry(ctx, "continuity", lambda: run_continuity_call(ctx, brief, "audit", changed_domains=..., roles_in_pass=ts.ran, mandatory_ids={m["id"] for m in ts.mandatory}))`. Appends the record to `ts.calls` and sets `ts.verdict = asdict(verdict)`. It always runs, whatever the call count.
  - `apply_verdict(app, cal, ts, ctx, verdict) -> None`, in order:
    - Violations in verdict order. The first `limits.audit_revisions`, while `ctx.call_no < limits.calls_per_tick`, each get one call `run_agent_call(ctx, v.agent, brief, own, [], mode="revision")` with `revision=[f"{v.file}: {v.rule}. The version that stands: {v.stands}. Fix: {v.fix}"]` and `own = [v.file]` when `owner_of(v.file) == v.agent` and the file exists in the main world, else `[]`. The brief's dossier is `Dossier([DossierItem(<id>, v.file, "violation")], [], [])` for that file, or empty. A `CallFailed` here is not retried: the violation is carried.
    - Each violation not served, or whose call failed, is carried: `inbox.add(ts.tick, "continuity", v.agent, "violation", [id of v.file in the index] or [], str(ts.period.end), f"audit-{ts.pass_id}", False, f"{v.rule}. The version that stands: {v.stands}. Fix: {v.fix}")`. Save the inbox.
    - `ts.revivals` = ids of approved revivals.
    - Verdict `inquiries` are noted as `late inquiry: <event> <boundary>` (Task 9 pauses on them).
  - `start_tick` restores revivals first: for each id in `read_recent(world, tick, 1)[0].get("revivals", [])` that is still a tombstone, `restore(world, index, id)` and note `revived <id>`; then the sweep runs as before.
  - `run_tick` becomes `start_tick`, `run_agents`, `run_followups`, `run_audit`, `apply_verdict`, `end_tick`.

- [ ] **Step 1: Write the failing tests**

```python
def test_audit_last_with_packet(app):
    app.client = FakeClient(scripted_agent(quiet_all()))
    rec = run_step(app, Span(years=10)).ticks[0]
    assert rec.calls[-1].role == "continuity" and rec.verdict["result"] == "pass"
    b = brief_of([c for c in app.client.calls if role_of(c) == "continuity"][0])
    assert b["mode"] == "audit" and [c["role"] for c in b["calls"]] == list(DOMAIN_ROLES)
    assert "findings" in b and "world_notes" in b

def test_violations_revised_and_carried(app):
    v = lambda a, f: {"agent": a, "file": f, "rule": "c-1", "stands": "Grain.", "fix": "Say grain."}
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": continuity_with(audit={"violations": [
        v("factions", "factions/karth.md"), v("economy", "canon/general.md"),
        v("population", "factions/velm.md"), v("conflict", "conflicts/border-feud.md")]})}))
    rec = run_step(app, Span(years=10)).ticks[0]
    rev = [c for c in rec.calls if c.mode == "revision"]
    assert [c.role for c in rev] == ["factions", "economy", "population"]
    assert rev[0].brief["dossier"]["own"] == [{"path": "factions/karth.md", "reason": "violation"}]
    assert rev[1].brief["dossier"]["own"] == [] and rev[2].brief["dossier"]["own"] == []   # canon / foreign file
    items = [i for i in load_inbox(app.main_world).items if i.kind == "violation"]
    assert [(i.to, i.about) for i in items] == [("conflict", ["border-feud"])]

def test_failed_revision_is_carried(app):
    app.client = FakeClient(scripted_agent({**quiet_all(),
        "continuity": continuity_with(audit={"violations": [{"agent": "economy", "file": "economy/x.md",
                                                             "rule": "r", "stands": "s", "fix": "f"}]}),
        "economy": revision_refuses(quiet_with())}))
    run_step(app, Span(years=10))
    assert [i.to for i in load_inbox(app.main_world).items if i.kind == "violation"] == ["economy"]

def test_revival_restored_next_tick(app):
    archive_entity(app, "velm")                               # moves factions/velm.md to _archive, committed and pushed
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": continuity_with(
        audit={"revivals": [{"id": "velm", "approved": True, "reason": "returns"}]})}))
    r = run_step(app, Span(years=10))
    assert r.ticks[0].revivals == ["velm"] and not (app.main_world / "factions/velm.md").exists()
    run_step(app, Span(years=10))
    assert (app.main_world / "factions/velm.md").exists()
```

`revision_refuses(script)` (in `tests/fakes.py`) behaves like `script` on a call whose brief has no `revision` and returns `response(stop="refusal")` on a revision call. `archive_entity` is a helper in `tests/test_audit.py`.

- [ ] **Step 2: Run** `python -m pytest tests/test_audit.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the audit stage, `apply_verdict`, the revival restore and the ceiling reserve.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: continuity audit each tick with verdict revisions, carried violations and revivals`.

---

### Task 7: Step and failure handling (§10.10)

**Files:**
- Create: `chronicler/step.py`, `tests/test_step.py`
- Modify: `chronicler/tick.py` (remove `run_step`, `StepError`, `StepResult`), `tests/test_tick.py`, `tests/test_followup.py`, `tests/test_audit.py` (imports)

**Interfaces:**
- Consumes: `run_tick`, `TickFailed`, `Repo.reset_main`, `DISPLAY`.
- Produces in `step.py`:
  - `class StepError(Exception)`.
  - `@dataclass StepResult`: `prompt: int`, `ticks: list[PassRecord]`, `date: str`, `failure: str | None = None`, `paused: dict | None = None`.
  - `@dataclass StepState`: `prompts: list[int]`, `end: str`, `inquiries: int = 0`.
  - `run_step(app, span) -> StepResult`: Plan 2's checks, then `_run_ticks(app, cal, StepState([prompt], str(end)), first_mandatory=[])`, then tag and push.
  - `_run_ticks(app, cal, step: StepState, first_mandatory: list[dict]) -> tuple[list[PassRecord], str | None]` (records, failure). Before each tick `base = repo.head()`. On `TickFailed`: `repo.reset_main(base)` and stop with failure `f"{DISPLAY.get(e.role, 'Continuity')} failed ({e.reason}); {cur} to {step.end} was not simulated."`. `first_mandatory` goes to the first tick only.
  - In `run_step` (and every later flow that uses `_run_ticks`): if no tick finished and there is a failure, `repo.reset_main(f"P-{repo.live_prompts()[-1]:04d}")` and raise `StepError(failure)`; nothing is tagged. Otherwise tag, push and return the records, with `failure` set when the step ended early.

- [ ] **Step 1: Write the failing tests**

```python
def test_retry_once_then_step_completes(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": fail_first(quiet_with())}))
    r = run_step(app, Span(years=10))
    assert r.failure is None and any("economy call failed (refusal); retried" in n for n in r.ticks[0].notes)

def test_second_tick_fails_step_ends_early(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": fail_in_tick(2, quiet_with())}))
    r = run_step(app, Span(years=40))
    assert len(r.ticks) == 1 and r.failure.startswith("Economy failed (refusal); 120-01-01 to 140-01-01")
    assert app.repo.head() == app.repo.head(f"P-{r.prompt:04d}")
    assert load_state(app.main_world).date == "120-01-01" and app.repo.call_branches() == []

def test_first_tick_fails_prompt_abandoned(app):
    head, live = app.repo.head(), app.repo.live_prompts()
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": lambda f, kw: [response(stop="refusal")]}))
    with pytest.raises(StepError, match="Continuity failed"):
        run_step(app, Span(years=10))
    assert app.repo.head() == head and app.repo.live_prompts() == live
    assert not app.repo._m("status", "--porcelain").strip()
```

`fail_first(script)` refuses the first call of its role and then behaves like `script`; `fail_in_tick(n, script)` refuses every call of its role whose brief period starts in tick `n` (both in `tests/fakes.py`, keyed on `brief_of(kwargs)["period"]["from"]` and a call counter). Replace Plan 2's `test_call_failure_propagates` with these.

- [ ] **Step 2: Run** `python -m pytest tests/test_step.py -v`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement** `chronicler/step.py`, move `run_step` and update imports.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: retry a failed call once and end a step early on a failed tick`.

---

### Task 8: Decrees, preflight and zero-time passes (§9.2, §10.5)

**Files:**
- Create: `chronicler/decree.py`, `tests/test_decree.py`
- Modify: `chronicler/step.py`, `chronicler/tick.py`

**Interfaces:**
- Consumes: `run_continuity_call(..., "preflight", ...)`, `build_continuity_brief`, `about_status`, `parse_canon`, `CanonLine`, the tick stages.
- Produces in `decree.py`:
  - `@dataclass Decree`: `text: str`, `kind: str` (`instant`, `timed`, `permanent`), `until: str | None`, `about: list[str]`, `owners: list[str]` (roles called by a zero-time decree).
  - `validate_decree(d: Decree, cal: Calendar, today: WorldDate, magic_none: bool) -> list[str]`: kind is one of the three; `timed` needs a valid calendar `until` later than `today`; the others need `until is None`; `owners` are domain roles, not `arcana` when `magic_none`; `text` is non-empty.
  - `decree_cap_lines(world: Path, limits: Limits) -> list[CanonLine]`: the decree lines of `canon/general.md` when there are `limits.canon_decrees` or more, else `[]`.
  - `mandatory_item(id: str, kind: str, text: str, about: list[str], *, until: str | None = None, boundary: str | None = None, replaces: list[str] = ()) -> dict` with keys `id, kind, text, about, until, boundary, replaces`.
  - `preflight(ctx: CallContext, *, text: str, kind: str, about: list[str], world_notes: str) -> Verdict`: `run_continuity_call` in `preflight` mode with `changed_domains=[]`, `roles_in_pass=[]`, `mandatory_ids=set()` and a brief from `build_continuity_brief("preflight", ..., about=about_status(ctx.index, about), date=ctx.state.date)`. Its context is built like a zero-time pass's: `pass_id=f"P{prompt}"`, `tick` = the current `state.counters["tick"]`, the one-day period ending today.
- Produces in `tick.py`:
  - `run_zero_pass(app, cal, prompt: int, kind: str, mandatory: list[dict], roles: list[str]) -> PassRecord`: a `TickState` with `pass_id=f"P{prompt}"`, `zero_time=True`, `tick` = the current `state.counters["tick"]` (not taken), `period = Period(cal.add_days(d, -1), d)` for today `d` (validation and lint then accept only today), `roles` in pipeline order. Briefs show `period: None`. Then `run_agents`, `run_audit`, `apply_verdict`. No follow-up round, no date change, no texture ageing, no due items. Approved revivals are restored at the end of the pass. The record is `ticks/P-<prompt:04d>-<kind>.md`; commit `[<world>] P<prompt> <date> | end of pass`.
- Produces in `step.py`:
  - `@dataclass Refused`: `reason: str`, `notes: str = ""`.
  - `run_intervention(app, span: Span, decree: Decree, *, confirm: Callable[[Verdict], bool], pick_replacement: Callable[[list[CanonLine]], str | None]) -> StepResult | Refused`. Inside the lock:
    1. Guard; refuse while paused (`StepError`); `validate_decree` (errors → `StepError`); a non-zero span must be within `time_scale_limits`.
    2. `prompt = next_prompt()`; `id = f"D-{state.take('decree')}"`, in memory only.
    3. `preflight`. `declined` → `Refused("declined", verdict.notes)`. `needs_confirmation` and `confirm(verdict)` is false → `Refused("not confirmed", verdict.notes)`. `replaces` = the preflight conflicts that are canon line ids present in `canon/`.
    4. For `timed` and `permanent`: if `decree_cap_lines` is non-empty, `pick = pick_replacement(lines)`; `None` → `Refused("no decree chosen to replace")`; else add `pick` to `replaces`.
    5. Save the state, `commit_main(f"[<world>] P{prompt} <date> | decree {id}")`.
    6. Non-zero span: `_run_ticks(..., first_mandatory=[item])`. Zero span: `run_zero_pass(app, cal, prompt, "decree", [item], decree.owners)`; a `TickFailed` there resets to the last tag and raises `StepError`.
    7. Tag and push; return the `StepResult`.
    On any `Refused`, `master` and the tree are as before step 2.

- [ ] **Step 1: Write the failing tests** (`ok_confirm = lambda v: True`, `no_pick = lambda lines: None`)

```python
def test_timed_decree_first_tick_only(app):
    app.client = FakeClient(scripted_agent(quiet_all()))
    d = Decree("Karth bans the export of grain.", "timed", "130-01-01", ["karth"], [])
    r = run_intervention(app, Span(years=40), d, confirm=ok_confirm, pick_replacement=no_pick)
    tick1 = [brief_of(c) for c in app.client.calls if is_first_turn(c) and role_of(c) != "continuity"][:7]
    assert all(b["mandatory"][0]["id"] == "D-1" and b["mandatory"][0]["kind"] == "timed" for b in tick1)
    assert first_brief(app.client, "factions", tick=2)["mandatory"] == []
    pf = [brief_of(c) for c in app.client.calls if role_of(c) == "continuity" and brief_of(c)["mode"] == "preflight"][0]
    assert pf["about"] == [{"id": "karth", "status": "active"}] and pf["kind"] == "timed"
    assert len(r.ticks) == 2 and load_state(app.main_world).counters["decree"] == 2

def test_declined_and_unconfirmed(app):
    head = app.repo.head()
    for status, conf in (("declined", ok_confirm), ("needs_confirmation", lambda v: False)):
        app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": continuity_with(
            preflight={"status": status, "conflicts": ["magic"]})}))
        r = run_intervention(app, Span(years=1), Decree("Dragons rise.", "instant", None, [], []),
                             confirm=conf, pick_replacement=no_pick)
        assert isinstance(r, Refused) and app.repo.head() == head
        assert [role_of(c) for c in app.client.calls] == ["continuity"]

def test_confirmed_conflict_and_decree_cap(app):
    app.cfg = replace(app.cfg, limits=replace(app.cfg.limits, canon_decrees=1))
    picked = []
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": continuity_with(
        preflight={"status": "needs_confirmation", "conflicts": ["c-1", "magic"]})}))
    run_intervention(app, Span(years=1), Decree("Tithes end.", "permanent", None, ["karth"], []),
                     confirm=ok_confirm, pick_replacement=lambda lines: picked.append([l.id for l in lines]) or "d-1")
    assert picked == [["d-1"]]
    assert first_brief(app.client, "economy")["mandatory"][0]["replaces"] == ["c-1", "d-1"]

def test_zero_time_decree(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "factions": quiet_with(events=[
        {"id": "evt-P2-fac-1", "date": "100-01-01", "summary": "Velm swears fealty.", "caused_by": [],
         "affects": ["velm"], "importance": 4}])}))
    r = run_intervention(app, Span(), Decree("Velm swears fealty to Karth.", "instant", None, ["velm"], ["factions"]),
                         confirm=ok_confirm, pick_replacement=no_pick)
    assert [role_of(c) for c in app.client.calls if is_first_turn(c)] == ["continuity", "factions", "continuity"]
    assert brief_of([c for c in app.client.calls if role_of(c) == "factions"][0])["period"] is None
    assert (app.main_world / "ticks/P-0002-decree.md").exists()
    assert load_state(app.main_world).date == "100-01-01" and app.repo.live_prompts()[-1] == r.prompt == 2
```

`first_brief(client, role, tick=1)` returns `brief_of` of that role's first turn in the given tick (add it to `tests/fakes.py`). `quiet_with` brings `as_of` to the brief's `period.to`, or to its `date` when `period` is `None`.

- [ ] **Step 2: Run** `python -m pytest tests/test_decree.py -v`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement** `chronicler/decree.py`, `run_zero_pass` and `run_intervention`.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: decrees with preflight, the decree cap and zero-time passes`.

---

### Task 9: Inquiry pause and resume (§10.9)

**Files:**
- Create: `tests/test_inquiry.py`
- Modify: `chronicler/tick.py`, `chronicler/step.py`, `chronicler/decree.py`, `chronicler/config.py` (the `App` hook lives in `tick.py`)

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `App.boundary_check: Callable[[CallRecord], list[dict]] | None = None`. Plan 4 sets it to the Chronicler model's boundary comparison; each returned dict is `{"question", "boundary"}`. Here it defaults to `None`.
  - `run_agents` returns as soon as a domain call (not a follow-up or revision) yields triggers: its report `inquiries` plus `app.boundary_check(rec)` when set, each with `agent=role`, `late=False`. It sets `ts.next_role` to the role after the raising one (`None` when it was the last). After the audit, verdict `inquiries` give late triggers: `agent = role_of_event(event)`, `event`, `boundary`, `question = f"Late boundary trip by {event} on {boundary}."`, `late=True`.
  - `run_tick(app, cal, period, mandatory=(), step=None) -> PassRecord | Paused` and the continuation `continue_tick(app, cal, ts, step) -> PassRecord | Paused`, where `@dataclass Paused: info: dict`.
  - Handling triggers (one function, `_maybe_pause(app, cal, ts, ctx, step, triggers) -> Paused | None`): when `step.inquiries >= limits.inquiries_per_step`, each trigger is noted as `deferred inquiry from <agent>: <question>` and the tick goes on. Otherwise `step.inquiries += 1`, `id = f"I-{state.take('inquiry')}"`, the first trigger is asked and the rest are deferred. Then:
    - `state.paused` = `{"inquiry": {"id", "question", "boundary", "agent", "event"}, "deferred": [...], "late": bool, "raise_base": <CallRecord.base of the raising agent's last tick call>, "tick": ts.to_dict(), "step": {"prompts", "end", "inquiries"}, "lead_up": [summaries of ts.events]}`.
    - Write the partial record with `paused=True`, save the state, `commit_main(f"[<world>] <pass_id> <date> | paused for {id}")`, tag and push the current prompt. `_run_ticks` now returns `(records, failure, paused)` and stops at a `Paused`; `run_step` / `run_intervention` / `answer_inquiry` then return `StepResult(..., paused=state.paused)`.
    - `raise_base` is the `base` of the raising agent's last summary in `ts.done`. For a late trip, `ts.done`, `ts.events` and `ts.ran` are later cut to the roles before the raising one.
    - `end_tick` writes the record with `resume=True` when `ticks/<tick>.md` already exists.
  - In `decree.py`: `@dataclass Answer: kind: str` (`define`, `veto`, `delegate`), `text: str = ""`; `parse_answer(text: str) -> Answer | None`: the first word, case-insensitive, is `define` (with non-empty rest), `veto` or `delegate` (alone); anything else gives `None`.
  - In `step.py`: `answer_inquiry(app, answer: Answer, *, confirm: Callable[[Verdict], bool]) -> StepResult | Refused`. Inside the lock:
    1. Guard. `state.paused` must be set, else `StepError("no step is paused")`. `prompt = next_prompt()`. Rebuild `ts = TickState.from_dict(paused["tick"])` and `step = StepState(prompts + [prompt], end, inquiries)`. The raising role is `paused["inquiry"]["agent"]`; `about` = the `about` of the boundary line in `canon/general.md` with that id, else `[]`.
    2. `delegate`: `run_agent_call(ctx, role, brief, [], [], mode="delegate", file_report=False)` with `revision=[f"Propose a definition for this question, within the rules: {question} (boundary {boundary}). Return it as one shared_proposals entry with target canon. Write no files."]`. A report without exactly one canon proposal, or a failed call, gives `Refused("delegate failed", <reason>)`. Its text becomes the answer of a `define`.
    3. `define`: `preflight(ctx, text=..., kind="answer", about=about, ...)`; `declined` → `Refused("declined", notes)`; `needs_confirmation` without `confirm` → `Refused("not confirmed", notes)`. `item = mandatory_item(id, "answer", text, about, boundary=boundary, replaces=[canon conflicts] + [boundary])`.
    4. `veto`: `item = mandatory_item(id, "veto", f"What {question!r} asked about does not happen; the boundary stays open.", about, boundary=boundary)`.
    5. Clear `state.paused`, save, commit `... | answer {id}`. `ts.mandatory.append(item)`.
    6. Not late: `define` → one `run_agent_call(ctx, role, brief, own, foreign, mode="revision")` with `mandatory=ts.mandatory` and `revision=[f"Apply the answer {id} to the question you raised."]`, through `call_with_retry`; `veto` → no call. Then `continue_tick` from `ts.next_role`.
    7. Late: keep the current counters, `repo.restore_tree(paused["raise_base"], world_rel, f"[<world>] {ts.pass_id} <date> | reset tick to before {DISPLAY[role]}")`, then reload the state, set each counter to the larger of the two values and `paused = None`, save and commit. Cut `ts.events`, `ts.ran` and `ts.done` to the roles before `role` (Continuity summaries go too), set `ts.next_role = role` and `continue_tick` (the raising agent re-runs its tick call with the item among its mandatory items).
    8. The finished tick's record is written with `resume=True`. Then `_run_ticks` from the tick's end to `step.end`, with the same failure rules as Task 7 (the base of the resumed tick is the head after step 5; a failure with no finished tick resets to the pause tag and raises `StepError`, so the step stays paused). Tag and push `prompt`.
  - `run_step` and `run_intervention` already refuse while paused; `answer_inquiry` refuses when not paused.

- [ ] **Step 1: Write the failing tests** (`raise_once(role)` scripts `role` to report one inquiry `{"question": "Who rules the highlands?", "boundary": "b-1"}` on its first tick call and to be quiet after)

```python
def test_inquiry_pauses_step(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    r = run_step(app, Span(years=10))
    assert r.paused["inquiry"]["id"] == "I-1" and r.paused["inquiry"]["agent"] == "economy"
    assert "culture" not in [role_of(c) for c in app.client.calls]
    assert app.repo.live_prompts()[-1] == r.prompt and read_recent(app.main_world, 2, 1)[0]["paused"] is True
    with pytest.raises(StepError):
        run_step(app, Span(years=1))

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

def test_declined_answer_stays_paused(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    run_step(app, Span(years=10))
    live = app.repo.live_prompts()
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": continuity_with(
        preflight={"status": "declined", "conflicts": ["magic"]})}))
    assert isinstance(answer_inquiry(app, Answer("define", "Dragons."), confirm=lambda v: True), Refused)
    assert load_state(app.main_world).paused is not None and app.repo.live_prompts() == live

def test_inquiry_cap_defers(app):
    app.cfg = replace(app.cfg, limits=replace(app.cfg.limits, inquiries_per_step=0))
    app.client = FakeClient(scripted_agent({**quiet_all(), "economy": raise_once("economy")}))
    r = run_step(app, Span(years=10))
    assert r.paused is None and any(n.startswith("deferred inquiry from economy") for n in r.ticks[0].notes)

def test_late_trip_resets_to_raising_agent(app):
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": late_once("evt-T1-pop-1", "b-1"),
                                            "population": quiet_with(events=[POP_EVENT])}))
    r = run_step(app, Span(years=10))
    assert r.paused["late"] is True and r.paused["inquiry"]["agent"] == "population"
    answer_inquiry(app, Answer("define", "The clans rule."), confirm=lambda v: True)
    assert any("reset tick to before Population" in s for s in app.repo._m("log", "--format=%s").splitlines())
    pops = [brief_of(c) for c in app.client.calls if is_first_turn(c) and role_of(c) == "population"]
    assert len(pops) == 2 and pops[1]["mandatory"][-1]["id"] == "I-1" and "revision" not in pops[1]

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
    assert parse_answer("define") is None and parse_answer("veto now") is None and parse_answer("hello") is None
```

`raise_once(role, delegate_text=None)` (on a delegate call it returns one canon proposal with `delegate_text`), `late_once(event, boundary)` (a Continuity script that reports one late inquiry in its first audit and behaves like `continuity_with()` for preflights and later audits) and `POP_EVENT` (an event `evt-T1-pop-1` dated `105-01-01`) live in `tests/test_inquiry.py`.

- [ ] **Step 2: Run** `python -m pytest tests/test_inquiry.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the triggers, `_maybe_pause`, `continue_tick`, `Answer`, `parse_answer` and `answer_inquiry`.
- [ ] **Step 4: Run** `python -m pytest`. Expected: the whole suite passes.
- [ ] **Step 5: Commit** `feat: inquiry pause and resume with define, veto, delegate and late trips`.

---

## Spec coverage of this plan

| Spec | Task |
|---|---|
| §10.3 step 3, follow-up round; requests raised in a follow-up are ordinary | 3, 5 |
| §8.2, §9.1 packet, mechanical findings, audit brief | 4 |
| §9.1 verdict fields; §14 verdict through a JSON schema | 2, 3 |
| §9.1 one revision per violation, 3 per tick; open violations carried; pins seen by the next audit | 6, 4 |
| §7.1 step 5 revival restored at the start of the next tick | 6 |
| §10.3 call limits: scheduled, follow-ups, audit revisions, inquiries per step, ceiling | 5, 6, 9 |
| §10.10 retry once, discard the tick, end the step early, abandon when no tick finished | 3, 7 |
| §9.2 preflight; §10.5 decree kinds, decree cap, zero-time decree | 8 |
| §8.6 `preflight` call writes nothing | 1, 3 |
| §10.9 pause, `define` / `veto` / `delegate`, resume, late trip reset, Inquiry cap | 9 |
| §10.7 rewinding an answer returns to the paused state | 9 |
| §7.7 pass records with the verdict, zero-time records `P-NNNN-<kind>.md` | 5, 6, 8 |

Decisions this plan makes where the spec is silent:
- A carried violation is an inbox item of a fourth kind, `violation`, from `continuity` (§9.1 says it is carried as an inbox item; §7.6 lists three kinds).
- A pinned canon line is marked by `(source: pin-T<tick>)`.
- Approved revivals are kept in the pass record's frontmatter until the next tick starts. In a zero-time pass they are restored at its end, because no tick follows inside the prompt.
- A zero-time brief carries `date` (today) beside `period: None`, so the agent knows which `as_of` to write (§8.1 lists `date` for Explore only).
- A late trip is reset by moving `master` forward to a commit that restores the world folder (`restore_tree`), so the pause tag that was already pushed stays an ancestor and no force-push is needed.

Left for later plans:
- Plan 4: the Chronicler model calls: boundary comparison (`App.boundary_check`), Inquiry wording, digests, open threads, texture, chronicle and narrative; intake producing `Decree` and spans; Explore (Detail reuses `run_zero_pass` with an `explore` mode and a second audit); Note; Genesis with its Continuity audit; the CLI with yes or no and the numbered decree pick.
- Plan 5: prompts revised for v9, including the verdict schema (`agent` and `from` as role keys, `preflight.status` `none` in an audit), the pin source convention and the delegate instruction.
