# First-Run Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix every BUG and REQ item from the first run of the app (items 2-12, 15, 16 of `docs/problems.txt`, "In-app test" list).

**Architecture:** Mostly UI changes in `chronicler/ui/` (layout, widgets, texts), plus three small core changes: the world sheet and `world.yaml` lose `style` and `time_scale_limits` and `tone` becomes an enum; the span bounds move into `Limits`; logging and a Windows console fix are added. The cause of every bug was found in the code and is named in its task. Each task starts with a failing test.

**Tech Stack:** Python 3.11+, PySide6, pytest, pytest-qt (offscreen), stdlib `logging`.

**Spec:** `docs/specs/chronicler-v10.md` (§5 world fields, §6 layout, §10.8 Genesis, §17 desktop app). The spec is the source of truth, so every task that changes behavior edits the spec section it touches in the same commit.

**Not in this plan:** items 1, 13 and 14 (labelled IMPROVE). Item 1 would change `calendar_text` in `chronicler/ui/genesis_view.py`, which task 7 also edits, so do it later.

## Review Focus

- A span typed far above the maximum (for example 99,999,999 years) must give "The time span is too long" and must not hang, crash or overflow in the calendar arithmetic. (task 4)
- Clicking years, then months, then outside, with nothing typed, must leave all fields empty. A click from years straight onto months must still reach months. (task 5)
- A world that was already built without `inbox.yaml` (the user's `ruruk`) must open and run a step. (task 1)
- A failed Genesis confirm or a failed open must put Confirm/Deny back, and a failed "things to change" call must keep the typed text and the Send button. (task 6)
- A very long prolog, a very long question and a very long chronicle message must scroll, with the Next actions row, Debug button and Confirm/Deny staying visible at a small window size. (tasks 6, 7)

## File Structure

- `chronicler/textio.py`, `chronicler/inbox.py`: missing `inbox.yaml` reads as empty (task 1).
- `chronicler/genesis.py`: `_build` writes an empty `inbox.yaml` (task 1).
- `chronicler/logs.py` (new): sets up the log file and the exception hooks (task 2).
- `chronicler/gitops.py`: `_git` hides the console window on Windows (task 3).
- `chronicler/world.py`, `chronicler/genesis.py`, `prompts/*`: tone enum; no `style`; no `time_scale_limits` (task 4).
- `chronicler/config.py`, `chronicler/actions.py`: fixed span bounds (task 4).
- `chronicler/ui/actions_view.py`: `SpanInput` fix, one row of four action buttons (tasks 5, 7).
- `chronicler/ui/genesis_view.py`, `chronicler/ui/texts.py`: sheet page layout, waiting text (task 6).
- `chronicler/ui/world_view.py`: message scroll area, fixed bottom area, bug button (task 7).

Order: 1, 2, 3 are independent and small. Do 4 before 5 (5 uses the new `span_edit_max`). 6 and 7 are independent of each other.

---

### Task 1: A missing inbox.yaml no longer breaks a world (item 16)

**Cause:** Genesis writes no `inbox.yaml` (it is not in `WORLD_PATHS`, and `_build` never writes it). `load_inbox` calls `read_text`, which raises `FileNotFoundError`. The path in the message, `...\worlds\ruruk\worlds\ruruk\inbox.yaml`, is correct: repo folder, then the in-repo `worlds/<id>` folder (spec §6). Only the missing file is wrong. `tests/conftest.py` writes the file by hand, so the tests never saw it.

**Files:**
- Modify: `chronicler/inbox.py` (`load_inbox`), `chronicler/genesis.py` (`_build`)
- Test: `tests/test_inbox.py`, `tests/test_genesis.py`

**Interfaces:**
- Produces: `load_inbox(world: Path) -> Inbox` returns an empty `Inbox` when `inbox.yaml` does not exist.

- [ ] **Step 1: Write the failing tests.** In `tests/test_inbox.py`, `test_load_inbox_missing_file_is_empty`: `load_inbox(tmp_path)` has `items == []`. In `tests/test_genesis.py`, `test_genesis_writes_empty_inbox`: after a full confirm with the existing fake client, `<world>/inbox.yaml` exists and `load_inbox(world).items == []`. Also `test_world_without_inbox_opens_and_steps`: delete `inbox.yaml` from a built test world and run the same observe the existing tick tests use; it must not raise.
- [ ] **Step 2: Run them.** `python -m pytest tests/test_inbox.py tests/test_genesis.py -q`. Expected: the three new tests fail with `FileNotFoundError` or a missing file.
- [ ] **Step 3: Implement.** In `load_inbox`, return an empty `Inbox` when the file is not there (the world is already built, so `ruruk` is repaired). In `GenesisFlow._build`, write `inbox.yaml` containing an empty list, next to the `world_notes.md` write, so the first commit has the file the spec's layout (§6) lists. Do not add the file to `WORLD_PATHS`: the Chronicler model never writes it.
- [ ] **Step 4: Run the tests.** Same command. Expected: PASS. Then `python -m pytest tests -q`; nothing else breaks.
- [ ] **Step 5: Commit** `fix: a world without inbox.yaml opens; Genesis writes an empty one`.

---

### Task 2: Log file (item 7)

**Cause:** The app has no logging. The only file is `app.log` inside `.git/chronicler/`, which holds Recall reads, and the UI shows a failure as one line with no traceback. The user needs one known place.

**Decision (change it if wrong):** one rotating file, `~/.chronicler/logs/chronicler.log`, next to `~/.chronicler/chronicler.toml`. It records: start and exit, the log path, every exception with its traceback (including those on the worker thread and uncaught ones), every model call outcome (kind, role, seconds, tokens, failure reason) and every failed git command. It never records prompt or model text (spec §17.6 says debug entries never hold model output).

**Files:**
- Create: `chronicler/logs.py`
- Modify: `chronicler/config.py` (`Limits`: `log_bytes: int = 1_000_000`, `log_backups: int = 3`), `chronicler/ui/app.py` (`main`, start menu), `chronicler/ui/runner.py` (`Runner.start`), `chronicler/gitops.py` (`_git` failure), `chronicler/chron.py` or `chronicler/runner.py` (call outcomes; pick the one place every model call passes through)
- Test: `tests/test_logs.py`, `tests/ui/test_app.py`, `tests/ui/test_app.py` for the runner
- Docs: `docs/specs/chronicler-v10.md` §6 (files outside the repository) and §17.1

**Interfaces:**
- Produces: `log_path() -> Path` (the default file; `CHRONICLER_LOG` overrides it for tests), `setup_logging(limits: Limits) -> Path` (installs a `RotatingFileHandler` on the logger `"chronicler"`, `sys.excepthook` and `threading.excepthook`, and returns the path).
- Consumes: `Limits.log_bytes`, `Limits.log_backups`.

- [ ] **Step 1: Write the failing tests.** `test_setup_logging_creates_file_and_logs_start`: with `CHRONICLER_LOG` set to a temp path, after `setup_logging(Limits())` the file exists and holds a start line. `test_uncaught_exception_is_logged_with_traceback`: raise through the installed `sys.excepthook` and read the traceback from the file. `test_runner_failure_is_logged`: a `Runner` whose function raises `ValueError("boom")` writes `boom` and a traceback to the log, and still emits `failed("boom")`. `test_git_failure_is_logged`: a failing `gitops._git` writes the command and stderr. `test_log_has_no_model_text`: a fake model call with a marker string in its answer leaves the marker out of the file. `test_start_menu_shows_log_path`: the start menu has a label containing the path.
- [ ] **Step 2: Run them.** Expected: FAIL (`chronicler.logs` does not exist).
- [ ] **Step 3: Implement `setup_logging` and `log_path`** in `chronicler/logs.py` with stdlib `logging`; the sizes come from `Limits`. Call it first in `main()`.
- [ ] **Step 4: Wire the log lines.** `Runner.start`'s `except Exception` calls `logger.exception` before it emits `failed`. `_git` logs a non-zero exit before it raises `GitError`. Log one line per model call at the single place the call log entry is appended.
- [ ] **Step 5: Show where the log is.** The start menu gets a small selectable label "Log: <path>". The failure line shown in the world and Genesis views stays as it is.
- [ ] **Step 6: Run the tests.** `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 7: Commit** `feat: write a rotating log file with tracebacks and call outcomes`.

---

### Task 3: No flashing console windows (item 8, windows part)

**Cause (to confirm in step 2):** `gitops._git` calls `subprocess.run` with no `creationflags`. When the app runs windowless (the `chronicler` gui-script, or `pythonw`), Windows opens and closes a console window for every `git` call. Genesis and every step run dozens of calls in a burst. This is the only place the app starts a process (`gitops.py` is the only module that runs git).

**Files:**
- Modify: `chronicler/gitops.py` (`_git`)
- Test: `tests/test_gitops.py`

**Interfaces:**
- Produces: on `sys.platform == "win32"`, `_git` passes `creationflags=subprocess.CREATE_NO_WINDOW`; on other platforms it passes none.

- [ ] **Step 1: Write the failing test.** `test_git_runs_without_a_console_window_on_windows`: monkeypatch `sys.platform` to `win32` and `subprocess.run` to a recorder; after a `_git` call, `creationflags` equals `subprocess.CREATE_NO_WINDOW` (patch the constant when the test runs elsewhere). `test_git_has_no_creationflags_elsewhere`: with `sys.platform == "linux"`, the keyword is absent.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** the platform check in `_git`.
- [ ] **Step 4: Run the tests.** `python -m pytest tests/test_gitops.py -q`. Expected: PASS.
- [ ] **Step 5: Manual check on Windows** (the one thing tests cannot show): start `chronicler`, create a world, confirm, run an Observe. No window may flash. If one still does, find the process in the log from task 2 and report it before going on; the cause is then something other than git.
- [ ] **Step 6: Commit** `fix: hide the console window of git on Windows`.

---

### Task 4: Tone enum; no style; fixed span bounds (items 5 and 12)

**Files:**
- Modify: `chronicler/world.py` (`SHEET_SCHEMA`, `_WORLD_FIELDS`, `check_sheet`, `validate_world_yaml`; delete `_span_days` when nothing uses it), `chronicler/genesis.py` (nothing to change if the schema carries the enum; check imports), `chronicler/config.py` (`Limits`: `span_min_days: int = 1`, `span_max_years: int = 1000000`, and raise `span_edit_max` to `99999999`), `chronicler/actions.py` (`_scale`, `check_span`, `choose_span`), `prompts/Chronicler-genesis_turn-prompt.md`, `prompts/Chronicler-genesis_world-prompt.md`, `prompts/Chronicler-genesis_fix-prompt.md`, `prompts/Chronicler-recall-prompt.md`, `prompts/Chronicler-span-prompt.md`, `tests/test_prompts.py`
- Test: `tests/test_genesis.py`, `tests/test_tick.py`, `tests/test_actions.py`, `tests/conftest.py`
- Docs: `docs/specs/chronicler-v10.md` lines 117, 122, 605, 607, 730, 734 and §17.3 (line 984)

**Interfaces:**
- Produces: `TONES = ("all-round", "epic", "academic", "intrigue", "other")` in `chronicler/world.py`; `SHEET_SCHEMA["tone"]` is a string enum of `TONES`. `check_span(app, span) -> str | None` returns `"Choose a span longer than zero."` for zero and `"The time span is too long"` above the maximum, and `None` otherwise. `Limits.span_min_days`, `Limits.span_max_years`.
- Consumes: `within_limits(cal, start, span, min_span, max_span)` from `chronicler/calendar.py`, with `Span(0, 0, limits.span_min_days)` and `Span(limits.span_max_years, 0, 0)` built in `_scale`.

- [ ] **Step 1: Write the failing tests.**
  - `test_sheet_tone_must_be_one_of_the_enum`: `check_sheet` accepts each of the five values and returns an error naming `tone` for `"grim"`.
  - `test_world_yaml_has_no_style_and_no_time_scale_limits`: `validate_world_yaml` passes for a mapping without them and the missing-field list no longer names them. Remove or rewrite the existing tests that expect `style` and `time_scale_limits` (`tests/test_genesis.py` lines about 279-284, `tests/test_tick.py::test_missing_time_scale_limits_is_a_step_error`, and `style`/`time_scale_limits` in `tests/conftest.py` and `tests/test_genesis.py` fixtures).
  - `test_check_span_too_long`: a world whose start date is in the test calendar, `check_span(app, Span(1000001, 0, 0))` returns exactly `"The time span is too long"`; `Span(1000000, 0, 0)` returns `None`; `Span(0, 0, 0)` still returns the zero message.
  - `test_check_span_huge_value_is_fast_and_refused`: `Span(99999999, 0, 0)` returns the too-long message in under one second.
  - `test_choose_span_clamps_to_the_fixed_bounds`: a model answer above 1000000 years is clamped to `Span(1000000, 0, 0)`.
  - `test_span_prompt_payload_has_no_limits`: the `span` call payload no longer holds a `limits` key.
  - Prompt pin tests in `tests/test_prompts.py`: update the pinned text of the five prompts in the same step.
- [ ] **Step 2: Run them.** `python -m pytest tests/test_genesis.py tests/test_actions.py tests/test_tick.py tests/test_prompts.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement the sheet and world changes.** In `chronicler/world.py`, define `TONES` and use it in the schema and in `check_sheet`; take `style` and `time_scale_limits` out of `_WORLD_FIELDS` and out of `validate_world_yaml`.
- [ ] **Step 4: Implement the span bounds.** `_scale` in `chronicler/actions.py` stops reading `time_scale_limits` and builds the two bounds from `Limits`. Check that `cal.add` and `days_between` stay cheap for 99,999,999 years (the test in step 1 decides; if it is slow, compare the years first and skip the calendar for a span far above the maximum). `choose_span` drops `limits` from its payload and keeps the clamp.
- [ ] **Step 5: Edit the prompts.** `genesis_turn`: tone is one of the five values, `all-round` when the user says nothing, `other` when none fits, and the sheet has no style. `genesis_world`: remove the `style` and `time_scale_limits` fields and their bullets (lines 24-29). `genesis_fix`: remove them from the "must equal the sheet" list only if named there. `recall`: "Use the `tone` ..." without `style`. `span`: remove the `time_scale_limits` mention (line 9) and say the span is at least one day.
- [ ] **Step 6: Edit the spec** at the lines above: `tone` is the enum, no `style`, no `time_scale_limits`, the span is 1 day to 1,000,000 years, the error on Proceed is "The time span is too long".
- [ ] **Step 7: Run all tests.** `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 8: Commit** `feat: tone is an enum; style and time_scale_limits leave the world; span limit is fixed`.

---

### Task 5: Span picker leaves no stray zeros (item 15)

**Cause:** `SpanInput._years_clicked` and `_months_clicked` write "0" into the field when it is clicked and nothing ever takes it back. `_touched` is never cleared on focus loss, and `_span_back` does not call `reset()`, so a leftover "0" survives Back and a new Observe.

**Files:**
- Modify: `chronicler/ui/actions_view.py` (`SpanInput`, `NextActions._span_back`, `NextActions.show_menu`)
- Test: `tests/ui/test_actions_view.py`
- Docs: `docs/specs/chronicler-v10.md` §17.3 (lines about 979-982)

**Interfaces:**
- Produces: `SpanInput.span() -> Span | None` returns `None` exactly when all three fields are empty (the `_touched` flag goes away). Each of the three edits remembers whether its "0" was put there by the app (a placeholder zero) or typed by the user.
- Consumes: `QApplication.focusChanged`.

- [ ] **Step 1: Write the failing tests** (use `qtbot`, show the widget, set focus with real focus calls):
  - `test_untouched_zero_is_removed_when_focus_leaves`: click years (it shows "0", months appears), focus a widget outside the `SpanInput`; years is empty, months and days are hidden again, `span()` is `None`, and the Proceed text is "Let the Chronicler decide".
  - `test_zero_stays_while_focus_moves_between_the_fields`: click years, then months, then days: no field is cleared and months and days are reachable.
  - `test_typed_zero_is_kept`: type `0` in years yourself, then leave the widget; years still reads "0".
  - `test_months_without_years_is_a_valid_span`: years left as the placeholder zero, months typed as 3, focus leaves; `span() == Span(0, 3, 0)` and the years field is empty.
  - `test_back_clears_the_span_input`: open Observe, click years, press Back, open Observe again; every field is empty and months and days are hidden. Same for the Intervene path (Back from the span page to the description).
- [ ] **Step 2: Run them.** `python -m pytest tests/ui/test_actions_view.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** Mark the app's zero (flag cleared by `textEdited`, so only a user edit clears it). `SpanInput` listens to `QApplication.focusChanged`; when the new focus widget is not inside the `SpanInput`, clear every field that still holds its placeholder zero, and if all three fields are then empty hide months and days. A click from years onto months must never hide months, so do nothing while focus stays inside the widget. Remove `_touched` and base `span()` and `proceed_text()` on empty fields. Call `span_input.reset()` in `_span_back` and in `show_menu`.
- [ ] **Step 4: Edit the spec** (§17.3, Observe): a zero put in a field by a click is removed again when the user leaves the span fields without typing.
- [ ] **Step 5: Run the tests.** `python -m pytest tests/ui -q`. Expected: PASS (the old tests that expected `_touched` change with the code).
- [ ] **Step 6: Commit** `fix: the span picker takes back a zero the user did not type`.

---

### Task 6: Genesis sheet page and waiting text (items 2, 3, 4, 6, 8 text)

**Files:**
- Modify: `chronicler/ui/genesis_view.py` (`_build_sheet`, `_set_changes_visible`, `_fail`, `_build_question`, `_build_thinking`, `__init__` to follow `runner.progress`), `chronicler/ui/texts.py`
- Test: `tests/ui/test_genesis_view.py`, `tests/ui/test_texts.py`
- Docs: `docs/specs/chronicler-v10.md` §17.2

**Interfaces:**
- Produces: on the sheet page, `sheet_scroll` (a `QScrollArea` holding the form), then the changes block (`changes_label`, `changes_edit`, `changes_send`), then one row holding `confirm_button` and `deny_button` side by side. `GenesisView._set_changes_visible(visible)` shows the changes block and hides the Confirm/Deny row, and the reverse. `thinking_label` text comes from `texts.waiting_text(event, "normal")`. `THINKING` is deleted.
- Consumes: `texts.waiting_text(event: dict | None, phase: str) -> str` and `Runner.progress`.

- [ ] **Step 1: Write the failing tests.**
  - `test_confirm_and_deny_share_one_row`: both buttons have the same parent layout and the same `y` when shown (item 2).
  - `test_changes_block_is_below_the_sheet`: the `y` of `changes_edit` is greater than that of the prolog label (item 3).
  - `test_deny_hides_confirm_and_deny`: after `deny_button.click()`, both buttons are hidden and `changes_edit` is visible (item 4).
  - `test_new_sheet_restores_the_buttons`: after a denied sheet is replaced by a new one (`_fill_sheet`), Confirm and Deny are visible, the changes block is hidden and `changes_edit` is empty.
  - `test_failed_changes_call_keeps_text_and_send`: `deny`, type text, `Send`, then `failed("x")`: the page is the sheet, the text is still in `changes_edit`, `changes_send` is enabled, Confirm and Deny stay hidden, the error shows.
  - `test_failed_confirm_shows_the_buttons`: `confirm` fails, so the sheet page shows with Confirm and Deny visible and the error text; the same when only opening the world failed (`_built` set).
  - `test_long_prolog_scrolls`: a prolog of 200 lines in a small window gives `sheet_scroll.verticalScrollBar().maximum() > 0`, and Confirm and Deny stay inside the view (item 6). Same for a long question: the question page's label sits in a scroll area.
  - `test_waiting_text_replaces_thinking`: after Send, `thinking_label.text()` is `texts.waiting_text(None, "normal")`; a `progress` event `{"kind": "agent", "role": "continuity"}` changes it to the continuity text; `"Thinking..."` appears nowhere.
- [ ] **Step 2: Run them.** `python -m pytest tests/ui/test_genesis_view.py tests/ui/test_texts.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement the page.** Order on the sheet page: scroll area (stretch 1), changes block, Confirm/Deny row. The form moves into the scroll area; the buttons are never inside it. In `_fail`, after `_show(page)`, call `_set_changes_visible(bool(changes text))` for the sheet page so both cases above hold. Put the question label in a scroll area.
- [ ] **Step 4: Implement the waiting text.** The thinking page shows a label with `texts.waiting_text(None, "normal")` when it opens, and `GenesisView` updates it from `runner.progress` events while `_waiting` is true (the world view does the same with `_event`). No dialog, no message box and no new window anywhere in this flow.
- [ ] **Step 5: Edit the spec** (§17.2): sheet order, buttons side by side, Deny hides them, the waiting text.
- [ ] **Step 6: Run the tests.** `python -m pytest tests/ui -q`. Expected: PASS.
- [ ] **Step 7: Commit** `fix: Genesis sheet layout, scrolling and waiting text`.

---

### Task 7: World screen layout, action buttons and bug button (items 9, 10, 11)

**Cause of item 9:** `WorldView` puts the header, message, waiting label, status, notice, `NextActions` and Debug button into one `QScrollArea`. A long message makes the whole column scroll and pushes Next actions out of sight.

**Files:**
- Modify: `chronicler/ui/world_view.py` (`WorldView.__init__`, `_render`), `chronicler/ui/actions_view.py` (`NextActions` menu page, `show_menu`, `refresh`)
- Test: `tests/ui/test_world_view.py`, `tests/ui/test_actions_view.py`, `tests/ui/test_debug_view.py`
- Docs: `docs/specs/chronicler-v10.md` §17.3 (the `a) Observe ...` block, around line 970) and §17.6 (Debug button)

**Interfaces:**
- Produces: the right column of `WorldView` is a vertical layout of: `header_label`, a `message_scroll` (`QScrollArea`, stretch 1, holding only `message_view`), `waiting_label`, `status`, `notice_label`, a row with `debug_button` right-aligned, and `actions` last. `NextActions` has `observe_button`, `intervene_button`, `explore_button`, `undo_button` (`QPushButton`, labels `Observe`, `Intervene`, `Explore`, `Undo`, no letter prefix) in one `QHBoxLayout`; the `radios` group and the `*_radio` names go away. `debug_button` is a `QToolButton` (or `QPushButton`) of fixed square size, the tooltip "Debug", and a bug pictogram (the character U+1F41E, or a drawn icon if Verdana lacks it; check how it renders on Windows before settling).
- Consumes: the existing `_debug_clicked`, `NextActions.refresh`.

- [ ] **Step 1: Write the failing tests.**
  - `test_next_actions_stay_visible_with_a_long_message`: a message of 500 paragraphs, window resized to 600x400 and shown: the geometry of `actions` lies inside the view's rectangle and `message_scroll.verticalScrollBar().maximum() > 0`.
  - `test_page_does_not_scroll_as_a_whole`: no scroll area contains `actions`, `status` or `debug_button`.
  - `test_action_buttons_are_one_row_of_four`: the four buttons have the same `y`, ascending `x`, and the texts `Observe`, `Intervene`, `Explore`, `Undo` with no `a)`.
  - `test_buttons_disabled_as_before`: while a step is paused, Observe and Intervene are disabled; Undo is enabled only when `can_undo`.
  - `test_debug_button_is_a_small_square_in_the_bottom_right`: width equals height and is below a limit read from `Limits`-free geometry (at most 40 px), its right edge is within a few px of the right edge of the column, and its `y` is smaller than the `y` of the four buttons.
  - `test_debug_button_still_opens_the_dialog_and_hides_without_a_response`: the old behavior in `tests/ui/test_world_view.py` and `test_debug_view.py`, now through the new button.
  - `test_new_content_scrolls_to_the_pending_block`: when a question or choice block is asked, the scroll area scrolls to show it.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement the layout.** The message area scrolls alone and keeps its stretch; everything below it has a fixed height. Keep the pending question and choice block inside the message flow (they belong to the message) and scroll to them when asked. If that is not enough in the manual check, move `pending` into the fixed area in a follow-up; that choice affects `MessageView.pending` and the tests that read it.
- [ ] **Step 4: Implement the buttons.** Replace the four radios and the exclusive group with four push buttons in one row; `show_menu` no longer clears checked states. Wire the same slots (`_open_span("observe")`, `_open_intervene`, `_open_explore`, `_undo`). Update every test that reads `observe_radio` and the other names.
- [ ] **Step 5: Edit the spec:** §17.3 shows four buttons in a row with no letters; §17.6 says the Debug button is a small square with a bug icon in the bottom right corner above the action row.
- [ ] **Step 6: Run the tests.** `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 7: Manual check** at a small window size on Windows: the bug icon renders, a long chronicle scrolls inside its own area, and the action row stays in view.
- [ ] **Step 8: Commit** `feat: fixed bottom area, one row of action buttons, bug button`.

---

## Self-Review

- **Coverage:** 2, 3, 4, 6 and the text of 8 in task 6; 5 and 12 in task 4; 7 in task 2; the windows of 8 in task 3; 9, 10, 11 in task 7; 15 in task 5; 16 in task 1. Items 1, 13 and 14 are left out on purpose (IMPROVE).
- **Assumptions to confirm with the user:** (a) the log location and content in task 2; (b) item 3 reads "under description" as "under the sheet fields" because the sheet page has no field called description; (c) the cause in task 3 is likely, not proven, and step 5 there is the check; (d) for item 9 the pending question or choice block stays inside the scrolling message.
- **Names:** `span_edit_max`, `span_min_days`, `span_max_years`, `TONES`, `observe_button` and the other three, `debug_button`, `message_scroll`, `sheet_scroll` are used the same way in every task.
