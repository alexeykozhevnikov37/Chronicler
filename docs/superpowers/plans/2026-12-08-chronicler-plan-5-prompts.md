# Chronicler Plan 5: Prompts (Phase 5) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every in-app prompt match spec v10 and the code: revise the seven domain prompts and the Continuity prompt, and pin all prompts with tests.

**Architecture:** There are no skills. Every instruction the agents get is a system prompt in `prompts/`. The 12 `Chronicler-<kind>-prompt.md` files are already written (commits `dd552a6`..`926bfea`). Two call kinds have prompts of their own, each a complete system prompt that replaces the role's: `Domain-explore-prompt.md` for an `explore` call to a domain agent, and `Continuity-preflight-prompt.md` for a `preflight` call to Continuity. Both are written and wired (Task 1, done). What remains is to bring the eight role prompts to v10 and pin everything with `tests/test_prompts.py`.

**Tech Stack:** Python 3.11+, jsonschema, pytest. No new dependency.

**Spec:** `docs/specs/chronicler-v10.md` (§8.1–8.6, §9, §10.8, §16.11). Plan 4 ("Left for Phase 5") names what this plan finishes. Prompt text is judgment work: the implementer writes it from the spec and the existing prompt, and the tests pin only what a machine can check.

## Global Constraints

- Everything in the Global Constraints of Plans 1–4 still holds. In particular, every numeric limit lives in `Limits`, and tests never touch the network.
- Text files are UTF-8, use `\n` and end with a newline.
- There is no `skills/` folder. A prompt never tells the model to load, use or follow a skill.
- The system prompt of a call is chosen by `load_system_prompt(prompts_dir, role, mode)` in `chronicler/call.py`: `Domain-explore-prompt.md` for `mode == "explore"` on a domain role, `Continuity-preflight-prompt.md` for `mode == "preflight"` on `continuity`, otherwise `<Role>-system-prompt.md`. A mode prompt replaces the role prompt; it is never appended. So each of the two must stand alone: role, principles, what the agent reads and writes, order of actions, report format and mistakes.
- **Every prompt is independent.** An agent is given exactly one system prompt and cannot see another. A prompt never mentions another prompt, a "call kind" handled by one, a skill, or "the instructions above". It describes its own job only, and names the other actors (the Chronicler, the domain agents, the auditor) only as the world's cast. So `Continuity-system-prompt.md` is audit-only, with no preflight text, and a domain role prompt has no `explore` branch.
- Paths in a prompt are relative to the world folder, exactly as the tools take them (`world.yaml`, `canon/general.md`, `economy/<entity>.md`). The literal `{world_stub}` is never substituted by any code, so it must not appear.
- Prompts contain no git instruction and no `needs` field.
- Dates in examples are `Y-MM-DD`, for example `431-06-12`.
- Prompt caps match `Limits` (`body_words` 450, `summary_chars` 200, `canon_world` 40, `canon_domain` 40, `tech_entries` 20, `revision_files` 3, `explore_files` 5). A prompt never states a number that `Limits` does not hold.
- An `explore` call may not create entities, change `status`, `links`, `ongoing` or `as_of`, or touch technology files (`chronicler/lint.py::_rule_explore`). The explore prompt says so.
- Role names in code are lower case: `environment`, `arcana`, `population`, `economy`, `culture`, `factions`, `conflict`, `continuity`.
- Run tests with `python -m pytest`.
- Stale-text tests match whole words with a regex (`\bgit\b`, `\bcommit\b`), so "digit" and "legitimate" pass.

## Review Focus

1. An `explore` call to any domain agent, and a `preflight` call to Continuity, gets its own prompt and not the role prompt. → Task 1 (done).
2. A preflight text that is a question or a hedge (`unclear`) gets the one-sentence `notes` the user will read. → Task 1 (prompt), Task 3 (Continuity prompt).
3. The Genesis audit has `period: null`, no mandatory items and `genesis: true`. Continuity must not flag "no events" or a missing period, and must judge only the starting files. → Task 3.
4. A prompt example that drifts from its schema (a key added to the schema, an enum value renamed). The example then teaches the model an answer that fails validation on every call. → Tasks 1, 2 and 3.
5. A prompt quotes a cap that has since moved in `Limits` (body of 400 words against `body_words` 450 is already the case in the domain prompts). → Task 2.

## File Structure

