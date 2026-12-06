# Chronicler as a Python app: design changes to v8

Date: 2026-12-06
Base: `docs/specs/chronicler-v8.md` (unchanged by this document). Section numbers (§) refer to v8.

Items marked **[decided]** were chosen by the project owner. Items marked **[my call]** were filled in by the author of this document and are open to correction.

---

## 1. Intent

v8 describes a coordinator LLM (the Chronicler) that remembers the pipeline, runs git, and spawns sandboxed sub-agents with their own clones of a shared remote. Three changes are wanted:

1. **Step size as input.** The user types a span such as `24y`, `8m` or `1d`.
2. **One computer.** The repository is pulled once; sub-agents work locally one after another; only the Chronicler updates master.
3. **Code over model decisions.** Everything mechanical is done by Python. Models are called only where judgment is needed.

The why: predictable behaviour, lower cost, and a pipeline whose order, limits and git state cannot drift because a model misread a long instruction.

## 2. Goals, non-goals, anti-goals

**Goals**
- A Python application, using the Anthropic SDK, that owns the loop, git, limits, lint, index, inbox, schedule, dossiers, briefs, packets and counters.
- Sub-agents that can read beyond their dossier, with every such read recorded.
- Master written only by the app acting as Chronicler.
- A deterministic span parser and tick splitter.

**Non-goals**
- Changing the world model: entities, canon, technology, inbox, the eight roles, their order, the violation list and the narration rules stay as in v8.
- Running agents in parallel.
- Resuming a crashed prompt mid-way. An unfinished prompt is abandoned and reset, as in §10.2. **[my call]**
- Changing a world after Genesis: `world.yaml` stays immutable.

**Anti-goals**
- A sub-agent able to change master, another domain's files, or the app's files.
- Reads by a sub-agent that leave no trace.
- A design that only works on models accepting a forced tool call.

## 3. Constraints

- One machine, one app process per world repository.
- Python with the official `anthropic` package. The model per role is configuration.
- Sub-agents stay strictly sequential, in v8's fixed order.
- The v8 invariant holds: nothing is told to the user that is not recorded in the repository.

## 4. Approaches considered

**Who drives the pipeline**
| Option | Trade-off |
|---|---|
| LLM Chronicler drives, scripts are tools (v8 plus helpers) | Least to build; order, limits and recovery still depend on a model following a long skill |
| A script holds the plan, an LLM Chronicler asks it for the next instruction | Deterministic order, but keeps an LLM in the loop only to relay instructions |
| **Python app drives and calls the models itself** **[decided]** | Most deterministic; the existing skills become code paths |

**Where a sub-agent works**
| Option | Trade-off |
|---|---|
| A new git worktree per call | Clean, but created and removed every call |
| A full local clone per call | Strongest isolation; slow as the world grows; keeps push/fetch |
| One folder, switching branches | Fewest parts; the Chronicler's files change on disk during a call |
| **One permanent agent worktree, reset before each call** **[decided]** | One-time setup; the Chronicler's folder never changes under it |

**How a sub-agent's changes reach its branch**
| Option | Trade-off |
|---|---|
| No tools: dossier text in, full file text out | One request per call, reading fenced physically; the agent cannot look anything up |
| **Tool loop with file tools** **[decided]** | The agent can read what it needs; more requests per call |

**Extra reads**: capped per call, or **uncapped [decided]**, with every read logged.

**Delivering the minimal files**: forcing a first tool call with `tool_choice`, or **the app inserts the call and its result into the conversation [decided]**. Forcing is rejected by several current models (Fable 5.2/5.1, Opus 5.5, Sonnet 5.5).

## 5. Design

### 5.1 Shape of the app

One Python package, run from a terminal. **[my call: a command-line program with an interactive prompt]**

| Part | Does |
|---|---|
| Driver | Reads user input, routes it, runs Step / Intervention / Explore / Rewind / Genesis as code |
| Git layer | Every git operation. Nothing else runs git. |
| Calendar | Parses spans, does date arithmetic, splits spans into ticks |
| Dossier and brief builder | §10.4 and §8.1 as code, including upstream-event selection |
| Agent runner | One sub-agent call: conversation, tool loop, report validation |
| Tools | `read_necessary_files`, `read_file`, `write_file`, with a policy per role |
| Lint | §10.1 step 3 and the canon caps |
| Bookkeeping | Index, archive sweep, inbox, schedule, counters, texture pool ageing, spawn limits, pass records, packet |
| Chronicler calls | The few model calls made in the Chronicler's name (§5.7) |

