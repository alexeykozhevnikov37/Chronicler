# Canon, Observations, Reports and Explore Implementation Plan (Plan 9)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Keep each kind of fact where it can be kept true: canon holds only what stays true, a per-domain observations file holds the figures and is rewritten every tick, agents report in free text instead of events, and domain agents answer Explore questions.

**Architecture:** Three stages, each leaving the test suite green. Stage 1 (Tasks 1–6) changes what a world holds: canon in six files, observations files, Genesis in nine calls. Stage 2 (Tasks 7–12) replaces events with reports: new fields and report files are added first, every reader is moved to them, then events are removed. Stage 3 (Tasks 13–15) rebuilds Explore on domain agents and removes Recall. Where a new Chronicler call kind needs a prompt file, the prompt task comes before the code task, because `tests/test_prompts.py` requires a written prompt for every kind.

**Tech Stack:** Python 3, pytest, PyYAML, jsonschema, anthropic SDK 2.17 (streamed requests), PySide6 (untouched apart from one branch of the Debug view).

**Spec:** `docs/superpowers/specs/2026-12-10-canon-observations-reports-explore-design.md` (the design) and `docs/specs/chronicler-v10.md` (the product spec the design edits). Read both before starting. Section numbers written "design §N" mean the design; "§N" means the product spec.

## Global Constraints

- Code does what code can; a model is called only for judgment.
- Every numeric limit lives in `chronicler/config.py` (`Limits`). No literal caps elsewhere. A prompt never states a number that `Limits` does not hold.
- Only `chronicler/gitops.py` runs git. Dates are `Y-MM-DD`. Paths inside a world are POSIX and relative to the world folder. Text files are UTF-8, use `\n` and end with a newline.
- A change of behaviour edits the spec section it touches in the same commit. Each task lists its sections.
- Navigate the code with Serena tools, not Grep or Read (CLAUDE.md). Markdown (spec, prompts, plans) is read with Read.
- Run only the focused tests each task names. The full suite takes over 15 minutes; the user runs it at the end of each stage (after Tasks 6, 12 and 16).
- No new UI tests and no tests of prompt quality. Existing tests that pin changed values are updated.
- No migration: worlds made before a stage are generated again.
- Prompt rules that `tests/test_prompts.py` enforces: every prompt stands alone and never names another prompt file or call kind; no "above"/"below" outside `SELF_REFERENCES`; no word git, commit or skill in a role prompt; no word "explore" or "preflight" in the seven domain system prompts; every `Chronicler-*-prompt.md` belongs to a kind in `CHRONICLER_KINDS`, starts with `# Chronicler` and is longer than 2000 characters. Run that test file after every prompt edit.
- The real prompts and the code disagree between Task 7 and Task 12, and between Task 14 and Task 15. Do not run the app against the API inside those ranges.
- Final values: `canon_line_chars` 700, `observations_max` 40, `observation_chars` 200, `explore_observation_rows` 1, `report_words` 1000, `headline_chars` 120, `genesis_entities` 40, `genesis_max_tokens` 32000, `cut_off_retries` 2.
- End every commit message with the Co-Authored-By line your session's instructions give.

## Review Focus

Failure modes the design implies and a happy-path test would miss. Each has a test in the task named.

1. An agent does not rewrite its observations file in a tick: the lint reports it and the agent gets its one revision (Task 3).
2. An answer is cut off at the token limit again and again: the call fails after `cut_off_retries` re-asks, not after 50 (Task 1).
3. A report lists an entity id that does not exist, or runs past 1000 words: one correction, then the call fails (Task 7).
4. An Explore that changes no file leaves no commit, tag, prompt number or pass record; an Explore during a paused step cannot write and leaves the pause intact (Task 15).
5. A second call corrects an earlier statement: the correction is in the report file, and the end-of-tick and chronicle inputs carry it (Tasks 7 and 8).
6. A world without magic: Genesis makes no Arcana call and writes no Arcana observations file; ticks run without that file (Tasks 3 and 6).
7. Genesis writes a `known_by` or `about` id that has no entity file: it goes to the one correction (Task 6).
8. An Explore pass writes no report file, so the next tick's agents read the reports of the last tick that moved time (Tasks 7 and 15).
9. A late boundary trip is named by agent, not by event: the tick is reset to before that agent and its report file goes back with it (Task 9).
10. The follow-up choice names a request that was not offered: it is sent back once. It chooses for more agents than the cap: the first `followups_per_tick` agents in pipeline order are called and the other requests wait (Task 10).

## File Structure

| File | Change |
|---|---|
| `chronicler/config.py` | new and changed `Limits`; `upstream_events` removed (Task 12) |
| `chronicler/runner.py` | streamed requests, `max_tokens` per session, cut-off cap, `list_files` dispatch, Recall tools removed |
| `chronicler/chron.py` | `ask(..., max_tokens=, role=)`; `tools=` removed (Task 15) |
| `chronicler/roles.py` | `CANON_FILE`, `CANON_STEMS`; `role_of_event` and `CODE` removed |
| `chronicler/policy.py` | canon in six files; `observations/`, `reports/`, `chronicle/` classes; read rules by call mode |
| `chronicler/observations.py` | **new**: parse, render, validate, count changed lines |
| `chronicler/reports.py` | **new**: the report file of each agent |
| `chronicler/tools.py` | `minimal_set(shared=)`, `shared_files`, `list_files`, `tool_schemas`, read-only box; `RecallTools` removed |
| `chronicler/lint.py` | observations rule, world layout, `unresolved_ids` |
| `chronicler/packet.py` | reports instead of events; observations never make a domain "changed" |
| `chronicler/report.py` | `headline`, `report`, `entities`; later `events`, `urgent`, `source` removed |
| `chronicler/call.py` | commit subject from the headline; writes report files; `zero_time`, `read_only` |
| `chronicler/dossier.py` | rules fed by report entity lists; `explore_dossier`; upstream selection removed |
| `chronicler/brief.py` | `role`; `upstream_events` removed; `as_of` in foreign summaries; `answers` |
| `chronicler/tick.py`, `step.py`, `blocks.py`, `verdict.py` | no events; late trips by agent; second calls by choice; Explore pass |
| `chronicler/inbox.py` | `urgent` removed; `raised_in` |
| `chronicler/narrate.py`, `state.py` | reports as input; texture as text lines; `choose_followups`; traits removed |
| `chronicler/genesis.py`, `prompts.py` | nine Genesis calls; new kinds |
| `chronicler/explore.py` | route without Recall; agents answer; `explore_answer` |
| `chronicler/ui/debug_view.py` | the `recall` row removed |
| `prompts/` | see Tasks 2, 4, 5, 10, 12 and 14 |
| `tests/test_observations.py`, `tests/test_reports.py` | **new** |

---

## Stage 1: what a world holds

### Task 1: Limits, streamed requests, cut-off cap

**Files:**
- Modify: `chronicler/config.py` (`Limits`), `chronicler/runner.py` (`_Session`, `ChronSession`), `chronicler/chron.py` (`ask`)
- Modify: `tests/fakes.py` (`FakeClient`), `tests/test_runner.py`, `tests/test_chron.py`, `tests/test_config.py`; `tests/test_canon.py` and `tests/test_genesis.py` where a 400-character line is hard-coded
- Modify prompts that quote the canon line cap of 400: `Continuity-audit-prompt.md`, `Chronicler-genesis_world-prompt.md` (two places), `Chronicler-genesis_fix-prompt.md` (two places), `Chronicler-genesis_turn-prompt.md` (the cap of an Imagined detail)
- Modify spec: §7.3 caps table, §8.4 (cut-off answers), §13 (canon line; Imagined details), §14 (requests are streamed)

**Interfaces:**
- Produces: `Limits.canon_line_chars == 700`; new `observations_max: int = 40`, `observation_chars: int = 200`, `explore_observation_rows: int = 1`, `report_words: int = 1000`, `headline_chars: int = 120`, `genesis_entities: int = 40`, `genesis_max_tokens: int = 32000`, `cut_off_retries: int = 2`.
- Produces: `_Session(..., max_tokens: int | None = None)` with `self.max_tokens = max_tokens or limits.max_tokens`; `ChronSession(..., max_tokens: int | None = None)`; `chron.ask(..., max_tokens: int | None = None)`.
- Produces: `CallFailed("cut_off", detail)`.
- Produces in `tests/fakes.py`: `FakeClient.messages.stream(**kwargs)`, a context manager whose value has `get_final_message()`; it records and answers exactly as `create` did. `FakeClient.messages.create` is removed, so code that still calls it fails.

- [ ] **Step 1: Write failing tests.**
  - `tests/test_config.py::test_plan_9_limits`: asserts every value listed under Global Constraints.
  - `tests/test_runner.py::test_requests_are_streamed`: one `AgentSession` call with a `FakeClient`; it completes (the fake has no `create`).
  - `tests/test_runner.py::test_cut_off_answer_fails_after_the_cap`: the responder always returns `response(text("{"), stop="max_tokens")`; `session.start(...)` raises `CallFailed` with `reason == "cut_off"`, and `len(client.calls) == Limits().cut_off_retries + 1`.
  - `tests/test_runner.py::test_cut_off_tool_call_counts_toward_the_cap`: the same with a cut-off `write_files` tool call.
  - `tests/test_chron.py::test_ask_passes_max_tokens`: `chron.ask(..., max_tokens=32000)` sends `max_tokens == 32000`; without it, `Limits().max_tokens`.