- Done: `prompts/Domain-explore-prompt.md`, `prompts/Continuity-preflight-prompt.md` (new); `skills/` deleted (its `chronicler-explore.md` is covered by `Chronicler-explore_route-prompt.md` and `Chronicler-recall-prompt.md`); `chronicler/call.py::load_system_prompt`; the `explore` and `preflight` lines removed from the eight role prompts; `CLAUDE.md` names the two mode prompts.
- Modify the seven `prompts/<Domain>-system-prompt.md` files and `prompts/Continuity-system-prompt.md`.
- Modify `docs/specs/chronicler-v10.md` §16.11.
- Create `tests/test_prompts.py`. Modify `tests/test_chron.py::test_prompts_exist`, which still accepts placeholders.

---

### Task 1: Mode prompts replace role prompts (done in this session)

**Files:** `prompts/Domain-explore-prompt.md`, `prompts/Continuity-preflight-prompt.md`, `chronicler/call.py`, `tests/conftest.py`, `tests/test_call.py`, `CLAUDE.md`.

- [x] Wrote both prompts as complete system prompts. Their example reports validate against `REPORT_SCHEMA` and `VERDICT_SCHEMA`.
- [x] `load_system_prompt(prompts_dir: Path, role: str, mode: str = "tick") -> str`, called with the call's `mode` at both call sites. Tests: `test_explore_call_uses_the_explore_prompt_for_every_domain_role`, `test_preflight_call_uses_the_preflight_prompt`, `test_other_modes_use_the_role_prompt_alone`.
- [x] Removed the "load the explore skill" and "use the preflight skill" lines from the eight role prompts; deleted `skills/`.
- [ ] **The preflight brief must carry `question` for an answer** (spec §8.2; the preflight prompt relies on it). Today `build_continuity_brief` (`chronicler/brief.py:77-83`) has no such argument, and neither `preflight_call` (`chronicler/decree.py:67-72`) nor the step (`chronicler/step.py:227`) passes one. Add `question: str | None = None` to `build_continuity_brief`, put `"question"` in the preflight brief when it is given, pass the paused Inquiry's question from the answer path, and test it in `tests/test_inquiry.py` or `tests/test_decree.py` (an answer's preflight brief holds the question; a decree's holds none). If this is dropped instead, remove `question` and the "answer to the Inquiry's `question`" sentence from `Continuity-preflight-prompt.md`.
- [ ] Add to `tests/test_prompts.py` (Task 2 creates the file and the `report_example` helper): `test_mode_prompts_exist_and_stand_alone` (each file starts with a `# ` title, contains `## Role` and `## Report format`, no `{world_stub}`, no word `skill`), `test_explore_prompt_example_matches_schema`, `test_preflight_prompt_example_matches_schema`, `test_explore_prompt_cap_matches_limits` (`at most (\d+) files` equals `Limits().explore_files`), `test_preflight_prompt_lists_all_four_statuses`.

---

### Task 2: Revise the seven domain prompts

**Files:**
- Modify: `prompts/{Environment,Arcana,Population,Economy,Culture,Factions,Conflict}-system-prompt.md`
- Test: `tests/test_prompts.py`

**Interfaces:**
- Consumes: `REPORT_SCHEMA` (`chronicler/report.py:26`), `Limits` (`chronicler/config.py`), `DOMAIN_ROLES`.
- Produces: helper `report_example(text: str) -> dict`, which parses the first fenced `json` block of a prompt. Task 3 reuses it.

- [ ] **Step 1: Write the failing tests** (parametrized over the seven files; Arcana, Environment and the rest each get their own case id):
  - `test_domain_prompt_has_no_stale_text`: none of `{world_stub}`, the whole words `git` and `commit`, `chronicle-domain`, `needs`-as-a-field (`` `needs` ``).
  - `test_domain_report_example_matches_schema`: `jsonschema.validate(report_example(text), REPORT_SCHEMA)`.
  - `test_domain_report_example_uses_the_role_code`: event ids contain `-<code>-` with the code from §8.3 (env, arc, pop, eco, cul, fac, con), and `inbox_out[].to` is in `DOMAIN_ROLES`.
  - `test_domain_prompt_caps_match_limits`: the body-word cap (regex `(\d+) words`) equals `Limits().body_words` and the summary cap (`(\d+) characters`) equals `summary_chars`; the technology file size (`about (\d+) entries`) equals `tech_entries`; the file caps (`at most (\d+) files`) equal `revision_files` or `explore_files`. Each regex is searched in the sentence it belongs to; a prompt that does not state a number is not failed.
  - `test_domain_prompt_dates_are_full`: the regex `(?<![\d-])\d{1,2}-\d\d(?![\d-])` (a month-day pair that is not the tail or head of a longer date) finds nothing, and every `\d+-\d\d-\d\d` date in the examples parses as `Y-MM-DD`.
  - `test_domain_prompt_names_every_tool`: mentions `read_necessary_files`, `read_file` and `write_file`; the tools paragraph says the app inserts the first one.
  - `test_domain_prompt_has_no_skill_or_mode_branch`: no word `skill`, and no sentence that sends the agent elsewhere for `mode` `explore` (an explore call never reads this prompt).
