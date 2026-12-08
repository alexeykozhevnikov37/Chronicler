# Second-Run Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix items 17-21, 23 and 24 of `docs/problems.txt` ("In-app test" list): a doubled world path, an API schema rejection, a Debug view without Genesis rows, a menu overlay with a units setting, logs under `logs/` per world, the Explore waiting text, and the `read_necessary_files` question. Item 22 (creative vs factual) is dropped.

**Architecture:** Small, separate changes. The world's files move to the root of its repository, so the path holds the slug once. A new `chronicler/schemas.py` strips what the API rejects from the schema that is sent, while the full schema still validates locally. `logs.py` writes one log per world under `logs/`. A new `chronicler/prefs.py` and `chronicler/ui/menu.py` hold the units preference and the menu overlay.

**Tech Stack:** Python 3.11+, PySide6, pytest (offscreen UI tests), stdlib `logging`, `anthropic` 2.14.0.

**Spec:** `docs/specs/chronicler-v10.md` (§6, §10.1, §15, §17). The spec is the source of truth. Every task that changes behavior edits the spec section it touches in the same commit.

## Decisions found while researching (read before starting)

- **Item 17 changes the layout.** The path is `<worlds home>/<id>/worlds/<id>` because each repository holds the world under `worlds/<id>/` (spec §6). The slug is removed for good: the world's files sit at the **root of the repository**, so the path is `<worlds home>/<id>/` and, with the default home, `Chronicler\worlds\ruruk`. `AppConfig.world_rel` becomes the empty string (the world folder is the repository root). Worlds built in the old layout are **not migrated**: they have no `world.yaml` at their `P-0001` tag, so Load world leaves them out (the user's test world `ruruk` has to be made again, or moved by hand: `git mv` its files up one level, which is outside this plan).
- **Item 19 is the Genesis message only.** `GenesisFlow.call_log` is separate from the message's `debug` list, so the Genesis message has no rows. The Explore message is correct as it is and is not touched.
- **Item 24's premise is half right.** The contents of the necessary files are inserted into the conversation by the app: it builds an assistant `tool_use` turn and a `tool_result` turn before the model's first reply (`runner.py:144-155`), and the agent does not choose. The tool is also still declared in `TOOL_SCHEMAS` (`tools.py:183`) and answered by `AgentSession._run_tool`, so an agent could call it again. The prompts say exactly this ("The app calls `read_necessary_files` for you"). Nothing is removed. Task 8 pins this with tests.
- **Item 18's cause.** `actions.py:36` has `{"type": "integer", "minimum": 0}`; `blocks.py:18` has `minItems`/`maxItems` of 2, which the API rejects the same way, so the Inquiry and confirmation blocks would fail next.

## Global Constraints

- The application does in code whatever code can do; it calls an agent only for judgment.
- Every numeric limit lives in `chronicler/config.py` (`Limits`). No literal caps elsewhere.
- Only `chronicler/gitops.py` runs git.
- Dates are `Y-MM-DD`. Paths inside a world are POSIX-style and relative to the world folder.
- Text files are UTF-8, use `\n` and end with a newline.
- Run the tests with `python -m pytest tests -q`.
- No new window may open for work in progress (problem 8); the menu is an in-window overlay.

## Review Focus

- A model answer that breaks a stripped constraint (`years: -1`, a block with three versions) must reach the correction call and not crash. (Task 1)
- A world folder that is the repository root must not lose `.git`, `.agents` or the app's local files when a late-boundary Inquiry restores the tree. (Task 2)
- A world in the old layout must be left out of Load world, and must not crash the list. (Task 2)
- A world built before this plan has no `genesis-debug.json`; it must open with an empty Genesis debug list. (Task 3)
- An unwritable `logs/` folder must not stop the app from starting. (Task 5)
- "To main menu" during the Genesis confirm (files being written) must stop the work and leave no half-built world in the Load list. (Task 7)

## File Structure