The eight system prompts in `prompts/` stay, minus any git instructions. `skills/chronicler-explore.md` and `skills/preflight.md` become code paths plus short prompts.

### 5.2 Span input **[decided: the format; my call: the details]**

- Grammar: one or more of `<n>y`, `<n>m`, `<n>d`, in that order, no spaces: `24y`, `8m`, `1d`, `2y6m`. Case-insensitive.
- If the user's input starts with a span, the app parses it; no model is asked how long the step is. Input that is only a span is a Step and needs no model call to route. A span followed by text is an Intervention with that span and the text as decree. A span of `0d` with text is a zero-time decree (§10.5 step 4).
- Any input containing free text goes through one Chronicler intake call (§5.7). With no span given, that call also chooses the span, as in v8.
- `time_scale_limits` minimum drops from 1 month to 1 day (§5, §13). A span outside the limits is refused with a message; nothing runs.
- `world.yaml` `calendar` gains a machine-readable form: an ordered list of months, each with a name and a number of days. A year is the sum. No leap rule unless the world defines one.
- **Dates [decided]:** every stored date is year-month-day in one fixed numeric form, `Y-MM-DD` (for example `431-06-12`), with month numbers from the calendar list. This covers `state.yaml`, `as_of`, `since`, `until`, `when`, schedule entries, event dates and periods. The lint rejects any other form in those fields. Seasons are labels the calendar maps onto months; they appear only in narrative text and commit subjects. All eight prompts are updated to write full dates.
- Date arithmetic: `y` and `m` keep the day of the month, clamped to the month's length; `d` counts days.
- Tick splitting is code: equal ticks no longer than the tick limit. The limit is 20 years, or 5 years while any conflict entity of type war is active. **[my call: the 5, and the mechanical test for "during war"]**
- A one-day step still runs the whole pipeline once. Agents scale change to the period (§8.4), so most will report a quiet day.

### 5.3 Git model

- Branch name: `master` (v8 says `main`; configurable). **[decided: master]**
- The world repository is separate from the app's code; its path is configuration. **[my call]**
- **Main folder:** the app's checkout, always on master. Only the app writes here.
- **Agent folder:** one permanent second worktree of the same repository, created at setup, outside the main folder. **[decided]**
- **Remote:** fetched and checked at the start of a prompt; master and the `P-NNNN` tag pushed at the end of a state-changing prompt, including a pause. Nothing is pushed between calls. Call branches never leave the machine. **[my call]**
- Refs (§6): `call/<pass>-<n>-<agent>` becomes local only. `P-`, `rewound/P-` and `abandoned/` are unchanged.
- Guard (§10.2 step 1): unchanged in intent. Local master must equal the remote's and the latest live `P-` tag, the tree must be clean, the agent folder must hold no call branch. Otherwise the leftover is tagged `abandoned/<hash>` and reset. Foreign commits still block.
- A lock file in the repository's `.git` folder makes a second app process refuse to start. This settles open decision 7. **[my call]**
- Rewind (§10.7) is unchanged, run by the git layer.

### 5.4 One agent call (replaces §10.1)

1. The app commits its own pending changes to master and notes master's commit.
2. In the agent folder it creates `call/<pass>-<n>-<agent>` at that commit, with a clean tree.
3. It builds the brief and the conversation: the role's system prompt, the brief as the first user message, then an inserted `read_necessary_files` call with its result (§5.5).
4. Tool loop. The agent reads and writes through the tools until it returns its report as its final message. The report is validated against the §8.3 schema; an invalid report gets one request to correct it.
5. The app commits everything in the agent folder to the call branch as one commit. The agent never runs git.
6. The app checks that master has not moved and lints the difference between master and the branch.
7. On a failed lint the agent gets one revision, continuing the same conversation with the errors, on the same branch. If it fails again, only the passing files are merged and the failure is noted.
8. The app files the report: pass record, inbox answers and requests, schedule entries.
9. The app squash-merges the branch into master as one commit with the v8 subject line, rebuilds the index, parks the agent folder on master and deletes the branch.

"Agents commit to a branch; only the Chronicler merges" **[decided]** holds: a sub-agent's only effects are files in the agent folder, which reach master solely through steps 5 to 9.

Explore Detail (§10.6) uses the same call. On failure the app resets local master to the last tag; nothing was pushed. **[my call]**

### 5.5 Tools and policy **[decided: the three tools, uncapped reads; my call: the policy table]**