- [ ] **Step 2: Run** `python -m pytest tests/test_prompts.py -k domain -v`. Expected: on all seven, the stale-text test (git lines), the caps test ("400 words at most" against `body_words` 450) and the tools test (the paragraph names two tools) fail. The schema and role-code tests already pass (the examples validate today) and guard against drift. The "about 20 entries" check finds nothing in Environment, which owns no technology file, and is skipped there.
- [ ] **Step 3: Revise each prompt.** The same edits apply to all seven; read the file first, because the numbers differ by domain:
  - `{world_stub}/` is already removed from all prompts (paths relative to the world folder, as the tools take them); the test pins it.
  - Delete "You never run git", "Do not commit; the Chronicler does" and the git line of the mistakes list. Replace with one sentence: files are written only with `write_file`, and the app saves them.
  - Tools: three tools. `read_necessary_files` is called for the agent by the app at the start; the agent reads further with `read_file` and writes whole files with `write_file`. A path outside the role's area is refused with an error to react to.
  - The `explore` branch is already gone (Task 1). The prompt describes `tick` and `revision` calls only.
  - Body cap 450 words (`body_words`), not 400.
  - `revision` and `explore` limits as `revision_files` and `explore_files`.
  - Report: the example must equal `REPORT_SCHEMA`; `log` stays one string; `kind` of an `inbox_out` item is `effect`.
  - Add the v10 rules the prompts lack, from §8.5: follow `world_notes`, treat mandatory items and upstream events as fixed and log `[contradiction]` when one contradicts the files, state only facts of the own domain, a quiet period is valid, raise an Inquiry only for a fact only the user can give.
  - Keep each prompt's domain content (principles, common-sense tables) as it is unless it contradicts §3.2 domain boundaries.
- [ ] **Step 4: Run** `python -m pytest tests/test_prompts.py -k domain -v`. Expected: PASS.
- [ ] **Step 5: Commit** `docs: revise the seven domain prompts to v10`

---

### Task 3: Revise the Continuity prompt

**Files:**
- Modify: `prompts/Continuity-system-prompt.md`
- Test: `tests/test_prompts.py`

**Interfaces:**
- Consumes: `VERDICT_SCHEMA` (`chronicler/verdict.py:19`), `report_example` (Task 2), the Genesis packet (`chronicler/genesis.py:355-358`: `period: null`, `mandatory: []`, `calls: []`, `findings: {}`, `genesis: true`, and `index.records` holding every entity of the world).
- Produces: a prompt whose example verdict validates, and which describes two jobs: the audit of a pass and the audit of the starting files at Genesis.

- [ ] **Step 1: Write the failing tests**
  - `test_continuity_prompt_has_no_stale_text`: as in Task 2.
  - `test_continuity_example_matches_verdict_schema`: `jsonschema.validate(report_example(text), VERDICT_SCHEMA)`.
  - `test_continuity_prompt_has_no_preflight_branch_or_skill`: no word `skill`, and the example's `preflight.status` is `none`.
  - `test_continuity_prompt_covers_genesis_audit`: contains `genesis`.
  - `test_continuity_caps_match_limits`: `canon_world`, `canon_domain` and `tech_entries` values match `Limits`.
- [ ] **Step 2: Run** `python -m pytest tests/test_prompts.py -k continuity -v`. Expected: FAIL.
- [ ] **Step 3: Revise the prompt.**
  - Same mechanical edits as Task 2 (relative paths, no git). The tools paragraph says "two tools": Continuity has `read_necessary_files`, `read_file` and `write_file` in an audit, so say three. Lower-case the role names in the example (`"agent": "economy"`, `"from": "economy"`): the schema enum is lower case and the example fails it today.
  - The `preflight` branch is already gone (Task 1). The prompt describes the audit and the Genesis audit only; remove the preflight status from its report format and the `preflight` field notes except the required `status: none`, and drop the "When to ask the user" text about decrees.
  - Add a Genesis audit section: the brief has `genesis: true` and no period. Judge only the starting files against `world.yaml`, canon and each other. Events, a period, mandatory items and requests do not exist, so their absence is never a violation. The usual violations that apply are `world.yaml`, canon, impossible facts, technology that is not listed, and facts stated outside the owner's domain. The fix names the agent that owns the file, and the owner of the file will be asked to correct it. The brief has no diff, so "work from the diff" does not apply: every domain canon and technology file is already in the conversation (`changed_domains` is all domains, `genesis.py:317`), and the index records of the packet list every entity.
  - Canon caps from `Limits`, including `canon_boundaries` and `canon_decrees`; one `canon_line_chars` limit for a line.
  - Event ids and the verdict example match `VERDICT_SCHEMA` exactly.