- [ ] **Step 2: Run** `python -m pytest tests/test_config.py tests/test_runner.py tests/test_chron.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** `_request` builds the same keyword arguments and runs `with self.client.messages.stream(**kwargs) as stream: return stream.get_final_message()`, with `max_tokens=self.max_tokens`. The session counts the responses whose `stop_reason` is `max_tokens`, over its whole life (across `reply` calls, not per `_loop` run); when the count passes `limits.cut_off_retries` it raises `CallFailed("cut_off", ...)` instead of asking again.
- [ ] **Step 4: Edit the prompts and the spec.** Canon lines and Imagined details are "at most 700 characters". §14 says requests are streamed because the SDK refuses a long request that is not. §8.4 says a cut-off answer is asked again at most 2 times.
- [ ] **Step 5: Run** the three test files plus `tests/test_canon.py tests/test_prompts.py -q`. Expected: PASS.
- [ ] **Step 6: Commit** `feat: streamed requests, cut-off cap, limits of plan 9`.

---

### Task 2: Canon in six files

**Files:**
- Modify: `chronicler/roles.py`, `chronicler/policy.py` (`_canon`, `can_read`, `can_write`), `chronicler/tools.py` (`minimal_set`), `chronicler/genesis.py` (`CANON_FILES`), `chronicler/brief.py` (`build_brief`), `chronicler/tick.py` (`_brief_and_dossier`)
- Modify: `tests/fakes.py` (`role_of`), `tests/test_policy.py`, `tests/test_tools.py`, `tests/test_brief.py`, `tests/test_genesis.py` (`CANON_NAMES`)
- Modify prompts: `Population-system-prompt.md`, `Conflict-system-prompt.md`, `Continuity-audit-prompt.md`, `Continuity-preflight-prompt.md` (its list of canon files), `Domain-explore-prompt.md`, `Chronicler-genesis_world-prompt.md`
- Modify spec: §3.2, §6, §7.3, §8.1, §8.4, §12

**Interfaces:**
- Produces: `roles.CANON_STEMS = ("general", "environment", "arcana", "economy", "culture", "factions")`; `roles.CANON_FILE: dict[str, str | None]` mapping each role to the stem of its canon file (`population` and `conflict` map to `None`, `continuity` to `"general"`).
- Produces: `build_brief(*, role: str, ...)`; the brief's first key is `"role"`.
- Produces in `tests/fakes.py`: `role_of(kwargs)` returns `brief_of(kwargs)["role"]` for the shared explore prompt.

- [ ] **Step 1: Write failing tests.**
  - `tests/test_policy.py::test_population_and_conflict_have_no_canon_file`: `classify(r, "canon/population.md") is None` and the same for `canon/conflicts.md`, for every role; `can_write("continuity", "canon/population.md")` is `False`; `can_write("continuity", "canon/economy.md")` is `True`.
  - `tests/test_tools.py::test_minimal_set_without_own_canon`: `minimal_set("population", [], [])` holds `canon/general.md` and no other `canon/` path; `minimal_set("continuity", [], [], ["population", "economy"])` holds `canon/economy.md` and not `canon/population.md`.
  - `tests/test_brief.py::test_brief_names_the_role`: `build_brief(role="economy", ...)["role"] == "economy"`.
- [ ] **Step 2: Run** `python -m pytest tests/test_policy.py tests/test_tools.py tests/test_brief.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** `_canon` returns a stem only when it is in `CANON_STEMS`. `minimal_set` adds a role's canon file only when `CANON_FILE[role]` is set. `genesis.CANON_FILES` becomes `CANON_STEMS`.
- [ ] **Step 4: Edit the prompts.**
  - Population and Conflict: every mention of their canon file goes; they read `canon/general.md` only.
  - Continuity audit: it writes the six files. A pin, a decree about one domain, an Inquiry answer or an accepted proposal for Population or Conflict goes to `canon/general.md`. Add the test for a line (design §1): it states how the world works, or a fact no event is expected to change; counts, shares, rates, rankings and who holds something now are not canon; a fixed measure is allowed; a timed decree and a pin are the exceptions. A proposal that fails the test is rejected with the reason that it belongs in the agent's observations. In the Genesis audit a line that fails the test is a violation.
  - Domain explore: "your own canon file, if your domain has one", and "`role` in your brief names your domain" in place of deriving it from `dossier.own`.
  - Genesis world files (replaced in Task 6): six canon files, 15 files in all.
- [ ] **Step 5: Edit the spec** sections under Files: the layout, the canon files, the test for a line, where Population's and Conflict's lines go, the minimal set, the access table, `role` in the brief.
- [ ] **Step 6: Run** the three test files plus `tests/test_genesis.py tests/test_prompts.py tests/test_explore.py -q`. Expected: PASS.
- [ ] **Step 7: Commit** `feat: canon in six files, the test for a canon line`.

---

### Task 3: Observations files

**Files:**
- Create: `chronicler/observations.py`, `tests/test_observations.py`
- Modify: `chronicler/policy.py`, `chronicler/tools.py` (`minimal_set`, new `shared_files`), `chronicler/call.py` (`run_agent_call`), `chronicler/lint.py`, `chronicler/packet.py` (`changed_domains`, `mechanical_findings`)
- Modify: `tests/fakes.py` (`quiet_with`, new `observations_entry`), `tests/test_policy.py`, `tests/test_tools.py`, `tests/test_lint.py` (its `run` helper), `tests/test_packet.py`, and every test with a hand-written script for a tick call: `tests/test_call.py` (about eight scripts) and any other that Serena's `fs.search_for_pattern` finds for `run_agent_call(` or a tick-mode script that does not go through `quiet_with`
- Modify spec: §6, new §7.10 "Observations", §8.4, §8.6, §9.1, §12, §13

**Interfaces:**
- Produces in `chronicler/observations.py`:
  - `path_of(role: str) -> str`, giving `observations/<FOLDER[role]>.md`
  - `@dataclass class Observations: date: str | None; lines: list[str]; errors: list[str]`
  - `parse_observations(text: str) -> Observations`
  - `render_observations(date: str, lines: list[str]) -> str`
  - `validate_observations(o: Observations, limits: Limits) -> list[str]`
  - `changed_rows(before: Observations, after: Observations) -> int`
- Produces: `policy.classify` returns `"observations"` for `observations/<stem>.md` when the stem is a domain folder name.
- Produces: `tools.shared_files(world: Path) -> list[str]`, the observations files that exist, in pipeline order; `minimal_set(role, dossier_own, dossier_foreign, changed_domains=(), shared=())`, which puts `shared` after the technology files for a domain role and ignores it for Continuity.
- Produces: lint rule name `"observations"`.
- Produces in `tests/fakes.py`: `observations_entry(role: str, end: str, lines: list[str] = ()) -> dict`, the `{"path", "content"}` entry of a role's observations file for a `write_files` batch.

- [ ] **Step 1: Write failing tests** in `tests/test_observations.py`.
  - `test_round_trip`: `parse_observations(render_observations("431-06-30", ["A.", "B."]))` gives that date, those lines and no errors; the rendered text starts with `The following observations are true on 431-06-30.\n\n- A.\n`.
  - `test_bad_header_and_bad_line`: a first line that is not the header sentence, a header with `431-6-30`, and a body line without `- ` each give one error.
  - `test_caps`: 41 lines, and one line of 201 characters, each give an error from `validate_observations`; 40 lines of 200 characters give none.
  - `test_changed_rows`: one line added is 1; one reworded is 1; two reworded is 2; one removed is 1; the same lines in another order is 0.
- [ ] **Step 2: Write failing tests elsewhere.**
  - `tests/test_policy.py::test_observations_access`: `can_read("economy", "observations/population.md")`; `can_write("economy", "observations/economy.md")`; not `can_write("economy", "observations/population.md")`; Continuity can neither read nor write any of them; `classify("economy", "observations/notes.md") is None`.
  - `tests/test_tools.py::test_shared_files_and_minimal_set`: with `observations/economy.md` and `observations/population.md` on disk, `shared_files(world)` returns them in pipeline order, and `minimal_set("factions", [], [], shared=...)` holds both.
  - `tests/test_lint.py::test_tick_call_must_rewrite_its_observations`: a tick call by `economy` with no `observations/economy.md` gives an error of rule `observations`; a file whose header is not the period end gives one; the right file gives none. *(Review Focus 1)*
  - `tests/test_lint.py::test_explore_changes_one_observation_line`: in explore mode two changed lines give an error; a changed header gives an error; one changed line gives none.
  - `tests/test_lint.py::test_world_lint_checks_observations`: `lint_world` reports a header date that differs from the date of `state.yaml`, and accepts a world with no observations files. *(Review Focus 6)*
  - `tests/test_packet.py::test_observations_do_not_make_a_domain_changed`: a call that merged only `observations/economy.md` is not in `changed_domains`.