| Tool | Behaviour |
|---|---|
| `read_necessary_files` | Returns, in one result, the role's minimal set. The app inserts this call and its result at the start of every call. |
| `read_file(path)` | Returns one file the role's policy allows. No limit on the number of calls. |
| `write_file(path, content)` | Writes one whole file inside the role's write area. |

Minimal set for a domain agent: `world.yaml`, `canon/general.md`, its own canon file, its technology files per the §7.4 matrix, the files in `dossier.own` and the paths in `dossier.foreign`. For Continuity: `world.yaml`, `canon/general.md`, `technology/general.yaml`, and the canon and technology files of the domains that changed.

| Role | May read | May write |
|---|---|---|
| Domain agent | Its minimal set, plus any active entity file of any domain | Its own folder, its own technology file |
| Continuity | All canon, all technology, any active entity file, `_archive/` | `canon/`, `technology/general.yaml` |
| No sub-agent | `state.yaml`, `inbox.yaml`, `index.yaml`, `ticks/`, `chronicle/` | Anything else |

- All paths resolve inside the agent folder, so an agent sees its own writes. Paths that escape the world folder are refused.
- A refused read or write returns an error result the agent can react to; nothing is written.
- The file limits of `revision` (3) and `explore` (5) calls are enforced by `write_file`.
- **Revival:** Continuity normally rules from the tombstone in its packet. When it needs the full record it opens the archived file with `read_file`. It never moves the file; the app restores it at the next tick (§7.1).
- A call is stopped after 50 model turns as a runaway guard. This is not a read cap: one turn may hold many reads. **[my call]**

### 5.6 The read log **[decided: reads beyond the minimal set must be visible]**

- Every `read_file` call is recorded in the pass record under its call: path, and class (own, foreign, canon, technology, archive).
- Each tick's record ends with a table: per agent, the number of minimal files and the list of extra reads.
- The same list is part of Continuity's packet, so the audit sees what a claim was based on.
- Entity files an agent read beyond its minimal set become seeds for its next dossier (§10.4 rule 1). The `needs` report field is removed. **[my call]**
- §8.4's first rule changes from "read only…" to "start from the minimal set; read further only when the task needs it; every read is recorded".

### 5.7 What stays with models

| Call | Model role | When |
|---|---|---|
| Domain work | Agents 1–7 | As v8 |
| Audit, preflight | Continuity | As v8 |
| Intake: one structured answer giving the skill; for a decree its kind (instant, timed, permanent), `until`, `about` and, for a zero-time decree, the owners in scope; the span if none was typed | Chronicler | Whenever the input contains free text |
| Compare a report with the open boundaries | Chronicler | After each domain call (§10.3 step 2) |
| Tick digest, era capsule, era change, texture picks | Chronicler | End of each tick |
| Chronicle entry and narrative, era digest | Chronicler | End of a step |
| Recall answer; choice of Explore path and of the owner for Detail | Chronicler | Explore |
| Wording of an Inquiry to the user | Chronicler | At a pause |
| Genesis questions and the world files | Chronicler | Genesis (§5.8) |

This list is closed. **[my call]** Replies to the app's own questions are not interpreted by a model: an Inquiry is answered with `define <text>`, `veto` or `delegate`; a `needs_confirmation` with yes or no; "which decree to replace" by picking from a numbered list.

**Recall and Explore** give the Chronicler model a read-only tool loop over the main folder: `find(name)` (a code lookup of names and aliases in the index, tombstones included) and `read_file` over entity files, canon, technology, `chronicle/`, and `ticks/` when the user asks for it. Recall writes nothing to the repository, so its reads go to a local app log, not a pass record. **[my call]**

The prompts for these Chronicler calls do not exist yet; the builder writes them from §10–11 and `skills/chronicler-explore.md`.

Everything else in §10 is code, including: the order of agents, skipping Arcana, follow-up selection (urgent requests by importance, one per agent, at most 3), spawn limits, upstream-event selection, schedule and inbox movement, the 3-tick rule, archive and revival moves, mechanical findings for the packet, the `facts_used` check, applying the verdict's revisions, commit subjects (taken from the call's most important event), tags and counters.

### 5.8 Genesis (replaces §10.8) **[decided: steps 1–3; my call: the rest]**

