# Tool counts in logs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The log shows how many times each tool was used in a call, and which tools the model asked for on each `request … turn=N` line.

**Architecture:** `_Session` counts the tool uses it answers; the counts travel in the call entry (`tools`), and `call_lines` prints them. `log_request` gets the turn's tool names.

**Tech Stack:** Python, pytest (git faked).

**Spec:** `docs/superpowers/specs/2026-12-11-tool-counts-in-logs-design.md`; the behavior change edits `docs/specs/chronicler-v10.md` §17.1 (the paragraph on the application log, starting "The application writes one rotating log file per world").

## Global Constraints

- No literal numeric caps outside `chronicler/config.py`; this change adds none.
- Only Serena tools read, search and edit code (`chronicler/`, `tests/`); Read and Edit are for the Markdown files only.
- Log text is ASCII key=value style: counts are `name=N`, turn tools are `tools=a,b`. (Builder's call from the design: `=` instead of `×`, to avoid encoding trouble.)
- Run tests with `python -m pytest tests -q`; focused runs while working, one full run before finishing.
- Commit message ends with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

- A call with no tool use: no `tools:` line, no `tools=` on request lines.
- An entry written before this change (no `tools` key): `call_lines` shows no tools line and does not raise.
- A tool refused as cut off or failing with `ToolError` is still counted.
- A failed call (`_failed_entry`, the `chron.py` entry) keeps the counts made before the failure.
- Several tool uses in one turn are all named, in order, on that turn's line.

---

### Task 1: Log lines and call entry

**Files:**
- Modify: `chronicler/logs.py` (`log_request`, `call_lines`)
- Modify: `chronicler/runner.py` (`_Session.__init__`, `_Session._loop`, `_Session._answer`)
- Modify: `chronicler/record.py` (`CallRecord`, `debug_entry`)
- Modify: `chronicler/call.py` (the two `CallRecord(...)` constructions near `failed_reads=list(box.failed_reads)`, and `_failed_entry`)
- Modify: `chronicler/chron.py` (the `entry` dict in the `finally` block)
- Modify: `docs/specs/chronicler-v10.md` §17.1
- Test: `tests/test_logs.py`, `tests/test_runner.py`, `tests/test_record.py`, `tests/test_call.py`, `tests/test_chron.py`

**Interfaces:**
- Produces: `log_request(label: str, turn: int, usage, tools: list[str] | None = None) -> None`; `_Session.tool_counts: dict[str, int]` (tool name to uses, in order of first use); call-entry key `"tools": dict[str, int]`; `CallRecord.tools: dict[str, int]` (default empty).

- [ ] **Step 1: Write the failing tests**
  - `tests/test_logs.py::test_call_lines_show_tool_counts`: `call_lines({"kind": "agent", "name": "T1", "role": "x", "tools": {"read_files": 3, "write_files": 1}})` contains the text `"  tools: read_files=3; write_files=1"` at `logging.INFO`.
  - `tests/test_logs.py::test_call_lines_without_tools_show_no_tools_line`: entries with no `tools` key and with `"tools": {}` give no text containing `"tools"`.
  - `tests/test_logs.py::test_log_request_names_the_tools_of_the_turn` (caplog, as the neighbouring log tests capture): with `tools=["read_files", "write_files"]` the message ends with `tools=read_files,write_files`; with `tools=None` and with `[]` the message has no `tools=`.
  - `tests/test_runner.py::test_session_counts_tools_and_logs_them_per_turn`: a fake-model session (use the fakes of that file) whose first turn asks for `read_files` twice and whose second turn asks for `write_files`, then answers in text. Assert `session.tool_counts == {"read_files": 2, "write_files": 1}` and the two request log lines carry `tools=read_files,read_files` and `tools=write_files`, the final text turn none. Add a second test where one tool use raises `ToolError`: it is still counted.
  - `tests/test_record.py::test_debug_entry_carries_tools`: `CallRecord(..., tools={"read_files": 2})` gives `debug_entry(rec)["tools"] == {"read_files": 2}`; a record built without `tools` gives `{}`.
  - `tests/test_call.py`: extend the existing entry tests (`test_call_entry_has_dossier_and_failed_reads`, `test_failed_call_entry_keeps_failed_reads`) or add siblings so that a finished and a failed agent call entry have `e["tools"]` equal to the counts the fake session made.
  - `tests/test_chron.py`: a Chronicler call entry has `"tools"` equal to the session's counts.

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest tests/test_logs.py tests/test_runner.py tests/test_record.py tests/test_call.py tests/test_chron.py -q`
Expected: the new tests FAIL (missing `tools`, `tool_counts`, parameter), the old ones pass.

- [ ] **Step 3: Implement**
  - `log_request(label, turn, usage, tools=None)` in `chronicler/logs.py`: append ` tools=<names joined by ",">` to the existing message only when `tools` is non-empty.
  - `_Session.__init__` in `chronicler/runner.py`: `self.tool_counts: dict[str, int] = {}`. In `_loop`, collect `[b.name for b in uses]` and pass it to `log_request`; count each use in `_answer` (before the cut-off check, so refused and failing tools count too).
  - `CallRecord.tools: dict[str, int] = field(default_factory=dict)` and `"tools": dict(rec.tools)` in `debug_entry`.
  - `chronicler/call.py`: both `CallRecord(...)` constructions pass `tools=dict(session.tool_counts)`; `_failed_entry` adds `"tools": dict(session.tool_counts) if session is not None else {}`.
  - `chronicler/chron.py`: the `entry` dict gets `"tools": dict(session.tool_counts)`.
  - `call_lines` in `chronicler/logs.py`: when `entry.get("tools")` is non-empty, add `(logging.INFO, "  tools: " + "; ".join(f"{n}={c}" ...))` as the first indented line, before the `dossier` line. Update the docstring of `call_lines` to mention it.

- [ ] **Step 4: Run the focused tests to verify they pass**

Run: `python -m pytest tests/test_logs.py tests/test_runner.py tests/test_record.py tests/test_call.py tests/test_chron.py tests/ui/test_debug_view.py -q`
Expected: all PASS.

- [ ] **Step 5: Edit the spec**

In `docs/specs/chronicler-v10.md` §17.1 (use Read to view and Edit to change): after the sentence about the call line ("…the details after the reason…"), say that the first indented line lists the tools the call used with their counts (`tools: read_files=3; write_files=1`, left out when none), and that each `request` line of a turn that asked for tools ends with `tools=<names>` in the order asked. Check §17.6 (Debug view) for a list of what the view shows and add the tools line if it enumerates the lines.

- [ ] **Step 6: Run the full suite, then commit**

Run: `python -m pytest tests -q`
Expected: all PASS (about 5 minutes).

```bash
git add chronicler tests docs/specs/chronicler-v10.md docs/superpowers/specs/2026-12-11-tool-counts-in-logs-design.md docs/superpowers/plans/2026-12-11-tool-counts-in-logs.md
git commit -m "Log tool counts per call and tool names per request"
```
End the commit message with the Co-Authored-By line from Global Constraints. `tests/test_genesis_view.py` has an unrelated uncommitted change; do not add it.