- [ ] **Step 3: Run** `python -m pytest tests/test_observations.py tests/test_policy.py tests/test_tools.py tests/test_lint.py tests/test_packet.py -q`. Expected: FAIL.
- [ ] **Step 4: Implement `observations.py`.** The header is the exact sentence `The following observations are true on <date>.` with a parseable date. A line is the text after `- `. `changed_rows` compares the two line lists as multisets and returns the larger of "lines only in before" and "lines only in after", so a reworded line counts once.
- [ ] **Step 5: Implement the access and the starting files.** A domain role reads every observations file and writes only its own; Continuity is refused both, before the general "Continuity may read" branch. `run_agent_call` passes `shared=shared_files(agent_w)` to `minimal_set`.
- [ ] **Step 6: Implement the lint.** `_kind_of` returns `"observations"` for the role's own observations file, so `_build` accepts the path instead of reporting a `path` error; the file counts as a changed file for `_rule_mode_limit`, like any other. `_rule_observations`: a changed observations file is parsed and validated. In a tick call of a domain role the role's own file must exist with the period's last day in its header. In an explore call the header must be unchanged and `changed_rows` at most `limits.explore_observation_rows`. `_world_kind` accepts the folder; `lint_world` validates each file and compares its header with the state date. `changed_domains` counts a role only when it merged a path outside `observations/`; `mechanical_findings` scans entity files only.
- [ ] **Step 7: Update the test helpers.** Add `observations_entry` to `tests/fakes.py`. In `quiet_with`, a call whose brief has `mode == "tick"` and no `revision` also writes `observations_entry(brief["role"], end)`; an agent with no dossier files still writes it. Add the entry to the write batch of every hand-written tick-call script (see Files). In `tests/test_lint.py` the `run` helper writes the calling role's observations file, with the period end, into the tree it lints, unless a test asks it not to; the existing tests then keep their meaning.
- [ ] **Step 8: Edit the spec.** New §7.10 from design §2 (format, content, writing, lint, reading, standing, who does not read it). §8.4: the files are in every domain agent's minimal set; the policy rows. §8.6: an explore call changes one line. §9.1: not in the packet, not audited. §12 and §13 rows.
- [ ] **Step 9: Run** the files of Step 3 plus `tests/test_tick.py tests/test_call.py tests/test_followup.py tests/test_audit.py tests/test_inquiry.py tests/test_step.py -q`. Expected: PASS.
- [ ] **Step 10: Commit** `feat: observations files, their access and lint`.

---

### Task 4: Prompts for observations and for entity files without figures

**Files:**
- Modify: the seven `<Role>-system-prompt.md`, `Continuity-audit-prompt.md`, `Domain-explore-prompt.md`
- Modify: `tests/test_prompts.py`
- Modify spec: §3.2 (Population is the only source of headcounts, through its observations), §7.1 (`summary`, no current figures), §8.5, §9.1 (a current figure in an entity file is a violation)

**Interfaces:**
- Consumes: the file format and limits of Task 3.

- [ ] **Step 1: Write failing tests** in `tests/test_prompts.py`.
  - `test_domain_prompt_states_the_observations_rules(role)`: the text holds `observations/<FOLDER[role]>.md`, the sentence `The following observations are true on`, and `f"{Limits().observations_max} lines"`.
  - In `test_domain_prompt_caps_match_limits` add the pattern `(\d+) lines` with `observations_max`.
- [ ] **Step 2: Run** `python -m pytest tests/test_prompts.py -q`. Expected: FAIL.
- [ ] **Step 3: Edit each domain system prompt.** Each gets, in its own domain's terms:
  - Under "What you own": `observations/<file>.md`. Under what it reads on every call: every observations file, with the note that the header date tells this tick's files from last tick's.
  - A section "Observations": the header sentence with the last day of the period; at most 40 lines of at most 200 characters, one sentence each; one line may give one measure for several entities; what belongs (figures, rates, trends, shares, rankings of the domain) and what does not (a condition with a start and an end of one entity stays in `ongoing`; a description stays in the entity file); rewrite the whole file on every call; work out every number again for the whole span and do not carry it over; remove a line that is no longer true or no longer worth a line; change a trend when conditions call for it; an observation never establishes that something exists, has ended or has changed hands.
  - In "File keeping": an entity file holds no current figure (headcount, price, output, army size, share, rate) in `summary`, `traits` or the body; scale is given in words; a dated statement about the past may carry a figure. Remove every instruction that puts a figure in a `summary` or a body (Population's headcount in the summary; Economy's "give a price relative to its normal level").
  - Figures of another domain are copied from its observations file, not from a summary.
  - A step in "The order of your actions" to rewrite the observations file, and matching lines under "Mistakes to avoid": copying last tick's number forward, leaving a stale line, writing a current figure into an entity file.
- [ ] **Step 4: Edit `Continuity-audit-prompt.md`.** It does not read or judge observations files. A current figure in a changed entity file is a violation; the fix removes it from the file.
- [ ] **Step 5: Edit `Domain-explore-prompt.md`.** The agent reads the observations files; added detail holds no current figure.
- [ ] **Step 6: Edit the spec** sections under Files.
- [ ] **Step 7: Run** `python -m pytest tests/test_prompts.py -q`. Expected: PASS.
- [ ] **Step 8: Commit** `feat: prompts for observations and entity files without figures`.

---

### Task 5: Genesis prompts

**Files:**
- Create: `prompts/Chronicler-genesis-world-prompt.md`, `Chronicler-genesis-environment-prompt.md`, `-arcana-`, `-population-`, `-economy-`, `-culture-`, `-factions-`, `-conflict-`, `Chronicler-genesis-general-canon-prompt.md`
- Modify: `chronicler/prompts.py` (`CHRONICLER_KINDS`, new `genesis_kind`), `tests/fakes.py` (`_KIND` accepts hyphens; `chron_defaults`), `tests/test_prompts.py`
- The four old Genesis prompts and kinds stay until Task 6.

**Interfaces:**
- Produces: kinds `"genesis-world"`, `"genesis-environment"`, `"genesis-arcana"`, `"genesis-population"`, `"genesis-economy"`, `"genesis-culture"`, `"genesis-factions"`, `"genesis-conflict"`, `"genesis-general-canon"`; `prompts.genesis_kind(role: str) -> str` returning `f"genesis-{role}"`.
- Consumes (the input each prompt describes, built by Task 6):
  - world call: `premise` (`name`, `description`), `qa`, `changes`, `sheet`.
  - domain and general canon calls: the same four, plus `files` (a list of `{path, content}`: `world.yaml`, every technology file, and every canon and observations file written so far) and `entities` (one row per entity written so far: `id`, `name`, `type`, `folder`, `region`, `summary`).
  - every answer: `{"files": [{"path", "content"}]}`.

- [ ] **Step 1: Write failing tests** in `tests/test_prompts.py`.
  - `test_genesis_domain_prompts_state_the_caps(role)`: each domain Genesis prompt holds `f"at most {Limits().genesis_entities} entity files"` and names `observations/<FOLDER[role]>.md`; the Population and Conflict prompts do not hold `canon/`+their folder name; the other five name their canon file.
  - `test_general_canon_prompt_states_the_caps`: it holds the world-line, boundary and line-length caps from `Limits`.
- [ ] **Step 2: Run** `python -m pytest tests/test_prompts.py -q`. Expected: FAIL (also on the missing files).
- [ ] **Step 3: Register the kinds** in `CHRONICLER_KINDS`, next to the old Genesis kinds. Add `tests/test_config.py::test_a_genesis_kind_can_have_its_own_model`: a configuration file with `chronicler_genesis-world = "some-model"` under `[models]` loads, and that model is used for the kind (a hyphen is allowed in a bare TOML key).
- [ ] **Step 4: Write `Chronicler-genesis-world-prompt.md`.** Start from `Chronicler-genesis_world-prompt.md` and remove canon: it writes exactly `world.yaml`, `state.yaml` and the seven technology files. Keep the rules on copying the sheet, YAML quoting, dates, technology placement and "where each fact comes from". Add: a `known_by` id names an entity that a later call will write in the folder that owns it.
- [ ] **Step 5: Write the seven domain prompts.** Each is complete on its own; nothing is shared by reference. Each holds:
  - What it is given (the Interfaces list) and that the earlier files are settled.
  - What it writes: its canon file (not Population, not Conflict), `observations/<file>.md` dated the start date, and at most 40 entity files in its own folder.
  - The folder rule of `Chronicler-genesis_entities-prompt.md` ("first yes decides"), so it knows which things are not its own.
  - Which entities: those that matter most to this domain at the scale of the world, not those the prolog happens to name; every technology `known_by` id that belongs to its folder; every id in the `about` of its own canon lines.
  - The entity file format and rules of the old entities prompt, with these changes: no current figures (scale in words); a link's `to` is an entity an earlier call wrote or this answer writes.
  - Canon format, id prefix and the test for a line (Task 2); the Imagined details that belong to this domain are carried out here, as canon lines tagged `(source: imagined)` or as entities.
  - The observations rules (Task 4); for a known world the statistics of the start date go here.
  - Leave open what the premise leaves open; the boundaries are written last.
  - A paragraph on what carries weight in this domain, and its own "Mistakes to avoid".

  | Domain | Entities first | Canon | Observations |
  |---|---|---|---|
  | environment | continents, seas, great rivers, ranges, climate zones, forests, deserts | much: geography and physical rules | temperatures, sea level, forest cover, stocks of deposits |
  | arcana | sources, magical places, artifacts, creatures, phenomena | much: how magic works | strength and spread of magic, numbers of practitioners |
  | population | peoples, and the settlements that matter at world scale | no file | world headcount, headcounts of its entities, growth, ages, urban share, migration |
  | economy | staple goods, great routes, markets, industries, currencies, trade bodies | little: currencies in use, standing trade rules | prices, output, trade volumes, wealth rankings |
  | culture | faiths, languages, traditions, schools, arts | some: doctrines, taboos, feasts | shares of believers, spread of languages, literacy |
  | factions | states, rulers, dynasties, courts, alliances, parties | some: constitutions, succession rules, standing treaties | army sizes, treasuries, standing with the people, shares of territory |
  | conflict | wars, sieges, feuds, rebellions, open tensions | no file | strengths, losses, front lines, how long each has run |