- `chronicler/schemas.py` (new), `chronicler/runner.py`: schema sanitizer (Task 1).
- `chronicler/config.py`, `chronicler/gitops.py`, `chronicler/genesis.py`, `chronicler/packet.py`, `chronicler/worlds.py`, `chronicler/call.py`, `chronicler/step.py`, `chronicler/tick.py`: world at the repository root (Task 2).
- `chronicler/genesis.py`, `chronicler/worlds.py`, `chronicler/session.py`: Genesis debug entries (Task 3).
- `chronicler/ui/texts.py`, `chronicler/ui/world_view.py`: Explore waiting text (Task 4).
- `chronicler/logs.py`, `chronicler/config.py`, `chronicler/ui/app.py`, `.gitignore`: logs per world (Task 5).
- `chronicler/prefs.py` (new), `chronicler/prompts.py`, `prompts/Units-SI.md`, `prompts/Units-US.md`: units (Task 6).
- `chronicler/ui/menu.py` (new), `chronicler/ui/app.py`, `chronicler/ui/world_view.py`, `chronicler/ui/genesis_view.py`: menu overlay (Task 7).
- `tests/test_prompts.py`, `tests/test_tools.py`: the `read_necessary_files` pins (Task 8).

Order: 1, 2, 3, 4 are independent. 5 before 7 (the menu switches the log). 6 before 7 (the menu sets the units). 8 last.

---

### Task 1: Send only schema keywords the API accepts (item 18)

**Cause:** `output_config.format.schema` rejects `minimum` (and `maximum`, `maxItems`, a `minItems` above 1, string length limits). `chron.ask` validates the answer locally with the full schema, so removing the keywords from the request loses nothing.

**Files:**
- Create: `chronicler/schemas.py`
- Modify: `chronicler/runner.py` (`_Session._request`, the `output_config["format"]` line)
- Test: `tests/test_schemas.py` (new), `tests/test_runner.py`
- Docs: `docs/specs/chronicler-v10.md`, the paragraph that describes structured answers (grep `schema`); add: constraints the API does not support are left out of the schema that is sent and are enforced by the local check and its one correction.

**Interfaces:**
- Produces: `api_schema(schema: dict) -> dict` in `chronicler/schemas.py`. It returns a deep copy without `minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum`, `multipleOf`, `minLength`, `maxLength`, `maxItems`, `uniqueItems`, and without `minItems` unless it is 0 or 1. It walks `properties` (values only; a property may be named `minimum`), `items`, `anyOf`, `allOf`, `$defs` and `definitions`. It never changes its argument.
- Produces: `UNSUPPORTED: frozenset[str]` in the same module (the removed keywords, for the guard test).

- [ ] **Step 1: Write the failing tests** in `tests/test_schemas.py`:
  - `test_strips_numeric_and_array_constraints`: `api_schema({"type": "integer", "minimum": 0}) == {"type": "integer"}`; `api_schema({"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2}) == {"type": "array", "items": {"type": "string"}}`; `minItems: 1` stays.
  - `test_keeps_a_property_named_minimum`: an object with `properties: {"minimum": {"type": "integer", "minimum": 1}}` keeps the key `minimum` under `properties` and loses the inner constraint.
  - `test_does_not_mutate_its_argument`: deep-compare before and after.
  - `test_every_schema_in_the_code_is_clean`: for each module in `chronicler.actions, blocks, explore, narrate, report, verdict, genesis, world`, every attribute whose name ends in `_SCHEMA` and is a dict satisfies: no key in `UNSUPPORTED` anywhere in `api_schema(it)` (a recursive walk that skips property names). Assert the list of schemas found is not empty and contains `_SPAN_SCHEMA` and `_INQUIRY_SCHEMA`.
  - `test_local_validation_still_rejects_what_was_stripped`: `Draft202012Validator(actions._SPAN_SCHEMA).is_valid({"years": -1, "months": 0, "days": 0, "reason": "x"})` is `False`; `blocks._INQUIRY_SCHEMA` rejects `definitions` with three entries.
  In `tests/test_runner.py`: `test_request_sends_a_clean_schema`: with the existing fake client and an `output_schema` containing `minimum`, the captured `kw["output_config"]["format"]["schema"]` has no `minimum`.
