# Creativity Overhaul Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make custom worlds start vivid (Imagined details), make the creative agents' prompts incentivise immersion, and ship the plumbing the new prompts rely on (batch file tools, larger dossier, richer logs, traits, tone).

**Architecture:** Code first (limits, batch tools, logs, traits, tone, sheet schema), prompts after, because the prompts name the new tools and fields. Prompt tasks are writing work checked by the user by hand; code tasks are test-first. Every task edits the spec sections it touches in the same commit (CLAUDE.md rule).

**Tech Stack:** Python 3, PySide6 (offscreen UI tests), pytest, PyYAML, anthropic SDK. Run tests with `python -m pytest tests -q`.

**Spec:** `docs/superpowers/specs/2026-12-08-creativity-overhaul-design.md` (the design) and `docs/specs/chronicler-v10.md` (the product spec the design edits). Read both before starting.

## Global Constraints

- Every numeric limit lives in `chronicler/config.py` (`Limits`). No literal caps elsewhere; a prompt never states a number that `Limits` does not hold (`tests/test_prompts.py` pins this).
- Only `chronicler/gitops.py` runs git.
- Dates are `Y-MM-DD`. Paths inside a world are POSIX and relative to the world folder.
- Text files are UTF-8, use `\n`, and end with a newline.
- No new automated tests of prompt quality or LLM output. Existing tests that pin changed values are updated.
- The shared wording of the creative prompts is duplicated in each file, not injected; keep the edits consistent across files.
- No migration and no load-time tone check: nothing validates the tone of an existing `world.yaml` when a world loads, so a world with `tone: academic` keeps running and simply has no tone guideline.
- Final values: `dossier_own` 25, `dossier_candidates` 40, `dossier_reserved_oldest` 4, `canon_line_chars` 400, `log_bytes` 5000000, `summary_chars` stays 200.
- Prompt text rules that `tests/test_prompts.py` enforces: no new "above" or "below" outside `SELF_REFERENCES`; no word git, commit or skill in a role prompt; no word "explore" or "preflight" in the seven domain system prompts. Run that test after every prompt file.
- Search the code with Serena tools (CLAUDE.md), not Grep or Read. Run focused tests; the full suite takes over 15 minutes and only the user runs it.
- Commit message ends with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

Inputs and failure modes the design implies but no happy-path test would show. Each has a test in the owning task.

1. `write_files` with one bad entry among many: nothing is written, every bad entry is named (Task 2).
2. `write_files` with the same path twice, a non-string content, or more entries than the batch limit (Task 2).
3. `read_files` with a mix of readable, missing and forbidden paths: the good ones still come back, the bad ones are in `errors` and in the log, also when the call itself fails (Tasks 2 and 3).
4. A log or Debug entry written before this change (no `dossier`, `foreign`, `failed_reads` keys) still renders (Task 3).
5. A `traits` list over the cap, a trait without `because`, and an entity file with no `traits` at all (Task 4).
6. A tone with no guideline file, a blank guideline file, and `other` (Task 5).
7. A premise whose tone is `other` with an empty note, and a sheet whose tone differs from the selector (Task 5).
8. A sheet with `imagined: []` for a known world, and an `imagined` item longer than `canon_line_chars` (Task 6).

## File Structure