- [ ] **Step 6: Write `Chronicler-genesis-general-canon-prompt.md`.** It writes only `canon/general.md` with its three parts. World lines: only what the domain canon files do not cover, chosen by the placement test, each passing the test for a line. Boundaries: what is still undefined after every domain was written, each with `TRIPWIRE:`; never one that a file already answers. Decrees: empty. The Imagined details that state rules for several domains, or for Population or Conflict, become lines here. `about` names only entities in `entities`.
- [ ] **Step 7: Update `SELF_REFERENCES`** for any "above"/"below" the new files use, and `chron_defaults` in `tests/fakes.py` with an answer `{"files": []}` for each new kind.
- [ ] **Step 8: Run** `python -m pytest tests/test_prompts.py tests/test_chron.py -q`. Expected: PASS.
- [ ] **Step 9: Commit** `feat: Genesis prompts, one per domain`.

---

### Task 6: Genesis in nine calls

**Files:**
- Modify: `chronicler/genesis.py` (`GenesisFlow._build`, checks, `_fix`), `chronicler/lint.py` (new `unresolved_ids`), `chronicler/chron.py` (`ask(..., role=)`), `chronicler/prompts.py`
- Rename with `git mv`: `Chronicler-genesis_turn-prompt.md` to `Chronicler-genesis-turn-prompt.md`, `Chronicler-genesis_fix-prompt.md` to `Chronicler-genesis-fix-prompt.md`. Delete: `Chronicler-genesis_world-prompt.md`, `Chronicler-genesis_entities-prompt.md`
- Modify: `tests/test_genesis.py`, `tests/fakes.py` (`chron_defaults`), `tests/test_prompts.py` (`SELF_REFERENCES` keys), `tests/test_chron.py`, `tests/test_session.py` where they name the old kinds
- Modify `Chronicler-genesis-fix-prompt.md`: the files it may be given now include observations files; a figure moved out of canon goes there
- Modify `Continuity-audit-prompt.md` (the Genesis audit part): the general canon was written last; Continuity may itself move a canon line that sits in the wrong canon file; a current figure in a starting entity file and a canon line that fails the test for a line are violations
- Modify spec: §10.8 steps 5, 6 and 8, §12 (last line), §13, §15, §17.2 step 6

**Interfaces:**
- Consumes: the kinds and inputs of Task 5; `observations.parse_observations`, `validate_observations`, `path_of`.
- Produces: `CHRONICLER_KINDS` holds `"genesis-turn"`, `"genesis-fix"` and the nine kinds of Task 5; the four underscore kinds are gone.
- Produces: `lint.unresolved_ids(world: Path) -> list[LintError]`: one error of rule `"ids"` for every technology `known_by` id and every canon `about` id that has no entity file, with `path` set to the technology or canon file.
- Produces: `chron.ask(..., role: str | None = None)`: with a role, the progress event is `{"kind": "agent", "role": role, "mode": "genesis"}`, so the waiting text of that domain is shown.
- Produces: `genesis.WORLD_PATHS` holds `world.yaml`, `state.yaml` and the seven technology files.