- [ ] **Step 2: Run them.** `python -m pytest tests/test_schemas.py tests/test_runner.py -q`. Expected: FAIL (module missing; the schema still has `minimum`).
- [ ] **Step 3: Implement** `api_schema` and `UNSUPPORTED`; in `_Session._request` send `api_schema(self.output_schema)`. Leave the schema constants as they are: they keep their constraints for the local validator.
- [ ] **Step 4: Run the tests.** Same command, then `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 5: Commit** `fix: leave API-unsupported keywords out of the schema that is sent`.

---

### Task 2: The world's files sit at the repository root (item 17)

**Cause:** `AppConfig.world_rel` is `worlds/<id>` (`config.py:99`), so every world folder is `<home>/<id>/worlds/<id>`. The default home is `~/Chronicler/worlds`, so the path reads `Chronicler\worlds\ruruk\worlds\ruruk`.

**Files:**
- Modify: `chronicler/config.py:97-99` (`world_rel`), `chronicler/gitops.py` (`restore_tree` line 184, `_prefix` line 222, `changed_files`, `changed_outside`, `merge_call`), `chronicler/genesis.py:295` (`world = main / "worlds" / wid`), `chronicler/packet.py:135-136` (the `paths` list), `chronicler/worlds.py:59` (`rel`), `README.md`
- Callers that only use `world_rel` and need no change: `chronicler/call.py` (lines 119, 123, 148, 173, 240), `chronicler/step.py:267`, `chronicler/tick.py:51,55`
- Test: `tests/test_config.py`, `tests/test_gitops.py`, `tests/test_worlds.py`, `tests/test_genesis.py`, `tests/test_packet.py`, plus the fixtures below
- Docs: `docs/specs/chronicler-v10.md` §6 (lines 138-148): the repository holds the world at its root; the layout block shows `<worlds home>/<world>/` with `world.yaml`, `canon/` and the rest directly in it, next to `.git/`; delete the sentence "so a world repository has exactly one entry in `worlds/`"; the example path is `~/Chronicler/worlds/ruruk/world.yaml`.

**Interfaces:**
- Changes: `AppConfig.world_rel -> str` returns `""` (the world folder is the repository root); `App.main_world` and `App.agent_world` are then `cfg.repo` and `cfg.agent`.
- Changes: in `gitops.py`, an empty `under` means the whole tree. `_prefix("")` returns `""`; `changed_files(name, under="")` returns every changed file; `changed_outside(name, "")` returns `[]`; `merge_call(..., under="")` filters nothing; `restore_tree(ref, "", subject)` uses the pathspec `.` and must leave `.git` alone (git does this itself).
- Changes: `build_packet` builds `paths` with `posixpath.join(wr, f)`, so an empty `wr` gives `economy` and not `/economy`.
- Changes: `list_worlds` reads `world.yaml` and `state.yaml` at the tag with no prefix; a repository with no `world.yaml` at its latest tag (an old-layout world) is skipped.
- Test fixtures to change: `tests/conftest.py:27` keeps building a source folder, but `:106` copies it into `main` itself (`shutil.copytree(world, main, dirs_exist_ok=True)`) and `W = "worlds/testia"` in `tests/test_gitops.py`, `tests/test_final_fixes.py`, `tests/test_call.py`, `tests/test_call_flow.py` becomes `W = ""` (or the call is rewritten without it); the same copy change in `tests/test_session.py:26`, `tests/test_worlds.py:25`, `tests/ui/conftest.py:17`; `tests/test_gitops.py:51,55,145-157` use root paths.

- [ ] **Step 1: Write the failing tests.**
  - `tests/test_config.py::test_world_path_has_the_slug_once`: `world_config(Settings(worlds_home=Path("/h/worlds")), "ruruk").repo / ...` joined with `world_rel` gives parts where `"ruruk"` occurs once and `"worlds"` once (`Path("/h/worlds/ruruk")`).
  - `tests/test_genesis.py::test_genesis_writes_the_world_at_the_repository_root`: after a full confirm, `<home>/<id>/world.yaml` exists and `<home>/<id>/worlds` does not.
  - `tests/test_gitops.py::test_restore_tree_at_the_root_keeps_git_and_untracked_app_files`: restore with `under=""` returns the world to the base commit, `.git` still works and a file under `.git/chronicler/` is still there. `test_changed_files_with_empty_under_lists_all` and `test_changed_outside_with_empty_under_is_empty`.
  - `tests/test_packet.py::test_packet_paths_have_no_leading_slash`: with `world_rel == ""` the `repo.commit_diff` paths are `economy` and `technology`, not `/economy`.
  - `tests/test_worlds.py::test_old_layout_world_is_left_out`: a repository with `P-0001` whose files are under `worlds/<id>/` is not in `list_worlds`, and the call does not raise.
  - The existing session, call and tick tests keep passing on the new fixtures.
- [ ] **Step 2: Run them.** `python -m pytest tests/test_config.py tests/test_genesis.py tests/test_gitops.py tests/test_packet.py tests/test_worlds.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the interfaces and the fixture changes. Search the whole tree once for `"worlds"`, `worlds/` and `world_rel` and settle every hit (the list above is the result of that search at the time of writing). Add to the README one line that worlds made with an older version are not found by Load world.
- [ ] **Step 4: Run** `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 5: Commit** `fix: the world's files sit at the repository root, so the path has the slug once`.