| File | Change |
|---|---|
| `chronicler/config.py` | new and changed `Limits` |
| `chronicler/tools.py` | `read_files`, `write_files`, `failed_reads`; new schemas; old agent `read_file`/`write_file` removed (Recall's `read_file` stays) |
| `chronicler/runner.py` | dispatch of the two new tools |
| `chronicler/logs.py` | `call_sections`, extended `log_call`, failed-read warnings |
| `chronicler/record.py` | `CallRecord.failed_reads`, `debug_entry` gains `dossier`, `foreign`, `failed_reads` |
| `chronicler/call.py` | passes failed reads into the record; `_failed_entry` keys |
| `chronicler/ui/debug_view.py` | shows what `call_sections` returns |
| `chronicler/entity.py` | `traits` field and validation |
| `chronicler/narrate.py` | `traits` in the chronicle payload; tone guideline in the call |
| `chronicler/prompts.py`, `chronicler/chron.py` | `tone_guideline`, `ask(..., guideline=)` |
| `chronicler/world.py` | `TONES` (`realistic`), `imagined` in `SHEET_SCHEMA`, `check_sheet` |
| `chronicler/genesis.py` | `Premise.tone`, `Premise.tone_note`, tone in payloads |
| `chronicler/ui/genesis_view.py` | tone selector, Imagined details row |
| `prompts/Tone-<tone>.md` | four empty files: `all-round`, `epic`, `realistic`, `intrigue` |
| `prompts/*.md` | see Tasks 7 to 10 |
| `docs/specs/chronicler-v10.md` | per task, see each task |
| tests | per task |

---

### Task 1: Limits, dossier and canon line length

**Files:**
- Modify: `chronicler/config.py:14-16,25,60`
- Modify: `docs/specs/chronicler-v10.md` (§7.3 caps table and line limit; §8.1 brief table `dossier.own`; §10.4 dossier; §12 and §13 rows that name these limits; §17.1)
- Modify prompts that quote the canon line cap: `prompts/Chronicler-genesis_world-prompt.md:45`, `prompts/Chronicler-genesis_fix-prompt.md:25,36`, and the canon-line cap in `prompts/Continuity-audit-prompt.md` (near line 107; the preflight prompt has none). In `Chronicler-genesis_fix-prompt.md:25` the sentence mixes the canon-line cap with the entity `summary` cap: split it so a canon line is shortened to 400 characters and an entity `summary` to 200. Do not touch the `summary` or option caps elsewhere.
- Test: `tests/test_config.py`, `tests/test_dossier.py` (`test_order_cap_and_reserved_slots` asserts 12 slots), `tests/test_canon.py` (a hard-coded 200-character line)

**Interfaces:**
- Produces: `Limits.dossier_own == 25`, `dossier_candidates == 40`, `dossier_reserved_oldest == 4`, `canon_line_chars == 400`, `log_bytes == 5_000_000`; new `Limits.tool_batch_files: int = 40` (max paths or files per batch call); new `Limits.traits_max: int = 3`; new `Limits.imagined_items: int = 40`.

- [ ] **Step 1: Write failing tests.** In `tests/test_config.py` replace the `dossier_own == 12` assertion with the new values and assert `Limits().tool_batch_files >= Limits().dossier_own + 5`, `traits_max == 3`, `imagined_items == 40`. In `tests/test_dossier.py` add `test_dossier_fills_25_with_4_reserved_oldest`: a role with 40 owned files all matching rule 2 (`ongoing`), assert `len(dossier.own) == 25`, the first 21 have reason `ongoing` and the last 4 start with `oldest:` (the existing `many()` builder writes `ongoing: []`, so give each file an `ongoing` item; also rewrite `test_order_cap_and_reserved_slots`: its fixture has 22 files, so call `many(world, 40)`, assert `len(ids) == 25` (21 rule-ordered candidates plus 4 reserved oldest), and recompute the slices it pins (`ids[1:10]`, `own[10:]`) from the fixture's rule order).
- [ ] **Step 2: Run** `python -m pytest tests/test_config.py tests/test_dossier.py tests/test_canon.py tests/test_prompts.py -q`. Expected: FAIL on the new values.
- [ ] **Step 3: Change `Limits`** as listed above. Update the pinned tests (`test_canon.py` hard-coded line length, `test_dossier.py` slot counts) to read the values from `Limits()`. `test_prompts.py` already reads `canon_line_chars` from `Limits()`.
- [ ] **Step 4: Edit the prompts and spec sections** named under Files: canon lines are "at most 400 characters"; the §10.4 guarantee reads "every file is revisited within E/4 ticks at worst" and "The first 25 candidates are delivered as `dossier.own`; 4 of those slots are reserved for rule 7"; §8.1 says "at most 25"; the §10.4 candidate list reads "up to 40"; the §7.3 table row "Any line" says 400.
- [ ] **Step 5: Run** the focused test files this task touched (`python -m pytest <those files> -q`). Expected: PASS. The full suite takes over 15 minutes and is run by the user.
- [ ] **Step 6: Commit** `git add -A && git commit -m "feat: dossier 25, canon lines 400 characters, new limits"`.

---

### Task 2: Batch file tools

**Files:**
- Modify: `chronicler/tools.py` (`ToolBox`, `TOOL_SCHEMAS`), `chronicler/runner.py:158-174`
- Modify: `tests/fakes.py` (the two `write_file` emitters) and every other use of the old tool names, found with Serena's `fs.search_for_pattern` over `tests` (`test_call.py`, `test_call_flow.py`, `test_continuity_call.py`, `test_final_fixes.py`, `test_runner.py`, `test_tools.py`, and the `write_file` use in `test_explore.py`). `tests/test_chron.py` uses Recall's single-file `read_file`; leave it. `tests/test_prompts.py::test_domain_prompt_names_every_tool` requires the old names in every domain prompt; rewrite it to require `read_files` and `write_files`.
- Modify the ten prompts that name the tools: `Arcana`, `Conflict`, `Culture`, `Economy`, `Environment`, `Factions`, `Population` system prompts, `Domain-explore`, `Continuity-audit`, `Continuity-preflight`. `Chronicler-recall-prompt.md` stays.
- Modify spec: §7.4, §8.4 (tools table, read log, turn guard), §8.5, §8.7, §10.10 (turn guard counts one batch as one request), §12, §13.
- Test: `tests/test_tools.py`, `tests/test_runner.py`

**Interfaces:**
- Produces in `chronicler/tools.py`:
  - `@dataclass(frozen=True) class FailedRead: path: str; reason: str`
  - `ToolBox.failed_reads: list[FailedRead]`
  - `ToolBox.read_files(self, paths: list[str]) -> dict` returning `{"files": {path: text}, "errors": {path: reason}}`
  - `ToolBox.write_files(self, files: list[dict]) -> list[str]` (each dict `{"path": str, "content": str}`; returns the written paths in order)
  - `TOOL_SCHEMAS` names: `read_necessary_files`, `read_files`, `write_files`.
- Removes: `ToolBox.read_file`, `ToolBox.write_file`. `RecallTools.read_file` and `RECALL_TOOL_SCHEMAS` are unchanged.

- [ ] **Step 1: Write failing tests** in `tests/test_tools.py` (use the existing `box(world, ...)` helper):
  - `test_read_files_returns_dictionary_and_errors`: `b.read_files(["factions/karth.md", "factions/missing.md", "../../outside.txt", "state.yaml"])` returns `files` with only `factions/karth.md` and `errors` with the other three keys; `b.failed_reads` holds three `FailedRead` in order.
  - `test_read_files_logs_voluntary_reads_once`: reads `factions/velm.md` twice in two calls; `b.read_log` has one entry.
  - `test_read_files_batch_limit`: `Limits().tool_batch_files + 1` paths raises `ToolError`.
  - `test_write_files_is_all_or_nothing`: batch of one good path and `population/karth-city.md` (not owned) raises `ToolError` whose message names the bad path; `b.written == []` and the good file does not exist.
  - `test_write_files_names_every_bad_entry`: two bad entries, both named.
  - `test_write_files_rejects_duplicate_path_and_non_string_content`.
  - `test_write_files_revision_cap_counts_whole_batch`: mode `revision`, a batch of 4 distinct new files raises; a batch of 3 passes; rewriting an already written file does not count again.
  - `test_write_files_refused_in_preflight`; `test_tick_mode_batch_is_bounded_only_by_tool_batch_files` (a batch of `tool_batch_files` files passes in tick mode, one more raises).
  - `test_agent_sees_its_own_batch_writes`: write then `read_files` returns the content.
  Update `test_refusals`, `test_write_limits` and `test_schemas` to the new names; `test_schemas` asserts the names `["read_necessary_files", "read_files", "write_files"]`.
  In `tests/test_runner.py` add `test_one_batch_is_one_turn`: a scripted agent issues one `write_files` call with 25 files then the report; `session.turns == 2`.
- [ ] **Step 2: Run** `python -m pytest tests/test_tools.py tests/test_runner.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `read_files` and `write_files` in `ToolBox` reusing `_resolve`, `can_read`, `can_write`, `_capped`, `written`, `read_log`. `read_files`: per path, catch `ToolError` and `OSError`/`UnicodeDecodeError`, record a `FailedRead`, return text for the rest; more than `limits.tool_batch_files` paths raises `ToolError` for the call. `write_files`: validate everything first (type of the list and of each entry, count, duplicates, path policy, content type, preflight refusal, distinct-file cap over the batch), collect every message, raise one `ToolError` joining them with `\n`; only then write. An `OSError` while writing raises `ToolError` naming the failed file and the files already written: validation makes a batch all-or-nothing, and a disk failure in mid-write is reported, not rolled back. `tool_batch_files` is the only bound on a tick-mode batch; the distinct-file caps apply to `revision` and `explore` modes only.
- [ ] **Step 4: Wire the runner.** In `AgentSession._run_tool` replace the two old branches: `read_files` requires `args["paths"]` to be a list of strings and returns `json.dumps(result, ensure_ascii=False)`; `write_files` requires `args["files"]` to be a list of objects and returns `"written " + ", ".join(paths)`. Schemas use `strict` and `additionalProperties: False` like the existing ones; `paths` is `{"type":"array","items":{"type":"string"}}`, `files` is an array of objects with `path` and `content`.
- [ ] **Step 5: Update `tests/fakes.py`.** Both places that emit `tool("write_file", ...)` emit one `tool("write_files", {"files": [...]}, id)` block instead. Fix every other test that names the old tools (the list under Files); search the tests again with Serena for `write_file` and `read_file` until only Recall's `read_file` remains.
- [ ] **Step 6: Edit the ten prompts and the spec sections.** Replace tool names and describe the batch behavior in one sentence (`read_files` returns `files` and `errors`; `write_files` is all-or-nothing). In the domain prompts the sentence "Check that every change is written with `write_file`" becomes the `write_files` equivalent. Do not change anything else in these files in this task.
- [ ] **Step 7: Run** the focused test files this task touched (`python -m pytest <those files> -q`). Expected: PASS. The full suite takes over 15 minutes and is run by the user.
- [ ] **Step 8: Commit** `git commit -am "feat: batch tools read_files and write_files"`.

---

### Task 3: Logs and Debug view

**Files:**
- Modify: `chronicler/logs.py`, `chronicler/record.py` (`CallRecord`, `debug_entry`), `chronicler/call.py` (both `CallRecord(...)` constructions at the end of `run_agent_call` and `run_continuity_call`; `_failed_entry`), `chronicler/ui/debug_view.py`, `chronicler/config.py:60` (already 5 MB from Task 1)
- Modify spec: §17.1 (log no longer "one line per model call"), §17.6 (Debug view columns)
- Test: `tests/test_logs.py`, `tests/test_record.py`, `tests/ui/test_debug_view.py`, `tests/test_call.py`

**Interfaces:**
- Consumes: `ToolBox.failed_reads` (Task 2); the brief's `dossier` (`brief["dossier"]["own"]` is `[{"path", "reason"}]`, `brief["dossier"]["foreign"]["paths"]` is `[path]`, set by `chronicler/brief.py:27-29`).
- Produces:
  - `CallRecord.failed_reads: list[FailedRead]` (default empty)
  - `debug_entry` adds keys `dossier: list[{"path","reason"}]`, `foreign: list[str]`, `failed_reads: list[{"path","reason"}]`
  - `chronicler.logs.call_sections(entry: dict) -> dict[str, list[str]]` with keys `dossier`, `foreign`, `voluntary reads`, `failed reads`; every value is a list of display strings; an entry without the new keys yields empty lists, `voluntary reads` comes from `entry["reads"]` as `"path (class)"`.

- [ ] **Step 1: Write failing tests.**
  - `tests/test_logs.py::test_call_sections_old_entry`: an entry without `dossier`, `foreign`, `failed_reads` returns four empty or reads-only sections, no exception.
  - `test_log_call_writes_file_lists_on_indented_lines`: with `setup_logging`, `log_call` of an entry with two dossier items (`{"path": "factions/a.md", "reason": "ongoing"}`), one foreign path, one read and one failed read; the log text has `  dossier: factions/a.md (ongoing)`, `  foreign: ...`, `  voluntary reads: ...` lines after the `call agent` line, and a `WARNING` line containing `read failed` and the path and role.
  - `tests/test_record.py::test_debug_entry_carries_dossier_and_failed_reads`.
  - `tests/ui/test_debug_view.py`: `debug_rows` has columns `Dossier`, `Foreign`, `Failed reads` filled from the entry and tolerates an old entry.
  - `tests/test_call.py::test_call_entry_has_dossier_and_failed_reads`: an agent call whose script calls `read_files` with one missing path; `ctx.call_log[-1]["failed_reads"]` names it and `["dossier"]` equals the brief's own list. `test_failed_call_entry_keeps_failed_reads`: a call that reads a missing path and then fails (for example an invalid report after its correction) logs an entry whose `failed_reads` names the path.
- [ ] **Step 2: Run** `python -m pytest tests/test_logs.py tests/test_record.py tests/ui/test_debug_view.py tests/test_call.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `call_sections` in `logs.py`; `log_call` logs the existing line, then one `INFO` line per non-empty section (`"  dossier: a (reason); b (reason)"`), then one `WARNING` per failed read (`read failed role=... path=... reason=...`). `debug_entry` reads `rec.brief.get("dossier")` defensively (Continuity briefs have none) and `rec.failed_reads`. `run_*_call` pass `failed_reads=list(box.failed_reads)`. `_failed_entry` gets optional `box: ToolBox | None = None` and `brief: dict | None = None` arguments and fills `failed_reads`, `dossier` and `foreign` from them; in both `run_*_call` set `box = None` before the `try` and pass `box=box, brief=brief` in the failure handler, so a failed call still logs its failed reads. `debug_view._agent` fills the three new columns from `call_sections`, and only for `kind == "agent"` entries (a `recall` entry's `reads` are plain strings). `COLUMNS` gets `Dossier`, `Foreign`, `Failed reads` after `Read`; `_row` builds its blank cells from `len(COLUMNS)`. The `Extra reads` column is fed from `call_sections(e)["voluntary reads"]`, which keeps today's filter (reads whose path is not in `minimal`, shown as `path (class)`), so the log and the Debug view share one formatter. Update the assertions of `tests/ui/test_debug_view.py` that pin column positions and counts (`rows[0][7]`, `rows[0][10]`, `len(r) == 11`, `columnCount() == 11`) to use `COLUMNS.index(...)` and `len(COLUMNS)`.
- [ ] **Step 4: Spec edits** in §17.1 and §17.6 describing the new lines and columns, and that Debug view and log share `call_sections`.
- [ ] **Step 5: Run** the focused test files this task touched (`python -m pytest <those files> -q`). Expected: PASS. The full suite takes over 15 minutes and is run by the user.
- [ ] **Step 6: Commit** `git commit -am "feat: dossier, voluntary and failed reads in the log and Debug view"`.

---

### Task 4: Traits

**Files:**
- Modify: `chronicler/entity.py` (`_KEY_ORDER`, `Entity`, `parse_entity`, `validate_entity`), `chronicler/narrate.py` (`end_of_step`), `docs/specs/chronicler-v10.md` (§7.1 frontmatter table, §11 chronicle input if it lists the payload)
- Test: `tests/test_entity.py`, `tests/test_narrate.py`, `tests/test_lint.py`

**Interfaces:**
- Produces:
  - `Entity.traits: list` (default `[]`); each item a mapping `{"what": str, "because": str, "since": str}`; `traits` is written between `summary` and `links` by `dump_entity`.
  - `validate_entity` messages: `"{path}: traits has {n} items, over {traits_max}"`, `"{path}: trait {i} is not a mapping"`, `"{path}: trait {i} is missing '{key}'"`, `"{path}: trait {i} since {value!r} is not a Y-MM-DD date"`, and `what` over `summary_chars` characters.
  - `chronicler.narrate.chronicle_traits(world: Path, events: list[dict]) -> dict[str, list[dict]]`: for every id in the events' `affects` whose `build_index(world).active` record has `status == "active"` (the index also holds ended entities that are not yet archived), `{id: [{"what","because"}]}`; an id without an active file or without traits is omitted.
  - The chronicle payload in `end_of_step` gets a key `traits` with that dictionary.

- [ ] **Step 1: Write failing tests.** `test_entity.py`: round trip of an entity with two traits keeps them and their order; a file without `traits` parses to `[]`; four traits give the cap message; a trait without `because`, a trait with a bad `since` and a trait that is a plain string each give their message; `what` over 200 characters gives a message. `test_lint.py`: the entity rule reports a trait error through `lint_call` for a changed entity file (write it like the other `lint_call` tests in that file). `test_narrate.py::test_chronicle_payload_has_traits`: a world fixture entity with one trait, an event affecting it and an event affecting a tombstoned id; the payload the fake client received has `traits == {"<id>": [{"what": ..., "because": ...}]}` and no entry for the tombstoned id.
- [ ] **Step 2: Run** `python -m pytest tests/test_entity.py tests/test_lint.py tests/test_narrate.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the field in `entity.py` (treat it like `links`: a missing or null value becomes `[]`, a non-list raises `EntityError`), the validation, and `chronicle_traits` (load each entity with `load_entity(world / rec.path, rec.path)` from `build_index(world).active`).
- [ ] **Step 3b: Check the neighbours.** With Serena confirm that `chronicler/index.py` neither rejects nor drops a `traits` key (it needs no change if `Record` does not carry traits). An entity file without traits is written back with `traits: []` when the app rewrites it (for example when archiving); that is accepted.
- [ ] **Step 4: Spec edit** §7.1: the `traits` row (what, because, since; cap `traits_max`; a new entity gets one; a retired trait leaves a past-tense line in the body), and one sentence in the chronicle-input description.
- [ ] **Step 5: Run** the focused test files this task touched (`python -m pytest <those files> -q`). Expected: PASS. The full suite takes over 15 minutes and is run by the user.
- [ ] **Step 6: Commit** `git commit -am "feat: entity traits and traits in the chronicle input"`.

---

### Task 5: Tone: rename, guideline files, selector

**Files:**
- Modify: `chronicler/world.py:10` (`TONES`), `chronicler/prompts.py`, `chronicler/chron.py` (`ask`), `chronicler/narrate.py` (`end_of_step`), `chronicler/genesis.py` (`Premise`, `_turn`, `start`), `chronicler/ui/genesis_view.py` (premise page)
- Create: `prompts/Tone-all-round.md`, `prompts/Tone-epic.md`, `prompts/Tone-realistic.md`, `prompts/Tone-intrigue.md` (all empty, 0 bytes; the newline rule applies once they have text)
- Modify: `prompts/Chronicler-genesis_turn-prompt.md` (tone list and who picks it)
- Modify spec: §5 (tone list), §10.8 steps 1 and 3, §17.2 (selector)
- Test: `tests/test_genesis.py:283-289`, `tests/test_chron.py`, `tests/test_prompts.py`, `tests/ui/` (the Genesis view tests; find with `grep -rl GenesisView tests/ui`)

**Interfaces:**
- Produces:
  - `world.TONES == ("all-round", "epic", "realistic", "intrigue", "other")`
  - `prompts.tone_guideline(prompts_dir: Path, tone: str | None) -> str`: the text of `Tone-<tone>.md`; `""` when the tone is `other` or `None`, the file is missing, or its text is blank. `required_prompt_names()` lists the four `Tone-*.md` files, so `verify_prompts` and `test_every_required_prompt_file_exists_in_the_repository` cover them.
  - `chron.ask(..., guideline: str = "")`: when non-empty, the first user message (the text block when images are attached) is `"Tone guideline:\n\n" + guideline + "\n\n" + <existing text>`.
  - `Premise(name, description, image=None, tone: str = "all-round", tone_note: str = "")`.
  - Genesis payload for `genesis_turn` gains `"tone": premise.tone` and `"tone_note": premise.tone_note`; for `genesis_world` and `genesis_entities` the sheet already carries it.

- [ ] **Step 1: Write failing tests.**
  - `test_prompts.py`: `tone_guideline` returns the file text for `epic`, `""` for a missing file, a blank file, `other` and `None` (use `tmp_path`).
  - `test_chron.py::test_guideline_goes_into_the_first_message_not_the_system_prompt`.
  - `test_narrate.py`: with `tone: epic` in `world.yaml` and a non-blank `Tone-epic.md` in the prompts dir, the first user message of the `chronicle` call starts with `Tone guideline:`; with a blank file it does not.
  - `test_genesis.py`: update the `TONES` pin to `realistic`; `test_sheet_tone_must_equal_premise_tone` (a sheet with another tone gets the correction error `tone: must be 'epic'`); `test_other_tone_note_goes_to_world_notes` (`Premise(tone="other", tone_note="Dry and grim")` → the sheet the flow returns has `"Dry and grim"` as the last `world_notes` item); `test_tone_note_must_fit_a_note` (a note over `note_chars` or with a newline raises `ValueError` in `start`); `test_unknown_tone_is_rejected`; `test_genesis_turn_gets_the_tone_guideline` (the first message of the `genesis_turn` call starts with `Tone guideline:` when the premise tone has a non-blank file). Scripted sheets in the existing tests that carry tone `epic` under an `all-round` premise (`tests/test_genesis.py` near lines 126, 176-193 and 257-259) are changed so the sheet tone equals the premise tone: the tests that assert `epic` after a Deny start the flow with `Premise(tone="epic")` or call `deny(..., premise=...)` with it; the others script an `all-round` sheet. Deny tests: `test_deny_can_change_description_tone_and_map` (the next `genesis_turn` payload has the new description and tone, and after confirm `genesis/premise.md` and the stored sheet reflect them), `test_deny_cannot_change_the_name`, `test_deny_with_empty_changes_needs_a_changed_premise`, `test_failed_deny_keeps_the_old_premise`. View test: the changes block shows the prefilled selector, note, description and map button, and Send passes a `Premise` with the edited values.
  - Genesis view test: the premise page has a selector with the five tones in order and `all-round` selected, the note field is visible only for `other`, and `_send_premise` builds a `Premise` with the chosen tone and note.
- [ ] **Step 2: Run** `python -m pytest tests/test_prompts.py tests/test_chron.py tests/test_narrate.py tests/test_genesis.py tests/ui -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** `TONES` and the schema enum. `tone_guideline` and `ask(guideline=...)`. `end_of_step` builds its payload first, then reads `payload["context"]["world"].get("tone")` and passes `guideline=` to `chron.ask`. `GenesisFlow.start` validates `p.tone in TONES` and, for `other`, the note against `note_chars` and one line, and passes `tone` and `tone_note` on to `self._reset(Premise(...))` (which today rebuilds the premise from name, description and image only). `_turn` adds `"tone"` to the payload and passes `guideline=tone_guideline(prompts_dir, premise.tone)` to `chron.ask` for `genesis_turn`. Inside its `check`, before `check_sheet`, it requires `sheet["tone"] == premise.tone` and, when the tone is `other` and the note is non-empty, appends the note to `sheet["world_notes"]` unless an identical item is already in the list; the note counts toward `notes_max`, and an overflow becomes a correction error like any other sheet error. A new sheet after Deny gets the note the same way. Signature: `GenesisFlow.deny(self, changes: str, premise: Premise | None = None)`. When `premise` is given it must have the same name as the current premise (`ValueError` otherwise), is validated as in `start` (description not empty, image type, tone, note), and replaces `self.premise`; `changes` may be empty only when `premise` differs from the current one, and a non-empty `changes` is logged as before. The failure rollback in `_advance` already restores the premise. The view's changes block (shown by Deny) also shows the tone selector, the note field, a description editor and a Map button, prefilled from the current premise; Send is enabled when the text is non-empty or any of them differs, and the view passes a `Premise` built from them to `flow.deny`. `_fail` keeps the changes block visible whenever the text is non-empty or a field differs. `tests/ui/fake_flow.py::FakeFlow.deny` takes `(changes, premise=None)` and records `("deny", changes, premise)`; update the UI assertions on the old `("deny", changes)` tuple. `genesis_view`: a `QComboBox` (`tone_box`) and a `QLineEdit` (`tone_note_edit`) shown only for `other`.
- [ ] **Step 4: Prompt and spec edits.** `genesis_turn`: replace `academic` by `realistic` in the list and in its description ("a record kept in a sober, realistic voice"); add under "What you are given" the input `tone` and the rule that the sheet's `tone` is exactly that value and the model never infers a tone from the premise; remove the sentence that makes `all-round` "the default [that] stands when the user says nothing". Spec §5, §10.8, §17.2 get the same changes, plus: §10.8 step 4 and §17.2: the correction screen lets the user change the description, the map, the tone and its note, besides writing "Things to change" (the name stays fixed); "Things to change" may be empty when one of them changed.
- [ ] **Step 5: Run** the focused test files this task touched (`python -m pytest <those files> -q`). Expected: PASS. The full suite takes over 15 minutes and is run by the user.
- [ ] **Step 6: Commit** `git add -A && git commit -m "feat: tone selector, realistic tone and tone guideline loading"`.

---

### Task 6: Imagined details on the sheet and `source: imagined`

**Files:**
- Modify: `chronicler/world.py` (`SHEET_SCHEMA`, `check_sheet`), `chronicler/ui/genesis_view.py` (`SHEET_ROWS`, `_fill_sheet`), `chronicler/genesis.py` (nothing beyond the schema; the stored `genesis/sheet.yaml` already dumps the whole sheet)
- Modify spec: §7.3 (`source: imagined`), §9.2 (preflight), §10.8 steps 3, 8, 9, §17.2
- Test: `tests/test_genesis.py` (the `check_sheet` tests near line 286), the `tests/ui/` Genesis view tests

**Interfaces:**
- Produces: sheet key `imagined: list[str]`, required, `[]` for known worlds; `check_sheet` errors `"imagined: {n} items, cap is {imagined_items}"`, `"imagined[{i}]: {n} characters, cap is {canon_line_chars}"`, `"imagined[{i}]: must be one non-empty line"`. `validate_world_yaml` is unchanged: `imagined` is not a `world.yaml` field and `world.yaml` never contains it.

- [ ] **Step 1: Write failing tests.** `check_sheet` accepts `imagined: []`; rejects 41 items, a 401-character item and a multi-line item. `test_world_yaml_does_not_need_imagined`: `validate_world_yaml` passes for a world.yaml without it. `test_confirm_stores_imagined_in_genesis_sheet`: after a full Genesis run with a fake client and `imagined: ["The Reach has three river-kingdoms."]`, `genesis/sheet.yaml` contains it and `world.yaml` does not. View test: the sheet page has a row `Imagined details` showing the items one per line, and `(none)` when empty.
- [ ] **Step 2: Run** those tests. Expected: FAIL.
- [ ] **Step 3: Implement** schema field `imagined=_STRS`, the checks, and the view row. `_obj` makes every key required, so add `imagined: []` to every sheet fixture and scripted answer: the sheet builders in `tests/test_genesis.py` (near lines 20 and 50), `tests/ui/fake_flow.py` and the sheet fixtures in `tests/ui/test_genesis_view.py`.
- [ ] **Step 4: Spec edits.** §10.8 step 3: the sheet includes Imagined details for custom worlds only; step 8: the `world.yaml` match check excludes them; step 9: they are stored with the confirmed sheet. §7.3: canon line sources are `genesis` (the user's words and Genesis's defaults), `imagined` (confirmed Imagined details) or an event, decree or Inquiry id; an `imagined` line is weaker than a decree: a decree that contradicts only `imagined` lines passes preflight with no confirmation and Continuity replaces the line in the audit; agents never override it. §9.2: the same sentence for preflight.
- [ ] **Step 5: Run** the focused test files this task touched (`python -m pytest <those files> -q`). Expected: PASS. The full suite takes over 15 minutes and is run by the user.
- [ ] **Step 6: Commit** `git commit -am "feat: Imagined details on the world sheet"`.

---

### Task 7: Genesis prompts

Prompt-writing task. The user checks the result by hand; there are no new tests. Existing `tests/test_prompts.py` must still pass.

**Files:**
- Modify: `prompts/Chronicler-genesis_turn-prompt.md`, `prompts/Chronicler-genesis_world-prompt.md`, `prompts/Chronicler-genesis_entities-prompt.md`
- Modify: `prompts/Continuity-audit-prompt.md` (Genesis audit), `prompts/Continuity-preflight-prompt.md` (`imagined` lines)
- Modify: `prompts/Chronicler-genesis_fix-prompt.md` only where it must name the `imagined` source as valid and the 400-character cap (Task 1 changed the cap)

**Required content (all of it, in the file's own style and wording):**
- `genesis_turn`: add the sheet field `imagined` and a section "Imagined details" with the rules of design §3.2: custom worlds only (a known world gets `[]`); statements of what Genesis invents beyond the user's words (regions, peoples, features, institutions, customs), each one line, at most `canon_line_chars` characters, at most `imagined_items` items, never contradicting the user's words, never answering or hinting at a boundary. Remove for custom worlds the statements that make plainness a virtue ("a plain default beats an elaborate invention", "what the premise leaves unknown stays unknown"); keep them for known worlds. The prolog may use the imagined details. Add one example item in the JSON example, marked as format only.
- `genesis_world`: the sheet's `imagined` items become canon lines with `(source: imagined)`, placed by the existing placement test (a rule goes to a canon file, a thing that exists goes to an entity file in the next call); the user's own words and defaults keep `(source: genesis)`. Remove "Write only what you are sure of" and the plainness lines for custom worlds. For a known world: fill canon extensively with what is established at the start date, including what follows from it, to the caps (40 lines per file, 400 characters per line), nothing after the start date, half-remembered facts stay out.
- `genesis_entities`: replace "about 3 to 8 files per folder" and "a small, connected set" with "as many entities as the world needs", with the environment and factions examples from design §3.5; custom worlds may be inventive within canon including the imagined lines; known worlds follow what is established; each new entity gets one trait (`what`, `because`, `since`) per the rules of design §1.5; remove "Do not invent history, secrets or plans" for custom worlds but keep "never answer a boundary" and "no magic beyond the sheet".
- `Continuity-audit` (Genesis audit): check that no imagined line or entity answers or hints at a boundary; an `imagined` line replaced by a decree is deleted or rewritten in the same audit. `Continuity-preflight`: a decree whose only conflicts are `imagined` lines is `accepted`, not `needs_confirmation`.
- The image-only and known-world rules already in these prompts stay.

- [ ] **Step 1: Edit the five prompts** with the content above.
- [ ] **Step 2: Run** `python -m pytest tests/test_prompts.py -q`. Expected: PASS (limits quoted in prompts match `Limits`).
- [ ] **Step 3: Self-check against the list** above, item by item, reading each edited file once.
- [ ] **Step 4: Commit** `git commit -am "feat: Genesis prompts for Imagined details and richer worlds"`.

---

### Task 8: Domain agents' prompts

**Files:**
- Modify: `prompts/Arcana-system-prompt.md`, `Conflict-system-prompt.md`, `Culture-system-prompt.md`, `Economy-system-prompt.md`, `Environment-system-prompt.md`, `Factions-system-prompt.md`, `Population-system-prompt.md`, `Domain-explore-prompt.md`

Prompt-writing task, checked by the user by hand. Work in this order so the files stay consistent:

- [ ] **Step 1: Environment first.** In `Environment-system-prompt.md` write a new section `## Building the world` (placed after "Core principles") that covers, in this order and under these bold lead-ins, the thirteen rules of design §4.1: **Specific over categorical**, **Signature traits** (one by default, up to `traits_max`, a cause named in `because`, retire the least true when a fourth would come, leave a past-tense line in the body), **Lived-in texture** (custom, craft, dispute, festival or rumour; not words), **Echoes**, **Friction**, **Seeds, not plots**, **Vivid summaries**, **Calm and disaster**, **Guardrails**, **Faded entities**, **Inventing**. Also: delete "You are keeping a record, not telling a story" from the Role and reword that paragraph so the agent builds an inhabited world and reports it accurately; reword Core principle 4 and the Mistakes line "Inventing a disaster because the period was quiet" to the calm-or-disaster rule (design §4.1 item 9) while keeping "A quiet period is a correct result"; step 5 of "The order of your actions" gains the faded-entity decision; add the `traits` field to the frontmatter list and a Mistakes line for a trait whose cause ended.
- [ ] **Step 2: Copy to the other seven** with the same section title, bold lead-ins and order. Each file keeps its own sentence for the quiet-period rule (Conflict says war, Economy says crisis, and so on) and gets a domain paragraph under **Specific over categorical** and **Signature traits** written in that domain's vocabulary (design §4.3): Arcana (a rite, a source's temper), Conflict (a grievance with a history, a way a war is fought here), Culture (a taboo, a holiday, a school's quarrel), Economy (a named good, a measure, a swindle), Factions (a grievance, a succession habit), Population (a custom, a craft, a settlement's reputation), Domain-explore (the same rules for an Explore call, within its file cap).
- [ ] **Step 3: Known worlds.** In each file add one sentence under **Inventing**: in a known world the agent invents in the gaps as freely as in a custom one, so long as nothing contradicts the known facts or canon, and follows the source's own logic.
- [ ] **Step 4: Verify structure.** Run `grep -c "^## Building the world" prompts/*-system-prompt.md prompts/Domain-explore-prompt.md` (each prints 1) and `grep -L "Signature traits" prompts/*-system-prompt.md prompts/Domain-explore-prompt.md` (prints nothing). Run `python -m pytest tests/test_prompts.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -am "feat: creative domain-agent prompts"`.

---

### Task 9: The Chronicler's creative prompts

**Files:**
- Modify: `prompts/Chronicler-chronicle-prompt.md`, `prompts/Chronicler-confirm_block-prompt.md`
- Modify: `prompts/Chronicler-genesis_turn-prompt.md` (prolog paragraph only)
- Modify spec: §11 (chronicle), §10.8 step 3 (prolog follows the tone guideline)

Prompt-writing task, checked by the user by hand.

**Required content:**
- `chronicle`: add `traits` to "What you are given" (the traits of entities in `affects`; a claim built on one cites the entity id in `facts_used`) and say that a `Tone guideline` may open the input and binds the voice. Add a `**Coloring.**` paragraph under Facts: light, sound, weather in season, gesture and the mood of a crowd need no source if they assert no name, number, cause or motive and nothing a later step could contradict; coloring is never evidence. Replace the "Spine / Margins" limit on concreteness with "render concretely every event that deserves it, as many as the step needs; summarise margins and long spans". Quiet steps: say what stayed the same, and use `texture_pool` and traits there. Keep the rules against invented facts, hindsight without `caused_by`, settled boundaries, machinery in prose and `facts_used`.
- `confirm_block`: the two `versions` differ in the kind of reconciliation (explain how both are true, narrow the scope, shift in time, replace the old fact) and carry the world's flavor; replace "keep the invention as small as possible" with a rule that a version may add a name or detail that makes it vivid, since the user chooses among options; the brief stays neutral and at most `brief_sentences` sentences; `withdraw` still states no new fact.
- `genesis_turn` prolog paragraph: the prolog follows the tone guideline when the input has one and may use the permitted coloring.

- [ ] **Step 1: Edit the three prompts** with the content above.
- [ ] **Step 2: Run** `python -m pytest tests/test_prompts.py -q`. Expected: PASS.
- [ ] **Step 3: Check the list item by item** reading each file once.
- [ ] **Step 4: Commit** `git commit -am "feat: creative chronicle and confirmation prompts"`.

---

### Task 10: Consistency sweep

**Files:** whole repository

- [ ] **Step 1: Search for leftovers.** `grep -rn "academic" chronicler prompts docs/specs tests` (none), `grep -rn "read_file\|write_file" chronicler prompts docs/specs tests` (only Recall's `read_file` remains), `grep -rn "up to 12\|at most 12\|E/2" docs/specs` (none about the dossier), `grep -rn "3 to 8" prompts` (none).
- [ ] **Step 2: Fix every hit** in the same style as the task that owns it.
- [ ] **Step 3: Run the focused files of Tasks 1 to 9 together** (`python -m pytest tests/test_config.py tests/test_dossier.py tests/test_canon.py tests/test_prompts.py tests/test_tools.py tests/test_runner.py tests/test_logs.py tests/test_record.py tests/test_call.py tests/test_entity.py tests/test_lint.py tests/test_narrate.py tests/test_chron.py tests/test_genesis.py tests/ui -q`). Expected: PASS. Ask the user to run the full suite; it takes over 15 minutes.
- [ ] **Step 4: Hand over for the manual check.** The user generates a world from one premise and reads the sheet, the files and a few ticks. Tone guideline wording is a following task (a short brainstorm of what each tone sounds like), after which the four empty `Tone-*.md` files get their text.
- [ ] **Step 5: Commit** `git commit -am "chore: consistency sweep after the creativity overhaul"` (only if Step 2 changed something).