1. **Premise.** The user submits the premise of the world as plain text, optionally with one image. The image is passed to the Chronicler model as vision input. The premise may name a known world or describe a completely new imaginary one. **[decided]** For a known world the Chronicler fills the world files from what it knows of that world as of the starting date, within the same caps; what does not fit the caps is left for agents to establish later, not treated as canon. **[my call]**
2. **Questions.** The Chronicler may ask the user up to three questions about the simulation, one at a time, each asked only after the previous answer. It may ask fewer, or none. The app counts them and stops at three.
3. **World files.** The Chronicler then writes, in one structured answer, `world.yaml` (including the machine-readable calendar, magic level, limits and special rules), the canon files with the open boundaries, the technology files and the first `state.yaml`. Whatever the premise and answers leave unsaid, the Chronicler decides. The app validates the result (schema, calendar, canon caps) and allows one correction.
4. **Record.** The premise text, the image and the questions with their answers are stored in the world folder under `genesis/`, so the v8 invariant covers them. **[my call]**
5. **Seeding.** The Chronicler itself writes the starting entity files of every domain folder. **[decided]** This is the exception v8 §3.1 already allows; after Genesis each file belongs to its domain agent and the Chronicler never writes it again. No domain agent is called during Genesis. The app lints the files, then Continuity audits them once; a violation gets one correction by the Chronicler. **[my call: the audit]**
6. The app builds the index, writes chronicle entry 0, pushes and tags `P-0001`. The world is then ready for the first step.

Genesis runs when the world folder does not exist. It cannot be rewound (§10.7).

### 5.9 When a call fails outright **[my call]**

Three cases: the runaway guard stops a call, the report is still invalid after its one correction, or the API fails after the SDK's retries.

1. The call branch is discarded and the call is run once more from scratch.
2. If it fails again, the tick is discarded: local master is reset to the end of the last finished tick.
3. The step ends early there. The chronicle entry and narrative cover the finished ticks, the prompt is pushed and tagged as usual, and the user is told plainly which agent failed and how much of the span was not simulated.
4. If no tick finished, the prompt is abandoned: reset to the last tag, nothing tagged, the user told why.

The same applies to a failed audit call. A tick is never merged with an agent missing.

### 5.10 Limits where v8 and the prompts disagree **[my call]**

v8 wins, and the prompts are corrected to match. All are configuration values.

- Own dossier: §10.4 gathers up to 30 candidates; the 12 that rank highest are delivered (§8.1). §13's "30 own files" is read as the candidate pool.
- World-level canon lines: 40, as the Continuity prompt says. v8 §7.3's 30 was the error. **[decided]**

### 5.11 Changes to v8 by section

| Section | Change |
|---|---|
| §2 | Principle 5 strengthened: the app drives. Principle 7: call branches are local; push happens at the end of a prompt. |
| §3.1 | The Chronicler is the app plus the model calls in §5.7. It is still the only writer of master and of its files. |
| §3.2 | No sandboxes or clones. Sub-agents work through tools in the agent folder. |
| §5 | `calendar` machine-readable; minimum span 1 day; one fixed date form. |
| §6 | `main` → `master`; call branches local only. |
| §8.1 | `base` and `branch` leave the brief: the agent no longer handles git. |
| §8.3 | `needs` removed. |
| §8.4 | Reading and writing rules replaced by §5.5 and §5.6. "One commit on its call branch" is done by the app. |
| §9.1 | The packet gains each call's extra reads. |
| §10.1 | Replaced by §5.4. |
| §10.2 | Guard and routing as §5.3 and §5.2. |
| §10.3 | Span and tick splitting as §5.2. |
| §10.4 | Rule 1 seeds come from the read log instead of `needs`. |
| §12 | Domain agents: foreign and other own entity files become readable on demand. Continuity: unchanged in reach, now through tools. |
| §13 | Minimum span 1 day; runaway guard added. |
| §14 | Rewritten: one machine, Python and the `anthropic` package, an API credential, one remote, the lock file. No sub-agent credentials. |
| §10.8 | Replaced by §5.8. |
| §15 | Decisions 1 (Genesis) and 7 settled. Decisions 2–6, 8 and 9 stand. |

## 6. Left to the builder

- Package layout, configuration format, test strategy.
- The exact report schema and how the final report is requested (structured output or a final tool call), checked against the models chosen.
- Whether the inserted `read_necessary_files` turn is accepted as written by every chosen model. If one rejects an inserted assistant turn, the same content goes into the first user message and is logged identically.
- Prompt caching of the system prompt and the minimal set.
- Retry and timeout handling for API errors.
- The lint's rule list beyond what v8 names.
- Default model per role.