---

### Task 3: Genesis rows in the Debug view (item 19)

**Files:**
- Modify: `chronicler/worlds.py` (constant and reader), `chronicler/genesis.py` (`_build`, before the `genesis` commit), `chronicler/session.py` (`WorldSession.open`, where the Genesis message is created)
- Test: `tests/test_genesis.py`, `tests/test_worlds.py`, `tests/test_session.py`
- Docs: `docs/specs/chronicler-v10.md` §6 (`.git/chronicler/` list), §17.6

**Interfaces:**
- Produces: `GENESIS_DEBUG = "genesis-debug.json"` and `read_genesis_debug(local_dir: Path) -> list[dict]` in `chronicler/worlds.py`. The reader returns `[]` when the file is missing or is not a JSON list.
- Consumes: `GenesisFlow.call_log` (every Chronicler call and the audit's agent entry).

- [ ] **Step 1: Write the failing tests.**
  - `tests/test_genesis.py::test_confirm_saves_the_call_log`: after a full confirm with the existing fake client, `read_genesis_debug(repo.local_dir)` holds `chronicler` entries whose `call` values include `genesis_turn`, `genesis_world` and `genesis_entities`, and one `agent` entry with `role == "continuity"`.
  - `tests/test_worlds.py::test_read_genesis_debug_tolerates_a_missing_or_broken_file`: both return `[]`.
  - `tests/test_session.py::test_genesis_message_carries_the_debug_entries`: write a one-entry file into the world's `local_dir`, open the session on a world with no `messages.jsonl`, and assert `session.messages.items[0].debug == entries`.
- [ ] **Step 2: Run them.** `python -m pytest tests/test_genesis.py tests/test_worlds.py tests/test_session.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** In `_build`, write `json.dumps(self.call_log)` to `repo.local_dir / GENESIS_DEBUG` through `textio.write_text` just before `repo.commit_main(... | genesis)`. In `WorldSession.open`, set `m.debug = read_genesis_debug(repo.local_dir)` when it creates the Genesis message. A world built earlier simply shows no rows. Touch nothing in the Explore code.
- [ ] **Step 4: Run** `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 5: Commit** `fix: the Genesis message keeps its call log for the Debug view`.

---

### Task 4: Waiting text during Explore (item 23)

**Files:**
- Modify: `chronicler/ui/texts.py`, `chronicler/ui/world_view.py` (`_update_texts`, `_render`)
- Test: `tests/ui/test_texts.py`, `tests/ui/test_world_view.py`
- Docs: `docs/specs/chronicler-v10.md` §17.3 table (split the last row)

**Interfaces:**
- Produces: `EXPLORE_WAITING = "The Chronicler ponders over your question..."` and `waiting_text(event: dict | None, phase: str, action: str = "") -> str` in `texts.py`. Order: phase `fate` first; then an agent event gives its domain text; then `action == "explore"` gives `EXPLORE_WAITING`; otherwise `DEFAULT_WAITING`.
- Produces: `WorldView._kind() -> str`, the running action's kind (`self._action_kind` when acting, else the last message's `kind`, else `""`); `_render` and `_update_texts` both use it.