- [ ] **Step 4: Run** `python -m pytest tests/test_prompts.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `docs: revise the Continuity prompt to v10 and add the Genesis audit`

---

### Task 4: Pin the Chronicler prompts and close the spec item

**Files:**
- Modify: `tests/test_chron.py:78-82` (`test_prompts_exist`)
- Modify: `docs/specs/chronicler-v10.md` (§16, item 11)
- Test: `tests/test_prompts.py`

**Interfaces:**
- Consumes: `KINDS` (`chronicler/chron.py:18`), `prompt_path`.
- Produces: a full-suite guarantee that no prompt is a placeholder.

- [ ] **Step 1: Write the failing tests**
  - `test_every_chronicler_kind_has_a_written_prompt` (parametrized over `KINDS`): the file starts with `# Chronicler`, is longer than 2000 characters, and does not contain `Placeholder`.
  - `test_no_prompt_without_a_kind`: every `Chronicler-*-prompt.md` file in `prompts/` belongs to a name in `KINDS` (the removed `boundary` and `notes` prompts must not return).
  - `test_chronicle_prompt_forbids_suggesting_the_next_action`: the chronicle prompt contains "Never suggest what the user should do next".
  - `test_chronicler_prompts_carry_no_stub_text`: none contain `{world_stub}`. They may say "git repository" in their introduction, so there is no git check here.
  - `test_prompts_never_mention_each_other` (parametrized over every file in `prompts/`): the text contains none of the other prompt file names or stems (`-system-prompt`, `-explore-prompt`, `-preflight-prompt`, `Chronicler-<kind>`) and no word `skill`. "above" and "below" are allowed only in an explicit list of in-prompt references kept in the test (for example "listed above" and "nowhere above" in the Continuity audit prompt, "four sources above" in the preflight prompt, and the ones in the Chronicler span and end_of_tick prompts); a new use fails the test until a human reads it.
  - `test_role_prompts_describe_only_their_own_calls`: no domain role prompt contains `explore` or `preflight`; `Continuity-system-prompt.md` contains no `preflight call`, `in a preflight` or `before a decree`. It keeps the required `preflight` key in its example verdict and the field note, so the bare word is allowed there.
- [ ] **Step 2: Run** `python -m pytest tests/test_prompts.py -k chronicler -v`. Expected: the first may already PASS (prompts exist); fix only what fails.
- [ ] **Step 3: Tighten `test_prompts_exist`** in `tests/test_chron.py` so it no longer accepts the placeholder text.
- [ ] **Step 4: Update the spec.** §16.11 becomes a "Settled since v9" entry: the prompts are revised and the skills are gone (Plan 5), explore and preflight have system prompts of their own, and the Chronicler prompts are written. Three more lines are now wrong: §3.1 ("Skills, as code paths": say "Actions, as code paths"), §10.1 step 3 ("the role's system prompt": an explore or preflight call has a prompt of its own), and the §8.6 explore row ("No events, status changes or technology changes": add "no new entity files, and no change to `links`, `ongoing` or `as_of`", as `lint.py::_rule_explore` enforces).
- [ ] **Step 5: Run the whole suite** `python -m pytest`. Expected: all PASS.
- [ ] **Step 6: Commit** `test: pin the written prompts; settle spec item 11`

---

## Spec coverage

| Spec | Task |
|---|---|
| §16.11 no git instructions, tools instead of clones, full dates, no `needs`, v10's caps | 1, 2, 3 |
| §16.11 the `unclear` preflight status, §9.2 | 1 |
| §16.11 the Chronicler model prompts of §15 | already written; pinned in 4 |
| §8.4 tools, §8.5 rules, §8.6 call kinds | 1, 2, 3 |
| Explore and preflight instructions as system prompts, no skills | 1 |
| §10.8 Genesis audit | 3 |
| Plan 4 "Left for Phase 5": explore mode brief, narrative never suggests a next action | 1, 4 |

Decisions this plan makes where the spec is silent:
- **No skills.** The explore and preflight instructions are system prompts that replace the role prompt for that call kind (the user's decision). The Chronicler explore skill is gone because the explore-route and recall prompts cover it.
- **An explore call follows the lint, not the first wording of §8.6.** It edits the body of existing entity files in the agent's own folder; it creates no file and changes no `status`, `links`, `ongoing` or `as_of`.
- **`{world_stub}` is removed, not substituted.** The tools already resolve paths inside the world folder, so a prefix would only teach the model paths that the tools reject.
- **The 12 Chronicler prompts are not rewritten.** They are the user's own work; this plan only pins their existence and a few rules.