- [ ] **Step 1: Write failing tests** in `tests/test_genesis.py` (rewrite `full_script`, `WORLD_FILES` and `ENTITY_FILES` for the new kinds: one script key per kind, each returning only that call's files).
  - `test_confirm_makes_the_calls_in_order`: the Chronicler kinds after the sheet are `genesis-world`, the seven domain kinds in pipeline order, `genesis-general-canon`.
  - `test_no_magic_skips_the_arcana_call`: with `magic: "none"` no `genesis-arcana` call is made, `canon/arcana.md` exists and is empty, and `observations/arcana.md` does not exist. *(Review Focus 6)*
  - `test_domain_call_gets_earlier_files_and_entity_rows`: the input of `genesis-economy` has `files` with `canon/environment.md` and `observations/population.md`, no path of an entity file, and `entities` rows with exactly the keys `id`, `name`, `type`, `folder`, `region`, `summary`.
  - `test_domain_call_is_held_to_its_paths`: an answer with a file of another folder, with a canon file from the Population call, without the observations file, with an observations header that is not the start date, or with 41 entity files is sent back once with the error.
  - `test_link_must_point_to_a_known_entity`: a link to an id that no earlier call and this answer wrote is sent back.
  - `test_general_canon_call_writes_only_general`.
  - `test_unresolved_ids_go_to_the_fix`: a `known_by` id with no file reaches `genesis-fix` as an error naming the technology file. *(Review Focus 7)*
  - `test_failed_genesis_call_is_run_once_more`: the first `genesis-culture` answer is a refusal; Genesis completes; a second refusal raises `GenesisFailed` and the folders are gone.
  - `test_genesis_calls_use_the_genesis_token_limit`: the world, domain, general canon and fix calls send `max_tokens == Limits().genesis_max_tokens`; the turn call sends `Limits().max_tokens`.
- [ ] **Step 2: Run** `python -m pytest tests/test_genesis.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement the calls.** `_build` asks the world call, then for each role of `DOMAIN_ROLES` (Arcana skipped when the sheet's `magic` is `none`, in which case the app writes an empty `canon/arcana.md`) the domain call, then the general canon call. Every call goes through one helper that passes `max_tokens=limits.genesis_max_tokens`, runs the call once more after a `CallFailed` (`limits.call_retries`), and writes the files. Domain calls pass `role=`.
- [ ] **Step 4: Implement the checks.** Allowed paths per call: the world call, exactly `WORLD_PATHS`; a domain call, `canon/<CANON_FILE[role]>.md` when the role has one (required), `observations/<FOLDER[role]>.md` (required) and entity files of its own folder, at most `limits.genesis_entities`; the general canon call, exactly `canon/general.md`. `_check_file` validates an observations file and requires the start date in its header. A link's `to` must be an id on disk or in the answer.
- [ ] **Step 5: Implement the ids check and the fix.** `_lint_and_fix` adds `unresolved_ids(world)` to the lint errors. `_fix` also allows, and sends, the observations file of the domain that owns each named canon or entity file.
- [ ] **Step 6: Remove the old kinds and files;** rename the turn and fix prompts and update every use of the old kind names (find them with Serena's `fs.search_for_pattern` over `chronicler` and `tests`).
- [ ] **Step 7: Edit the spec.** §10.8: step 5 is the world call; step 6 lists the domain calls and the general canon call, what each is given and writes; step 8 adds the ids check. §15: the Genesis row. §13: 40 entities per domain. §17.2: the waiting text follows the domain being written.
- [ ] **Step 8: Run** `python -m pytest tests/test_genesis.py tests/test_prompts.py tests/test_chron.py tests/test_session.py tests/test_lint.py -q`. Expected: PASS.
- [ ] **Step 9: Commit** `feat: Genesis in nine calls`.

**End of stage 1.** Ask the user to run the full suite and to generate a test world.

---

## Stage 2: reports instead of events

### Task 7: Report fields and report files

**Files:**
- Create: `chronicler/reports.py`, `tests/test_reports.py`
- Modify: `chronicler/report.py`, `chronicler/call.py` (`CallContext`, `commit_subject`, `run_agent_call`), `chronicler/tick.py` (`make_ctx`), `chronicler/policy.py`, `chronicler/tools.py` (`shared_files`), `chronicler/lint.py` (`_world_kind`)
- Modify: `tests/fakes.py` (`report_text`), `tests/test_report.py`, `tests/test_call.py`, `tests/test_policy.py`, `tests/test_tools.py`
- Modify the JSON example of the seven domain prompts and of `Domain-explore-prompt.md`: add `"headline"`, `"report"`, `"entities"` (the full rewrite is Task 12)
- Modify spec: §6, new §7.11 "Reports", §8.3, §8.4, §10.1 (commit subject), §12

**Interfaces:**
- Produces in `chronicler/report.py`: `REPORT_SCHEMA` and `Report` gain `headline: str`, `report: str`, `entities: list[str]` (`events` stays until Task 12); `validate_report(data, *, role, pass_id, mode, period, cal, ran_before, pending_ids, limits: Limits, known_ids: set[str] | None = None)`.
- Produces in `chronicler/reports.py`:
  - `report_path(role: str) -> str`, giving `reports/<role>.md`
  - `@dataclass class ReportFile: role: str; tick: int; period: dict | None; headline: str; entities: list[str]; text: str; corrections: list[str]`
  - `write_report(world: Path, role: str, tick: int, period: dict | None, report: Report) -> None`
  - `append_correction(world: Path, role: str, tick: int, period: dict | None, report: Report) -> None` (writes a new file when the role has none for this tick)
  - `load_report(world: Path, role: str) -> ReportFile | None`
  - `latest_reports(world: Path) -> list[ReportFile]`, every file that exists, in pipeline order
  - `reports_of_tick(world: Path, tick: int) -> list[ReportFile]`, those whose `tick` matches
- Produces: `CallContext.zero_time: bool = False`, set by `make_ctx` from `ts.zero_time`; `commit_subject(world, pass_id, end, role, headline: str)`.
- Produces: `policy.classify` returns `"reports"` for `reports/<role>.md`; `shared_files` also returns the report files that exist, after the observations files.

- [ ] **Step 1: Write failing tests** in `tests/test_reports.py`.
  - `test_write_and_load`: after `write_report`, `load_report` returns the tick, period, headline, entities and text; `latest_reports` returns the files in pipeline order; `load_report` of a role with no file is `None`.
  - `test_correction_is_appended`: `append_correction` keeps the first text, adds the correction to `corrections`, and adds its entities to `entities` without repeats. *(Review Focus 5)*
  - `test_reports_of_tick_skips_older_files`.
- [ ] **Step 2: Write failing tests elsewhere.**
  - `tests/test_report.py`: a `report` of 1001 words, a `headline` of 121 characters or with a line break, an empty `report`, an empty `headline` in tick mode, an `entities` id not in `known_ids`, and an id listed twice each give an error; an id of a file written in the call passes. *(Review Focus 3)*
  - `tests/test_call.py::test_tick_call_writes_its_report_file`: after a tick call of `economy`, `reports/economy.md` holds the headline, and the commit subject ends with the headline.
  - `tests/test_call.py::test_commit_subject_without_a_headline`: `commit_subject("w", "T1", "100-02-01", "economy", "")` ends with `Economy: quiet period.` (only a call that is not a tick call may have an empty headline).
  - `tests/test_call.py::test_second_call_appends_a_correction`: a `revision` call of the same role in the same tick adds a correction.
  - `tests/test_call.py::test_zero_time_call_writes_no_report_file`: with `ctx.zero_time` nothing under `reports/` changes. *(Review Focus 8)*
  - `tests/test_call.py::test_later_agent_starts_with_earlier_reports`: the minimal set of the second agent holds `reports/<first>.md`.
  - `tests/test_policy.py::test_reports_access`: a domain role reads `reports/economy.md`; no role writes it; Continuity does not read it.
- [ ] **Step 3: Run** `python -m pytest tests/test_reports.py tests/test_report.py tests/test_call.py tests/test_policy.py tests/test_tools.py -q`. Expected: FAIL.
- [ ] **Step 4: Implement.** A report file is YAML frontmatter (`role`, `tick`, `period`, `headline`, `entities`) and the text; each correction follows under a `## Correction` heading. `run_agent_call` computes `known_ids` inside its `check` as the active ids, the tombstone ids and the stems of the entity files written so far in the call. After the merge, when `ctx.zero_time` is false, it calls `write_report` for a `tick` call and `append_correction` for any other mode, in the main folder; the file is committed by the next `commit_main`. `report` must not be empty in any mode; `headline` must not be empty in a tick call. In `policy.can_read` the refusal of `reports/` for Continuity comes before the general "Continuity may read" branch, as for observations.
- [ ] **Step 5: Update `tests/fakes.py::report_text`** with defaults `headline="Quiet."`, `report="Nothing of note."`, `entities=[]`.
- [ ] **Step 6: Edit the prompt examples and the spec.** New §7.11 from design §4 ("Report files" and "Who sees which report"). §8.3: the three fields. §8.4: report files are in every domain agent's minimal set; no agent writes them.
- [ ] **Step 7: Run** the files of Step 3 plus `tests/test_prompts.py tests/test_tick.py tests/test_lint.py -q`. Expected: PASS.
- [ ] **Step 8: Commit** `feat: free-text reports kept as files`.

---

### Task 8: The end of the tick and the narrative read reports

**Files:**
- Modify: `chronicler/narrate.py` (`_TICK_SCHEMA`, `end_of_tick`, `end_of_step`; `chronicle_traits` removed), `chronicler/state.py` (`use_texture`)
- Modify: `tests/test_narrate.py`, `tests/test_state.py`, `tests/fakes.py` (`chron_defaults` stays valid)
- Modify spec: §7.5 (`texture_pool`), §7.8, §11

**Interfaces:**
- Consumes: `reports.reports_of_tick`.
- Produces: the `end_of_tick` input has `reports` (one item per report of this tick: `role`, `headline`, `report`, `corrections`) in place of `events`. Its answer's `texture` is a list of text lines; `used_texture` is a list of pool ids.
- Produces: a texture pool item is `{"id": "tx-T<tick>-<n>", "text": str, "added_tick": int}`; `State.use_texture(ids: list[str])` removes by `id`.
- Produces: the `chronicle` input has `reports` in place of `events` and no `traits`. `facts_used` resolves against active ids, tombstone ids and canon ids only.

- [ ] **Step 1: Write failing tests** in `tests/test_narrate.py`.
  - `test_end_of_tick_gets_the_reports_with_corrections`: after a tick with one second call, the input's `reports` item of that role has the correction. *(Review Focus 5)*
  - `test_texture_lines_get_ids`: an answer with two texture lines adds `tx-T1-1` and `tx-T1-2` with their text and `added_tick`.
  - `test_texture_checks`: an empty line, a line over `summary_chars`, a repeated line, more lines than `texture_pool`, and a `used_texture` id not in the pool are each sent back.
  - `test_chronicle_input_has_reports_and_no_traits`.
  - `test_facts_used_resolves_entities_and_canon_only`: an entity id and a canon id pass; any other id is sent back.
  - Delete the two tests of `chronicle_traits`.
- [ ] **Step 2: Run** `python -m pytest tests/test_narrate.py tests/test_state.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** as the Interfaces say. Both calls read the reports from the files of the tick.
- [ ] **Step 4: Edit the spec.** §7.5: the pool holds lines copied from reports. §11: the spine and margins come from the reports; hindsight is allowed only along a cause a report states; the app adds no traits.
- [ ] **Step 5: Run** `python -m pytest tests/test_narrate.py tests/test_state.py tests/test_step.py -q`. Expected: PASS.
- [ ] **Step 6: Commit** `feat: end of tick and chronicle read reports`.

---

### Task 9: The tick, the dossier and the audit without events

**Files:**
- Modify: `chronicler/dossier.py`, `chronicler/brief.py`, `chronicler/tick.py`, `chronicler/step.py`, `chronicler/blocks.py` (`inquiry_block`), `chronicler/packet.py`, `chronicler/verdict.py`, `chronicler/call.py` (`run_continuity_call`), `chronicler/roles.py`
- Modify: `tests/test_dossier.py`, `tests/test_brief.py`, `tests/test_tick.py`, `tests/test_step.py`, `tests/test_inquiry.py`, `tests/test_audit.py`, `tests/test_packet.py`, `tests/test_verdict.py`, `tests/test_blocks.py`, `tests/test_inbox.py`, `tests/test_continuity_call.py`, `tests/fakes.py`
- Modify the JSON example of `Continuity-audit-prompt.md`: `inquiries` items are `{"agent", "boundary"}`
- Modify spec: §8.1, §9.1 (packet, verdict fields), §10.3, §10.4, §10.9

**Interfaces:**
- Consumes: `reports.latest_reports`, `reports.reports_of_tick`.
- Produces: `build_dossier(role, index, cal, today, limits, *, seeds, regions, recently_changed, listed: list[str], last_reads)`; `listed` takes the place of `upstream`. `select_upstream_events` and `UPSTREAM_IMPORTANCE_MIN` are removed.
- Produces: the brief has no `upstream_events`; each row of `dossier.foreign.summaries` has `as_of`.
- Produces: `TickState` and `StepState` have no `events`. A trigger is `{"question", "boundary", "agent", "late"}`. `state.paused["inquiry"]` is `{"id", "question", "boundary", "agent"}`; `state.paused["lead_up"]` is a list of `"<Display name>: <headline>"` for this tick's reports; `state.paused["step"]` has no `events`.
- Produces: a verdict's `inquiries` items are `{"agent": <domain role>, "boundary": str}`; `validate_verdict(data, *, mode, roles_in_pass, mandatory_ids, index, boundary_ids=frozenset())`. `roles.role_of_event` is removed.
- Produces: a call in the packet has `headline` and `report` in place of `events`.

- [ ] **Step 1: Write failing tests.**
  - `tests/test_dossier.py::test_listed_entities_enter_the_dossier`: an own entity in `listed` is chosen with the reason `listed in a report`; an own entity in a region of `regions` is chosen as before. Rewrite `test_foreign` to feed `listed`. Delete `test_upstream_selection`.
  - `tests/test_brief.py`: no `upstream_events` key; a foreign summary row has `as_of`.
  - `tests/test_tick.py::test_later_agent_dossier_follows_earlier_reports`: Environment's report lists a Population entity outside Population's other rules; Population's `dossier.own` holds it.
  - `tests/test_tick.py::test_own_last_report_feeds_the_next_dossier`: an entity listed in an agent's report of tick 1 is in its dossier in tick 2.
  - `tests/test_inquiry.py`: the pause holds `lead_up` built from headlines and no `event`; `test_late_trip_resets_to_the_named_agent`: a verdict with `inquiries: [{"agent": "economy", "boundary": "b-1"}]` pauses, and after the answer the tick runs again from Economy and `reports/economy.md` is the re-run's. *(Review Focus 9)*
  - `tests/test_verdict.py`: an `inquiries` agent that did not run, and a boundary that is not open, are errors.
  - `tests/test_packet.py`: a call carries `headline` and `report`.
  - Delete the tests of `role_of_event` in `tests/test_inbox.py`.
- [ ] **Step 2: Run** the test files under Files with `python -m pytest <files> -q`. Expected: FAIL.
- [ ] **Step 3: Implement the dossier inputs** in `_brief_and_dossier`: `listed` is every entity id of `latest_reports(world)`; `regions` are the regions of the ids listed by `reports_of_tick(world, ts.tick)`. Foreign summaries and paths use `listed` where they used the upstream ids. A zero-time pass carries the number of the tick that has not run yet, so it has no reports of its own tick and `regions` is empty there; that is intended.
- [ ] **Step 4: Remove events from the tick.** `_finish_call`, `TickState`, `StepState`, `cut_before`, `continue_tick`, `_maybe_pause`, `apply_verdict` and `run_audit` as the Interfaces say. Until Task 10 `run_followups` ranks every urgent request the same.
- [ ] **Step 5: Edit the spec.** §8.1: no `upstream_events`. §10.4: rules 4 and 6 as in design §6. §9.1: the packet and the verdict's `inquiries`. §10.9: the pause and the late trip.
- [ ] **Step 6: Run** the files of Step 2 plus `tests/test_followup.py tests/test_narrate.py tests/test_explore.py tests/test_prompts.py -q`. Expected: PASS.
- [ ] **Step 7: Commit** `feat: tick, dossier and audit without events`.

---

### Task 10: Second calls chosen by the Chronicler

**Files:**
- Create: `prompts/Chronicler-followups-prompt.md`
- Modify: `chronicler/prompts.py` (`CHRONICLER_KINDS`), `chronicler/narrate.py` (new `choose_followups`, `wire`), `chronicler/tick.py` (`App`, `run_followups`), `chronicler/inbox.py`, `chronicler/report.py` (`inbox_out`), `chronicler/call.py` (`run_agent_call`), `chronicler/brief.py`, `chronicler/packet.py`
- Modify: `tests/test_followup.py`, `tests/test_inbox.py`, `tests/test_report.py`, `tests/test_brief.py`, `tests/test_packet.py`, `tests/test_call.py`, `tests/test_continuity_call.py`, `tests/fakes.py` (`report_text`, `chron_defaults`)
- Modify the JSON example of the seven domain prompts: `inbox_out` items lose `urgent` and `source`
- Modify spec: §7.6, §8.3, §10.3 (step 3 and the limits table), §15

**Interfaces:**
- Produces: kind `"followups"`. Its input: `context`, `period`, `requests` (each `id`, `from`, `to`, `about`, `when`, `text`), `headlines` (each `role`, `headline`), `limit`. Its answer: `{"apply_now": [request ids], "reason": str}`.
- Produces: `narrate.choose_followups(app, ts, ctx, items: list[InboxItem]) -> list[str]`; `App.followups: Callable | None = None`, set by `narrate.wire`.
- Produces: `InboxItem` has no `urgent`; `Inbox.add(tick, from_, to, kind, about, when, source, text)`; `Inbox.raised_in(tick: int, ran: list[str]) -> list[InboxItem]` (pending `effect` items created in that tick whose target already ran); `urgent_for_followup` is removed. An `inbox_out` item of a report is `{to, kind, about, when, text}`. `run_agent_call` has no `ordinary` parameter.

- [ ] **Step 1: Write failing tests** in `tests/test_followup.py`.
  - `test_chosen_request_is_applied_in_the_same_tick`: Conflict writes a request to Population, the choice returns its id, Population gets one `revision` call whose brief lists the request, and the request is answered.
  - `test_request_not_chosen_waits`: the choice returns `[]`; no second call; the request is pending and is in Population's brief in the next tick.
  - `test_no_request_no_choice_call`: a tick with no request makes no `followups` call.
  - `test_one_call_per_agent_and_the_cap`: requests to four agents are all chosen; `followups_per_tick` agents get one call each, in pipeline order, and an agent with two chosen requests gets both in one call. *(Review Focus 10)*
  - `test_choice_must_come_from_the_offered_requests`: an id that was not offered, and an id listed twice, are sent back once. *(Review Focus 10)*
  - `test_requests_of_a_second_call_wait`.
  - `test_without_the_hook_nothing_is_called`: `app.followups is None` gives no second call.
- [ ] **Step 2: Run** `python -m pytest tests/test_followup.py tests/test_inbox.py tests/test_report.py -q`. Expected: FAIL.
- [ ] **Step 3: Write `Chronicler-followups-prompt.md`.** The Chronicler model is called after the seven agents, when later agents wrote requests to earlier ones. It chooses which must be applied before the tick ends: those without which the earlier agent's files would be wrong about what exists or who is in charge. Amounts and slow effects wait for the next tick, where the earlier agent applies them with their dates. It is told that the app calls at most `limit` agents and that requests beyond that wait, so it chooses the most pressing; it never invents an id, and returns an empty list when nothing needs it.
- [ ] **Step 4: Implement.** `run_followups` takes `ctx.inbox.raised_in(ts.tick, ctx.ran)`; with none, or with no hook, it returns. It groups the chosen items by target, walks `ts.roles` in order, stops at `limits.followups_per_tick` agents or at the call ceiling, and gives each agent one `revision` call whose `revision` lines name each request.
- [ ] **Step 5: Remove `urgent` and the report's `source`** from the inbox, the brief, the packet, the report schema and its validation; fix every caller of `Inbox.add` (find them with Serena).
- [ ] **Step 6: Edit the prompt examples and the spec.** §7.6: no `urgent`; which requests are applied in the same tick. §10.3 step 3 from design §5. §15: the new call.
- [ ] **Step 7: Run** the files of Step 2 plus `tests/test_tick.py tests/test_call.py tests/test_brief.py tests/test_packet.py tests/test_audit.py tests/test_inquiry.py tests/test_prompts.py tests/test_chron.py -q`. Expected: PASS.
- [ ] **Step 8: Commit** `feat: the Chronicler chooses which requests are applied in the same tick`.

---

### Task 11: The `list_files` tool

**Files:**
- Modify: `chronicler/tools.py` (`ToolBox.list_files`, `tool_schemas`), `chronicler/runner.py` (`AgentSession`)
- Modify: `tests/test_tools.py`, `tests/test_runner.py`
- Modify spec: §8.4

**Interfaces:**
- Produces: `ToolBox.list_files(self, folder: str) -> str`: one line per active entity file of a domain folder, `<path> | <name> | <type>`, sorted by path, read from the agent folder so a file written in this call is listed; `(no files)` for an empty folder; `ToolError` for any other folder.
- Produces: `tools.tool_schemas(role: str) -> list[dict]`: the three tools for Continuity, the three plus `list_files` for a domain role. `AgentSession._tool_schemas` returns `tool_schemas(self.box.role)`.

- [ ] **Step 1: Write failing tests** in `tests/test_tools.py`.
  - `test_list_files_lists_active_entity_files`: `list_files("factions")` holds `factions/karth.md | Karth | state`; a file under `_archive/factions/` is not listed; a file written through `write_files` in the same box is.
  - `test_list_files_refuses_other_folders`: `canon`, `_archive/factions`, `ticks` and `../x` raise `ToolError`.
  - `test_tool_schemas_by_role`: Continuity gets no `list_files`; `economy` does.
  - `tests/test_runner.py::test_list_files_is_dispatched_and_not_logged`: a scripted call uses the tool; `box.read_log` stays empty.
- [ ] **Step 2: Run** `python -m pytest tests/test_tools.py tests/test_runner.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** with the entity frontmatter of each file; a file that cannot be parsed is listed by its path alone.
- [ ] **Step 4: Edit §8.4:** the fourth tool, what it returns, and that a listing is not a read.
- [ ] **Step 5: Run** the two test files. Expected: PASS.
- [ ] **Step 6: Commit** `feat: list_files tool for domain agents`.

---

### Task 12: Events removed; prompts for reports

**Files:**
- Modify: `chronicler/report.py` (remove `events`), `chronicler/roles.py` (remove `CODE`), `chronicler/config.py` (remove `upstream_events`), `tests/fakes.py`, `tests/test_report.py`, `tests/test_config.py`, `tests/test_prompts.py`, and any test still passing `events=`
- Modify prompts: the seven domain system prompts, `Domain-explore-prompt.md` (example only), `Continuity-audit-prompt.md`, `Chronicler-end_of_tick-prompt.md`, `Chronicler-chronicle-prompt.md`, `Chronicler-inquiry_block-prompt.md`
- Modify spec: §2 (principle 8), §4 (terms), §7.1 (`## Recent`), §7.3 (line source), §7.7, §8.3, §8.5, §8.7, §10.1, §11, §13, §15

**Interfaces:**
- Produces: the final report: `headline`, `report`, `entities`, `inbox_done`, `inbox_out`, `schedule`, `shared_proposals`, `inquiries`, `log`.

- [ ] **Step 1: Write failing tests** in `tests/test_prompts.py`.
  - Replace `test_domain_report_example_uses_the_role_code` with `test_domain_report_example_is_a_free_text_report(role)`: the example has a non-empty `headline` and `report`, a list `entities`, and no `events` key.
  - `test_domain_prompt_caps_match_limits`: every `(\d+) words` is `body_words` or `report_words`; every `(\d+) characters` is `summary_chars`, `observation_chars` or `headline_chars`; the report cap is stated.
  - `test_domain_prompt_names_every_tool`: `list_files` joins the tools that must be named in the tools paragraph.
  - `test_continuity_prompt_covers_genesis_audit`: the pinned sentence becomes `Reports, a period, mandatory items and requests do not exist yet`.
  - `test_no_prompt_speaks_of_events_as_a_field`: no prompt holds `` `events` ``, `upstream_events`, `caused_by` or `importance`.
- [ ] **Step 2: Run** `python -m pytest tests/test_prompts.py tests/test_report.py tests/test_config.py -q`. Expected: FAIL.
- [ ] **Step 3: Remove `events`** from the schema, the dataclass and the validation; remove `CODE` and `Limits.upstream_events`; fix the tests that still pass `events=`. The helpers `_STR`, `_STRS`, `_arr`, `_obj` and `_path` of `report.py` stay: `genesis.py`, `world.py` and `verdict.py` import them.
- [ ] **Step 4: Rewrite the report parts of each domain system prompt.**
  - Role: the agent starts with the latest report of every agent, its own last one included; reports of agents that ran before it are of this tick, the others of the last tick; each states its period.
  - The tools paragraph names `list_files`: it lists the entity files of a domain folder, to find a file outside the dossier and to check that a thing does not exist before creating it.
  - The principle on fixed inputs: mandatory items and the reports of earlier agents of this tick are fixed.
  - "The report" in place of the notes on event summaries: `headline` is one line of at most 120 characters; `report` is free text of at most 1000 words on what happened in the domain in the period, the most consequential first, with dates, naming what other domains must react to; it gives the figures that moved; where a trait shaped what happened it says so; its length follows the amount of change, and a quiet day is a sentence or two; `entities` lists the id of every entity the report is about.
  - A second call (`revision` is filled): the report is a short correction that says what changed and which earlier statement it replaces.
  - `## Recent` lines end with the date of the change.
  - "The order of your actions", "Report format" (example and field notes) and "Mistakes to avoid" follow the above. An Inquiry leaves the matter out of the files and the report.
- [ ] **Step 5: Edit `Continuity-audit-prompt.md`.** The packet gives each call's headline and report. A claim in a report that the files or canon contradict, with no file at fault, goes to `notes`. A boundary crossed in the files is listed under `inquiries` with the agent and the boundary. The source of a canon line is `genesis`, `imagined`, a decree id, an Inquiry id or the name of the call.
- [ ] **Step 6: Edit the three Chronicler prompts.** End of tick: the input is `reports` with their corrections, and a correction wins; `texture` is short lines copied closely from the reports, each a small self-contained moment; `used_texture` lists pool ids. Chronicle: the facts come from the reports, the digest and the canon; the spine is what the reports put first; hindsight only along a cause a report states; `facts_used` lists entity ids and canon ids; no traits input. Inquiry block: `lead_up` is a list of headlines; no `event`.
- [ ] **Step 7: Edit the spec** sections under Files: "Reports flow down the pipeline; requests flow up"; the term Report replaces Event; §8.3 is the final report table.
- [ ] **Step 8: Run** `python -m pytest tests/test_prompts.py tests/test_report.py tests/test_config.py tests/test_call.py tests/test_tick.py tests/test_narrate.py -q`. Expected: PASS.
- [ ] **Step 9: Commit** `feat: events removed, prompts for free-text reports`.

**End of stage 2.** Ask the user to run the full suite and to play a few ticks.

---

## Stage 3: Explore

### Task 13: What an Explore call may read, list and write

**Files:**
- Modify: `chronicler/policy.py` (`classify`, `can_read`), `chronicler/tools.py` (`ToolBox`), `chronicler/dossier.py` (new `explore_dossier`)
- Modify: `tests/test_policy.py`, `tests/test_tools.py`, `tests/test_dossier.py`
- Modify spec: §8.4, §8.6

**Interfaces:**
- Produces: `policy.classify` returns `"chronicle"` for `chronicle/<x>.md`; `policy.can_read(role: str, path: str, mode: str = "tick") -> bool`: in `explore` mode a domain role may also read `chronicle/<x>.md` and `_archive/<its own folder>/<x>.md`.
- Produces: `ToolBox(role, world, minimal, mode, limits, read_only: bool = False)`. The mode given at construction decides reads and listings for the whole call, also after `begin_revision`. With `read_only`, `write_files` raises `ToolError("A step is paused: this call may not write.")`.
- Produces: in an explore call `list_files("chronicle")` lists the chronicle entries by path, and `list_files("_archive/<own folder>")` lists the agent's archived files as `<path> | <name> | <type>`.
- Produces: `dossier.explore_dossier(role: str, index: Index, question: str, limits: Limits) -> Dossier`: own active entities whose id, name or an alias occurs in the question as whole words, ignoring case, then own entities linked to or from them, at most `limits.dossier_own`; foreign entities that occur in the question give the summaries and at most `limits.dossier_foreign_paths` paths.

- [ ] **Step 1: Write failing tests.**
  - `tests/test_policy.py::test_explore_reads_chronicle_and_own_archive`: in `explore` mode `economy` reads `chronicle/P-0001-100-01-01.md` and `_archive/economy/x.md`, not `_archive/factions/x.md`, not `ticks/0001.md`; in `tick` mode none of them.
  - `tests/test_tools.py::test_explore_box_keeps_its_reads_after_a_revision`: after `begin_revision` an explore box still reads a chronicle entry.
  - `tests/test_tools.py::test_read_only_box_refuses_writes`: also for the observations file.
  - `tests/test_tools.py::test_list_files_in_an_explore_call`: `chronicle` and the own archive are listed; a foreign archive is refused; in a tick box both are refused.
  - `tests/test_dossier.py::test_explore_dossier_matches_names_aliases_and_ids`: the question "How does the Grain Kingdom tax Karth City?" gives `factions/karth.md` to `factions` (alias) and `population/karth-city.md` as a foreign path; a question that names nothing gives an empty dossier.
- [ ] **Step 2: Run** `python -m pytest tests/test_policy.py tests/test_tools.py tests/test_dossier.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** as the Interfaces say. `_read_one` and `list_files` pass the construction mode to the policy.
- [ ] **Step 4: Edit §8.4 and §8.6:** what an explore call may read and list; the read-only call.
- [ ] **Step 5: Run** the three test files. Expected: PASS.
- [ ] **Step 6: Commit** `feat: what an explore call may read, list and write`.

---

### Task 14: Explore prompts

**Files:**
- Create: `prompts/Chronicler-explore_answer-prompt.md`
- Modify: `prompts/Chronicler-explore_route-prompt.md`, `prompts/Domain-explore-prompt.md`, `chronicler/prompts.py` (`CHRONICLER_KINDS` gains `"explore_answer"`; `"recall"` stays until Task 15), `chronicler/config.py` (`EASY_CHRONICLER_KINDS` gains `"explore_answer"`), `tests/fakes.py` (`chron_defaults`), `tests/test_prompts.py`

**Interfaces:**
- Consumes (built by Task 15):
  - route answer: `{"path", "question", "owners", "answer"}` with `path` one of `clarify`, `unclear`, `boundary`, `future`, `ask`.
  - explore brief: `role`, `mode: "explore"`, `question`, `date`, `dossier`, `answers` (the answers of agents asked before this one, each `role` and `answer`), `paused` (true when the call may not write).
  - `explore_answer` input: `context`, `text`, `clarification`, `today`, `answers` (each `role`, `answer`), `newly_established` (each `path`, `added`), `paused`. Its answer: `{"answer": str}`.

- [ ] **Step 1: Write failing tests** in `tests/test_prompts.py`.
  - `test_route_prompt_has_no_recall_path`: the route prompt holds `` `ask` `` and none of `recall`, `not_recorded`, `records`.
  - `test_explore_prompt_states_its_limits`: the explore prompt holds the 5-file cap and "one line" of the observations file, and names `list_files`.
- [ ] **Step 2: Run** `python -m pytest tests/test_prompts.py -q`. Expected: FAIL.
- [ ] **Step 3: Rewrite `Chronicler-explore_route-prompt.md`.** Paths, first that fits: `clarify` (first call only), `boundary`, `future`, `ask`, and `unclear` after a reply. `ask` names one owner, or two only when the question plainly needs two; never more. Questions about the past also go to `ask`: the agents answer from the record and say what is not recorded. A paused step does not change the choice. The fields `records` and the path `not_recorded` are gone.
- [ ] **Step 4: Rewrite `Domain-explore-prompt.md`.** The agent answers the question in `report`, in plain statements, from what is recorded. It finds files with `list_files` and `read_files`, including chronicle entries and the files of its own ended entities. It reads every observations file. A past that is not recorded is answered as not recorded and never invented. Where the present is not recorded it may add detail under today's limits: it changes at most 5 files (keep the wording `at most 5 files`, which a test matches), all existing files of its own, its observations file among them; in an entity file it adds to the body only, nothing moves, and no current figure is added; in its observations file it changes one line and never the header. When `paused` is true it writes nothing. It reads `answers` and does not repeat or contradict the owner of a fact. `entities` lists what the answer is about; `headline` is one line; the other fields are empty.
- [ ] **Step 5: Write `Chronicler-explore_answer-prompt.md`.** Take the voice rules from `Chronicler-recall-prompt.md` (the world's voice, the tone guideline, no ids or paths, dates in the world's calendar, no advice). The answer is built only from `answers`; it adds no fact. It says plainly what the agents reported as not recorded. Detail listed in `newly_established` is marked once as newly established. When `paused` is true it says that a step waits for the user's answer.
- [ ] **Step 6: Update `SELF_REFERENCES` and `chron_defaults`** (`explore_answer` answers `{"answer": ""}`).
- [ ] **Step 7: Run** `python -m pytest tests/test_prompts.py tests/test_config.py -q`. Expected: PASS.
- [ ] **Step 8: Commit** `feat: prompts for Explore answered by domain agents`.

---

### Task 15: Explore answered by domain agents

**Files:**
- Modify: `chronicler/explore.py`, `chronicler/tick.py` (`TickState`, `_brief_and_dossier`, `run_agents`, `run_zero_pass`, `run_detail`), `chronicler/call.py` (`run_agent_call`), `chronicler/brief.py`, `chronicler/chron.py` (`ask`), `chronicler/runner.py` (`ChronSession`), `chronicler/tools.py`, `chronicler/prompts.py`, `chronicler/config.py`, `chronicler/ui/debug_view.py`
- Delete: `prompts/Chronicler-recall-prompt.md`
- Modify: `tests/test_explore.py`, `tests/test_chron.py`, `tests/test_tools.py`, `tests/test_config.py`, `tests/test_logs.py`, `tests/test_session.py`, `tests/test_prompts.py`, `tests/fakes.py`; in `tests/ui/test_debug_view.py` and `tests/ui/test_world_view.py` only remove what names Recall
- Modify spec: §7.7, §10.2 (Explore while paused), §10.6, §12, §13, §15, §16 (item 4), §17.3, §17.6

**Interfaces:**
- Consumes: `explore_dossier`, the read-only `ToolBox`, the prompts of Task 14.
- Produces in `chronicler/explore.py`: `PATHS = ("clarify", "unclear", "boundary", "future", "ask")`; `Route(path, question, owners, answer)`; `COULD_NOT_ANSWER = "The question could not be answered."`; `added_text(repo, base: str, paths: list[str]) -> list[dict]` (for each path, the lines of the file now that the file at `base` did not have, as `{"path", "added"}`, read with `Repo.show`).
- Produces: `tick.run_detail(app, cal, prompt, roles, question, *, read_only=False) -> tuple[list[dict], PassRecord | None]`: the answers (`role`, `answer`) and the pass record, or `None` when no call merged a file.
- Produces: `TickState.read_only: bool = False` and `TickState.answers: list[dict]` (neither is stored); `run_agent_call(ctx, role, brief, dossier_own, dossier_foreign, mode="tick", *, read_only=False)`; `build_brief(..., answers: list[dict] | None = None, paused: bool | None = None)`.
- Produces: `CHRONICLER_KINDS` and `EASY_CHRONICLER_KINDS` have no `"recall"`. `chron.ask` and `ChronSession` have no `tools` parameter. `RecallTools` and `RECALL_TOOL_SCHEMAS` are removed.

- [ ] **Step 1: Write failing tests** in `tests/test_explore.py` (replace the Recall tests).
  - `test_agent_answer_reaches_the_reply`: the route is `ask` with `["economy"]`; the Economy call reports "Grain is dear."; the `explore_answer` input has `answers == [{"role": "economy", "answer": "Grain is dear."}]`; the outcome's answer is the call's answer.
  - `test_explore_without_changes_leaves_no_trace`: `repo.head()`, the live prompt tags and the files under `ticks/` are the same before and after; `outcome.prompt is None`; no Continuity call was made. *(Review Focus 4)*
  - `test_explore_with_a_change_is_audited_and_tagged`: the agent adds a sentence to an entity body; Continuity is called; a prompt tag exists; `newly_established` holds that path and the added sentence.
  - `test_second_agent_gets_the_first_answer`: with two owners, the second brief's `answers` holds the first.
  - `test_explore_dossier_comes_from_the_question`.
  - `test_explore_writes_no_report_file`: `reports/` is unchanged by an Explore that changed an entity file. *(Review Focus 8)*
  - `test_explore_while_paused_cannot_write`: with `state.paused` set, a `write_files` call of the agent gets the refusal, nothing changes, `state.paused` is as before, and the `explore_answer` input has `paused: true`. *(Review Focus 4)*
  - `test_failed_explore_resets_and_says_so`: an agent that fails twice gives `COULD_NOT_ANSWER`, and `master` is where it was.
  - `test_route_check`: `ask` with no owner, three owners, owners out of order or `arcana` without magic is sent back; `clarify` after a reply is sent back.
- [ ] **Step 2: Run** `python -m pytest tests/test_explore.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement the pass.** In explore mode `_brief_and_dossier` uses `explore_dossier` and adds `answers` and `paused` to the brief; `run_agents` appends each answer (the report's `report`) to `ts.answers`. `run_detail` runs the agents; when no call merged a file it returns the answers and `None` without an audit; otherwise it audits as today (one revision, a second audit) and ends the pass.
- [ ] **Step 4: Implement the action.** `run_explore`: route; for `ask`, note `base = repo.head()`, run `run_detail` with `read_only=bool(state.paused)`; on `TickFailed` reset and return `COULD_NOT_ANSWER`; with no record reset `master` to `base`; with a record tag and push, and build `newly_established` with `added_text`; then make the `explore_answer` call with the tone guideline.
- [ ] **Step 5: Remove Recall:** the kind, the prompt file, `recall()`, `_log_reads`, `RecallTools`, its schemas, the `tools` parameter, and the `recall` branch of `debug_view.debug_rows`. In `tests/fakes.py::chron_defaults` drop `recall` and make the default route read-only and without agents: `{"path": "future", "question": "", "owners": [], "answer": "Only the passing of time will tell."}`; tests that need agents script an `ask` route. In `tests/test_config.py` the loop over the cheap kinds becomes `("intake", "span", "explore_answer")`.
- [ ] **Step 6: Edit the spec.** §10.6 from design §8. §10.2: while paused, Explore runs read-only. §7.7: nothing reads old records. §12: the Chronicler model reads no entity, canon or technology file through tools. §15: the Explore rows. §17.6: no Recall row.
- [ ] **Step 7: Run** `python -m pytest tests/test_explore.py tests/test_chron.py tests/test_tools.py tests/test_config.py tests/test_logs.py tests/test_session.py tests/test_prompts.py tests/test_tick.py -q`. Expected: PASS.
- [ ] **Step 8: Commit** `feat: Explore answered by domain agents, Recall removed`.

---

### Task 16: Final sweep

**Files:**
- Modify: `docs/specs/chronicler-v10.md`, `docs/superpowers/specs/2026-12-10-canon-observations-reports-explore-design.md` (status line)

- [ ] **Step 1: Search for leftovers** with Serena's `fs.search_for_pattern` over `chronicler`, `tests` and `prompts`: `events`, `upstream`, `urgent`, `recall`, `role_of_event`, `canon/population`, `canon/conflicts`, `genesis_`. Each hit is removed or is one of: "Ongoing events:" in the UI, the word "event" in prose about the world.
- [ ] **Step 2: Read the spec from top to bottom** for the same words and for numbers that no longer match `Limits` (§13). Fix what is left. Update the opening summary of changes and §16.
- [ ] **Step 3: Update the Serena memory `core`** (`mem.edit_memory`): the new modules `observations.py` and `reports.py`, and that `docs/superpowers/plans/` holds plans 1 to 9.
- [ ] **Step 4: Set the design's status** to "implemented by plan 9".
- [ ] **Step 5: Run** `python -m pytest tests/test_prompts.py tests/test_config.py -q`. Expected: PASS.
- [ ] **Step 6: Commit** `docs: spec sweep after plan 9`.

**End of stage 3.** Ask the user to run the full suite and to try Explore in a fresh world.