- [ ] **Step 1: Write the failing tests.** In `tests/ui/test_texts.py`: `waiting_text({"kind": "chronicler", "call": "explore_route"}, "normal", "explore") == "The Chronicler ponders over your question..."`; `waiting_text(None, "normal", "explore")` the same; `waiting_text({"kind": "agent", "role": "culture"}, "normal", "explore") == "The Chronicler thinks about culture..."`; `waiting_text(None, "normal", "observe") == "The Chronicler thinks about philosophy..."`; `waiting_text({"kind": "agent", "role": "economy"}, "fate", "explore") == "The Chronicler thinks about Fate"`. In `tests/ui/test_world_view.py::test_explore_waiting_text_follows_the_work`: `run_action("explore", fn)` with a worker that waits; emit `{"kind": "chronicler", "call": "recall"}` through `window.runner.emit_progress` and assert `waiting_label.text()` is the explore text; emit `{"kind": "agent", "role": "economy", "mode": "explore"}` and assert `"thinks about economy"`.
- [ ] **Step 2: Run them.** `python -m pytest tests/ui/test_texts.py tests/ui/test_world_view.py -q`. Expected: FAIL (`waiting_text` takes two arguments).
- [ ] **Step 3: Implement** both interfaces. The Genesis view keeps calling `waiting_text(event, "normal")`.
- [ ] **Step 4: Run** `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: Explore shows "The Chronicler ponders over your question..." until a domain agent runs`.

---

### Task 5: Logs under `logs/`, one folder per world (item 21)

**Files:**
- Modify: `chronicler/config.py` (`LOGS_DIR`, `Settings.logs_dir`, `load_settings`), `chronicler/logs.py`, `chronicler/ui/app.py` (`main`, `StartMenu`, `LoadWorld._open`, `show_start`), `chronicler/ui/genesis_view.py` (`_send_premise`), `.gitignore`, `README.md`
- Test: `tests/test_logs.py`, `tests/test_config.py`, `tests/ui/test_app.py`
- Docs: `docs/specs/chronicler-v10.md` §17.1 (the log bullet), `README.md` configuration block

**Interfaces:**
- Produces: `LOGS_DIR = Path(__file__).resolve().parent.parent / "logs"` in `config.py`, like `PROMPTS_DIR`; `Settings.logs_dir: Path = LOGS_DIR`; `[app] logs_dir` in the toml; the environment variable `CHRONICLER_LOG_DIR` overrides both. The old `CHRONICLER_LOG` variable is gone.
- Produces: `log_path(logs_dir: Path, world: str | None = None) -> Path`: `logs_dir/"chronicler.log"` without a world, `logs_dir/<world>/"chronicler.log"` with one.
- Changes: `setup_logging(logs_dir: Path, limits: Limits, world: str | None = None) -> Path`. Calling it again switches the file (it already closes the old handler). If the folder cannot be created or opened (`OSError`), it prints one line to stderr, installs no file handler and returns the path anyway.
- Produces: `MainWindow.select_log(world: str | None) -> Path` (calls `setup_logging` with the window's settings).

- [ ] **Step 1: Write the failing tests.**
  - `tests/test_logs.py`: rewrite the `log_file` fixture around a `logs_dir` (no env variable). `test_log_path_per_world`; `test_switching_world_moves_the_records`: log a line, switch to world `ruruk`, log another; the app log holds only the first, `ruruk/chronicler.log` only the second; `test_unwritable_logs_dir_does_not_raise`: `logs_dir` is a path under an existing file; `setup_logging` returns and `log_call` does not raise. Keep the existing traceback and hook tests on the new signature. `test_gitignore_lists_logs`: `.gitignore` has the line `logs/`.
  - `tests/test_config.py`: `test_logs_dir_default_is_the_project_logs_folder`, `test_logs_dir_from_toml`, `test_logs_dir_env_wins` (env `CHRONICLER_LOG_DIR`).
  - `tests/ui/test_app.py`: update `test_start_menu_shows_log_path` and `test_runner_failure_is_logged` to `Settings(logs_dir=...)`. New `test_loading_a_world_writes_its_log_under_its_id` (the fake session factory runs; afterwards `<logs_dir>/<wid>/chronicler.log` exists) and `test_start_menu_switches_back_to_the_app_log`.
- [ ] **Step 2: Run them.** `python -m pytest tests/test_logs.py tests/test_config.py tests/ui/test_app.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** `main()` calls `setup_logging(settings.logs_dir, settings.limits)`. `LoadWorld._open` calls `w.select_log(wid)` before the session factory; `GenesisView._send_premise` calls `w.select_log(world_id(name))` inside `try/except ValueError` (an invalid name is rejected by the flow); `show_start` calls `select_log(None)`. The start menu label reads `Logs: <logs_dir>`. Add `logs/` to `.gitignore`.
- [ ] **Step 4: Run** `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: logs live in logs/<world>/ and are ignored by git`.

---

### Task 6: Units preference and its use in every call (item 20, part 1)

**Files:**
- Create: `chronicler/prefs.py`, `prompts/Units-SI.md`, `prompts/Units-US.md`
- Modify: `chronicler/config.py` (`Settings.units`, `AppConfig.units`, `world_config`, `load_settings`), `chronicler/prompts.py` (`compose_system`, `required_prompt_names`), `chronicler/call.py:65-68` (`load_system_prompt`), `chronicler/chron.py:63` and `ChronEnv`, `chronicler/tick.py` (`App.env`), `chronicler/genesis.py` (`GenesisFlow.set_units`), `chronicler/session.py` (`WorldSession.set_units`), `tests/conftest.py` (the `prompts` fixture writes the two units files with the markers `UNITS=SI` and `UNITS=US`)
- Test: `tests/test_prefs.py` (new), `tests/test_prompts.py`, `tests/test_call_flow.py`, `tests/test_genesis.py`, `tests/test_session.py`, `tests/test_config.py`
- Docs: `docs/specs/chronicler-v10.md` §17.1 (the preference) and §15 (the units text is the first part of every system prompt)

**Interfaces:**
- Produces: `UNITS = ("SI", "US")`, `prefs_path() -> Path` (`~/.chronicler/preferences.json`, the variable `CHRONICLER_PREFS` overrides), `load_units(path: Path) -> str` (default `"SI"`; a missing, broken or unknown value gives `"SI"`) and `save_units(path: Path, units: str) -> None` (`ValueError` for an unknown value; written through `textio.write_text`) in `chronicler/prefs.py`.
- Produces: `compose_system(prompts_dir: Path, name: str, units: str = "SI") -> str` in `chronicler/prompts.py`: the text of `Units-<units>.md`, a blank line, then the text of the prompt. Both `call.load_system_prompt` and `chron.ask` use it.
- Produces: `Settings.units: str = "SI"` (loaded by `load_settings` from `load_units(prefs_path())`), `AppConfig.units: str = "SI"` (copied by `world_config`), `ChronEnv.units: str`, `WorldSession.set_units(units: str) -> None` (replaces `app.cfg` with `dataclasses.replace(cfg, units=units)`), `GenesisFlow.set_units(units: str) -> None` (sets `self.settings` and `self.env.units`).
- Units texts: **SI** says every real-world measure written from now on uses metres and kilometres, kilograms, litres and degrees Celsius; **US** says feet, yards and miles, pounds and ounces, gallons and degrees Fahrenheit; both say that figures already in the files stay as they are and that units invented by the world keep their canon names.

- [ ] **Step 1: Write the failing tests.** `tests/test_prefs.py`: `test_default_is_si`, `test_round_trip`, `test_broken_file_gives_si`, `test_unknown_value_is_rejected_on_save`. `tests/test_prompts.py::test_compose_system_starts_with_the_units_text`: for `"SI"` and `"US"` the result starts with the matching marker and ends with the prompt body. `tests/test_prompts.py::test_the_real_units_files_exist_and_differ`. `tests/test_call_flow.py`: with `cfg.units = "US"` a captured agent request system text and a Chronicler request system text both contain `UNITS=US`. `tests/test_genesis.py::test_set_units_reaches_the_next_call`. `tests/test_session.py::test_set_units_changes_the_next_agent_call`. `tests/test_config.py::test_settings_read_units_from_prefs` (env `CHRONICLER_PREFS` set to a file holding `US`).
- [ ] **Step 2: Run them.** `python -m pytest tests/test_prefs.py tests/test_prompts.py tests/test_call_flow.py tests/test_genesis.py tests/test_session.py tests/test_config.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the interfaces; `App.env` passes `c.units`; `required_prompt_names()` includes the two units files.
- [ ] **Step 4: Run** `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: a units preference (SI or US) reaches every system prompt`.

---

### Task 7: Menu overlay with Settings (item 20, part 2)

**Files:**
- Create: `chronicler/ui/menu.py`
- Modify: `chronicler/ui/app.py` (`MainWindow`: overlay, `show_menu`, `hide_menu`, `to_main_menu`, `set_units`, `_stop_work`, `closeEvent`), `chronicler/ui/world_view.py`, `chronicler/ui/genesis_view.py` (a menu button in the top right of each), `tests/ui/fake_session.py` (`set_units`), `tests/ui/fake_flow.py` (`set_units`)
- Test: `tests/ui/test_menu.py` (new)
- Docs: `docs/specs/chronicler-v10.md`: new §17.8 "Menu"

**Interfaces:**
- Produces: `MenuOverlay(QFrame)` in `chronicler/ui/menu.py`, a child of the window's stack, hidden by default, covering the stack when shown. Its main page has three buttons with the exact texts `To main menu`, `Settings`, `Exit` (attributes `to_main_button`, `settings_button`, `exit_button`). Its settings page has the label `Metric system`, a combo box `units_combo` with the items `US` and `SI` in that order, and a `Back` button. Escape closes the overlay.
- Produces: `MENU_BUTTON = "☰"` with tooltip `Menu`; `WorldView.menu_button` and `GenesisView.menu_button`, both connected to `window.show_menu`.
- Produces on `MainWindow`: `show_menu()`, `hide_menu()`, `to_main_menu()` (if the runner is busy, ask with `QMessageBox.question` the sentence "The Chronicler is still working. Leaving abandons the current action. Leave anyway?"; on yes `_stop_work()`, then close the session and set it to `None`, `select_log(None)`, show the start menu), `set_units(units: str)` (replaces `self.settings`, calls `save_units(prefs_path(), units)`, then `session.set_units` or the live flow's `set_units`), and `_stop_work()` (the stop-and-join that `closeEvent` does today, now shared). `Exit` calls `window.close()`, which keeps its own busy question.

- [ ] **Step 1: Write the failing tests** in `tests/ui/test_menu.py` (fixtures from `tests/ui/conftest.py`):
  - `test_menu_button_opens_the_overlay_on_the_world_and_genesis_screens`: for `world_view` and for `window.show_genesis()`, clicking `menu_button` makes `window.menu.isVisible()` true and the three button texts equal `["To main menu", "Settings", "Exit"]`.
  - `test_escape_closes_the_overlay`.
  - `test_to_main_menu_closes_the_session`: `fake_session.closed` is true, `window.session is None`, `window.stack.currentWidget() is window.start`, the overlay is hidden.
  - `test_to_main_menu_while_working_asks`: with `QMessageBox.question` patched to No, nothing changes and the session stays open; patched to Yes, `_stop_work` runs and the start menu shows.
  - `test_leaving_genesis_while_it_builds_stops_the_flow`: with `fake_flow` busy, "To main menu" on Yes sets `window.genesis_stop`; the Load list holds no new entry.
  - `test_settings_page_saves_units`: choose `US`; `window.settings.units == "US"`, `load_units(prefs_path()) == "US"` (env `CHRONICLER_PREFS` points into `tmp_path`), `fake_session.units == "US"`. A second case does the same with an open Genesis flow and `fake_flow.units == "US"`.
  - `test_units_combo_starts_on_the_saved_value`.
  - `test_exit_button_closes_the_window` (patch `window.close`).
  - `test_changing_units_while_an_action_runs_does_not_fail`: start `run_action` with a waiting worker, call `window.set_units("US")`, release the worker; no `failed` signal.
- [ ] **Step 2: Run them.** `python -m pytest tests/ui/test_menu.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** No dialog window is used except the existing busy question and the one above. The overlay darkens the screen behind it with a style sheet; it must not change the layout of the screens under it.
- [ ] **Step 4: Run** `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: menu overlay with To main menu, Settings (metric system) and Exit`.

---

### Task 8: Pin the `read_necessary_files` facts (item 24)

**No prompt changes.** The app inserts the necessary files into the conversation, and the tool also stays declared (see "Decisions"), so the prompts that mention it are right. This task keeps the prompts and the tool lists in step.

**Files:**
- Test: `tests/test_prompts.py`, `tests/test_tools.py`

- [ ] **Step 1: Write the tests** (they should pass at once):
  - `test_only_agent_prompts_mention_read_necessary_files`: for every `*.md` in the real `prompts/` folder, the text contains `read_necessary_files` exactly when the file name is one of `role_prompt_name(r)` for the eight roles, `Domain-explore-prompt.md` or `Continuity-preflight-prompt.md`. The units files and every `Chronicler-*` file do not.
  - `test_agent_session_inserts_the_necessary_files_before_the_first_reply` (`tests/test_runner.py` already checks the inserted turn at line 21; add that the `tool_result` text equals `render_minimal(box.read_necessary_files())`).
  - `test_agent_session_offers_read_necessary_files` (`tests/test_tools.py`): `AgentSession(...)._tool_schemas()` names include `read_necessary_files`; `ChronSession(...)._tool_schemas()` (with recall tools) names do not.
- [ ] **Step 2: Run them.** `python -m pytest tests/test_prompts.py tests/test_tools.py tests/test_runner.py -q`. Expected: PASS. If one fails, the prompts and the tool lists disagree: fix the side that is wrong and say which.
- [ ] **Step 3: Commit** `test: pin where read_necessary_files is offered and mentioned`.

---

## Self-review

- **Coverage.** 17 → Task 2; 18 → Task 1; 19 → Task 3; 20 → Tasks 6, 7; 21 → Task 5; 22 → dropped by the user; 23 → Task 4; 24 → Task 8.
- **Types.** `compose_system(prompts_dir, name, units="SI")` is defined once, in Task 6. `setup_logging(logs_dir, limits, world=None)` is used by `main` and `MainWindow.select_log` in Task 5 and by `to_main_menu` in Task 7. `GenesisFlow.set_units` and `WorldSession.set_units` are defined in Task 6 and used in Task 7. `world_rel == ""` is used by `call.py`, `step.py`, `tick.py` and `packet.py` through the changes listed in Task 2.
- **Open risks for the reader.** Worlds in the old layout are not migrated. The Genesis debug file is `.git/chronicler/genesis-debug.json`, outside git, like `messages.jsonl`.
