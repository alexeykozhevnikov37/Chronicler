# Creativity overhaul: design

Status: draft for the user's approval. Source: the brainstorm of 2026-12-08.

## Intent

The worlds the Chronicler produces are bland. A world created from a short description contains only the facts the user stated, and the agents report what happened without making the world feel inhabited. The causes are in the prompts themselves: Genesis prompts reward plainness ("write only what you are sure of", "a plain default beats an elaborate invention", "do not invent history"), and the domain prompts frame the work as keeping a record.

The user wants:

1. New custom worlds that Genesis fills in beyond the user's words, without contradicting them.
2. Creative agents that are incentivised to build an immersive world.

## Goals

- A custom world starts vivid and detailed. The user's words stay binding canon; what Genesis adds is shown to the user for review before anything is saved.
- A known world starts with extensive canon drawn from what is established about it at the start date.
- Domain agents and the Chronicler's creative calls produce specific, textured, distinctive material.
- Calm and disaster are equally acceptable results of a tick. Neither is chosen to fill space or avoided to keep quiet.
- Agents are better informed (a larger dossier) and their work is visible (logs).

## Non-goals

- No creative rewrite of the 9 factual prompts: `end_of_tick`, `explore_route`, `genesis_fix`, `inquiry_block`, `intake`, `recall`, `span`, `Continuity-audit`, `Continuity-preflight`. Six of them (`end_of_tick`, `explore_route`, `inquiry_block`, `intake`, `recall`, `span`) are not touched. `Continuity-audit` and `Continuity-preflight` get the tool-name edits, the 400-character canon wording, and the behavior edits for `source: imagined` and the boundary check (Task 3). `genesis_fix` changes only as far as the new sheet fields require.
- No new automated tests of prompt quality or LLM calls. The user checks results by hand. Existing tests that pin what this change alters are updated: `tests/test_prompts.py` (prompt caps against `Limits`, so the 400-character canon line and the tool names), `tests/test_config.py` (`dossier_own`), `tests/test_genesis.py` (the `TONES` list), and the tests of tools, the runner, lint, logs and the Debug view. A prompt still never states a number that `Limits` does not hold.
- No migration of existing worlds. The app is in development and its worlds are test worlds.
- No ceiling on the number of entity files, and no counting mechanism for archiving.
- Detail below the level of a custom, craft, local dispute, festival or rumour (for example dialect words) is not wanted.

## Anti-goals (failure even if it technically works)

- Genesis inventions that contradict what the user said.
- Imagined details that answer an open boundary (`TRIPWIRE`).
- Drama invented in every tick, or the same trick repeated tick after tick.
- Traits that anchor an entity for centuries after their cause ended.
- Narration that presents coloring as established fact.
- Stock fantasy names and purple prose.

## Constraints

From `CLAUDE.md` and the spec, all still binding:

- Every numeric limit lives in `chronicler/config.py` (`Limits`).
- Only `gitops.py` runs git. Paths are POSIX. Dates are `Y-MM-DD`.
- A change of behavior edits the spec section it touches in the same commit.
- Code does what code can; an agent is called only for judgment.
- Canon is written by Continuity, except at Genesis, where the Chronicler model writes it.
- The creative prompts are rewritten with the same shared wording in each file (duplicated, not injected). The implementer must make the edits consistent across them.

## Approaches considered

This was not put to the user as a choice. The user asked for the doc directly, so the organisation below is the author's call.

- **A. One large change.** Everything lands together. Rejected: the prompt work depends on code that does not exist yet (`traits`, tone, the new tools), and one change is hard to check by hand.
- **B. Tasks by layer (chosen).** Plumbing first, then tone, then the three prompt tasks. Each task is reviewable alone, and the prompts can name the real fields and tools.
- **C. Tasks by agent.** Each agent's prompt and its code together. Rejected: the shared pieces (traits, tools, tone, Imagined details) would be done several times.

## Tasks and order

1. **Plumbing** (first; the rest depend on it).
2. **Tone.** Depends on 1 only for the chronicle input.
3. **Genesis overhaul.** Depends on 1 and 2.
4. **Domain agents' prompts.** Depends on 1.
5. **Chronicler's creative prompts.** Depends on 1 and 2.

Tasks 3, 4 and 5 are independent of each other.

---

## Task 1: Plumbing

### 1.1 Batch file tools

Replace `read_file` and `write_file` in `ToolBox` (`chronicler/tools.py`), `TOOL_SCHEMAS` and the runner dispatch with the tools below. `ToolBox` is used by `runner.py` and `call.py` for the domain agents, `Domain-explore` and Continuity (preflight and audit). Genesis does not use it: it returns files as structured `{path, content}` entries, so Genesis is not touched by the batch tools. Eleven prompt files name the old tools: the 7 domain prompts, `Domain-explore`, `Continuity-audit`, `Continuity-preflight` and `Chronicler-recall`. Recall's `read_file` is the single-file `RecallTools` and stays, so ten files get the edit. The spec sections that name the tools, the dossier and the limits change in the same commit; the builder finds them by search (known: §7.4, §8.1, §8.4, §8.5, §8.7, §10.10 for the turn guard, §12, §13).

- **`read_files(paths: [string])`** returns `{"files": {path: content}, "errors": {path: reason}}`. Each path passes the existing safeguards: `normalize_path`, `can_read` for the role, and a check that the resolved path stays inside the world folder. A failing path appears in `errors` only; the others are returned. Voluntary reads (outside the minimal set) are logged per path, as today.
- **`write_files(files: [{path, content}])`** is all-or-nothing. The app checks every entry first (path normalised, `can_write`, content a string, the distinct-file caps of `revision` and `explore` modes counted across the whole batch, `preflight` mode refused) and writes nothing if any entry fails. The error names every bad entry. One batch counts as one turn of the turn guard (`max_turns`).
- The number of paths per call is a new `Limits` value. It must cover a full dossier plus new files, so at least 30; the builder picks it.
- `read_necessary_files` stays. The Chronicler model's own `read_file` in Recall (`RecallTools`) stays single-file.
- Every prompt that names `read_file` or `write_file` changes to the new tool names. The factual prompts get only this edit.
- Failed reads currently raise `ToolError` and are recorded nowhere. `ToolBox` gets state for failed reads so the log can report them.
- A batch in tick mode has no distinct-file cap, while `revision` and `explore` modes do (`revision_files`, `explore_files`). The builder checks that large batches cannot bloat a commit, and that the single-turn batch does not weaken the guard against a looping call.

### 1.2 Dossier

In `Limits` (`chronicler/config.py`) and spec §10.4 and the brief table (§ with `dossier.own`):

| Limit | Old | New |
|---|---|---|
| `dossier_own` | 12 | 25 |
| `dossier_candidates` | 30 | 40 |
| `dossier_reserved_oldest` | 2 | 4 (author's call: keeps the "every file is revisited within E/reserved ticks" guarantee as worlds grow) |

The statement "revisited within E/2 ticks" in §10.4 changes to match (E/4). Dossier selection takes `own - reserved` slots first (`chronicler/dossier.py`). The builder checks that with 40 candidates, rule 7 is not starved before the reserved slots fill.

Every call carries the whole dossier (25 own files plus the foreign paths) in its minimal set, so each call's context grows. The user accepted this.

### 1.3 Logs and Debug view

`log_call` in `chronicler/logs.py` today writes one line per call. Extend it, in `logs/<world>/chronicler.log`:

- the files of `dossier.own`, each with its reason;
- the foreign paths;
- voluntary reads: reads beyond the minimal set and the dossier, per agent;
- every failed read from `read_files`, as a warning with the agent, the path and the reason.

The lists go on indented lines under the call line. The call entry today holds only `minimal` (the dossier merged with canon and technology paths), `reads` and `written`; the dossier reasons live in `DossierItem` (`chronicler/dossier.py`). The builder passes the own files with their reasons, the foreign paths and the failed reads from `run_agent_call` into the entry, and adds the matching Debug view columns or layout (spec §17.6). The Debug view (`chronicler/ui/debug_view.py`, spec §17.6) must match the log: both draw their file lists from one shared formatter. The tick record is not the log and is not changed for this.

`log_bytes` is the size at which `chronicler.log` rolls over (`RotatingFileHandler`, `log_backups` older files are kept). It is 1,000,000 today; the author's call is 5,000,000, because the entries get longer.

### 1.4 Canon line length

`canon_line_chars` goes from 200 to 400. The 40-line caps stay (general World 40, Boundaries 15, each domain file 40). Spec §7.3 (caps table and line limit) and every prompt that quotes "200 characters" for canon change with it, including Continuity's. `summary_chars` stays 200.

### 1.5 `traits`

A new frontmatter field of entity files:

```yaml
traits:
  - what: "Its barges are grey-sailed and cannot cross the bar at neap tide."
    because: "the shallow estuary and the guild's tar monopoly"
    since: "402-03-01"
```

- Every entity may have traits. A new entity gets one by default. More come only when something happens to the entity. At most 3 (a new `Limits` value). The lint enforces the cap.
- `because` names a cause that exists in the files (a river, a war, a faith). When the cause ends, the agent ends the trait. The lint can only check that `because` is non-empty text; keeping it true is the agent's job. Genesis sets `since` to a date on or before the start date. A trait's `what` is capped at the same length as `summary_chars` (the builder names the limit).
- A fourth trait forces the agent to retire one, and it picks the one least true now.
- Retiring leaves a trace: a past-tense line in the body ("once known for…").
- No code-driven review of old traits (the user wants the mechanics simple).
- Spec §7 (entity frontmatter), the lint (`chronicler/lint.py`), the entity validation (`validate_entity` in `chronicler/entity.py`) and the index and record code that read frontmatter change. The entity and Genesis prompts name the field.

### 1.6 Traits in the chronicle input

The chronicle call has no file tools and keeps none. The app adds, in code, the `traits` of the entities named in the events' `affects` to the chronicle's input. A claim built on a trait cites the entity id in `facts_used`. The chronicle input is built in `end_of_step` (`chronicler/narrate.py`); `end_of_tick` builds the input of a factual call and gets no traits.

---

## Task 2: Tone

### 2.1 Rename

The tone `academic` is renamed `realistic` everywhere: the tone list in the Genesis prompt, the spec, validation, the UI. The tones are `all-round`, `epic`, `realistic`, `intrigue`, `other`. No migration, no alias.

### 2.2 Selector on the New world screen (spec §17.2, §10.8)

A selector with `all-round` (the default), `epic`, `realistic`, `intrigue` and `other`. There is no "let the Chronicler choose". `other` shows a one-line field whose text goes into `world_notes`. The chosen tone is an input to Genesis; the model no longer picks it, and it does not infer a tone from the premise text. `tone` stays in the sheet schema (`SHEET_SCHEMA`, `TONES` in `chronicler/world.py`): the model copies the tone it was given, and the world validation accepts `realistic` and rejects `academic`. There is no migration and no load-time tone check: a world that still says `academic` keeps running without a tone guideline. The sheet still shows the tone. On the correction screen (Deny) the user can change everything the premise screen allows except the name: the description, the map and the tone with its note, besides writing "Things to change". The name stays fixed, as the premise screen already says ("World name cannot be changed"). "Things to change" may be empty when one of the other fields changed.

### 2.3 Tone guideline files

One file per tone (`epic`, `realistic`, `intrigue`, `all-round`; none for `other`), outside the system prompts. The app loads the file into the conversation of the chronicle call, and of the Genesis call that writes the prolog, only when `world.yaml` (or the selected tone) has that tone. The text of the guidelines is not designed yet: it needs its own short brainstorm on what each tone sounds like (cadence, what to dwell on, what a good sentence does). The mechanism and the empty files are built in this task; the wording is a following step.

---

## Task 3: Genesis overhaul

### 3.1 Principle

For a custom world, what the user said is binding canon, and everything Genesis adds is consistent with it. Where the premise is too thin for agents to work with, Genesis fills it in and shows the additions to the user. The "first that applies" order stays: the user's words, then (for a known world) what is established, then the default, then what the model imagines. The statements that make plainness a virtue are removed for custom worlds.

### 3.2 Imagined details (custom worlds only)

- The world sheet gets an "Imagined details" section: what Genesis invented beyond the user's words (regions, peoples, features, institutions and the like), as short statements. Known worlds have no such section.
- The sheet screen (spec §17.2) shows the section, so the user reads it when confirming the sheet. To reject any of it, the user presses Deny and writes the objection under "Things to change", which is already binding.
- The Imagined details are not part of `world.yaml`: the sheet is copied there character for character and agents cannot change `world.yaml`. They are stored in `genesis/` with the confirmed sheet and become canon lines and entity files.
- Imagined details never answer or hint at an open boundary. The prompt says so, and the Genesis audit (Continuity's one audit of the starting files) also checks it.
- The stored sheet under `genesis/` gains the Imagined details, so its format and the code that writes and reads it (`chronicler/genesis.py`, `SHEET_SCHEMA`, the sheet UI) change.
- The three-question limit stays as it is. With imagination filling gaps, the model should ask less often.

### 3.3 `source: imagined`

- Canon lines that come from Imagined details carry `(source: imagined)`. Lines from the user's own words and the other Genesis lines keep `(source: genesis)`.
- They are weaker than a user decree. A decree that contradicts an `imagined` line passes preflight (§9.2) without a confirmation block, and Continuity replaces the line in the audit, using the existing rule that a later decree replaces a line (§7.3).
- Agents cannot override an `imagined` line; only the user can. When a decree replaces one, the audit records it like any replaced line; there is no extra user-facing notice.
- Today `(source: …)` is free text that the canon parser accepts (`chronicler/canon.py`) and the spec §7.3 lists as an event, decree or Inquiry id. The builder adds `genesis` and `imagined` to the spec and implements the "weaker than a decree" rule in the preflight and audit prompts. No code checks the source tag; Continuity reads it from the canon line.
- Spec §7.3 and §9.2 and the prompts of Continuity (preflight and audit) change. The preflight and audit edits are exceptions to the "mechanical edits only" rule for factual prompts, and are limited to this behavior.

### 3.4 Known worlds

- Canon is filled extensively with what is established about the world at the start date, including what follows from it (geography, institutions, customs, how its rules work).
- The accuracy bar is "established in the source". What is only half-remembered stays out; agents establish it later. Canon holds nothing that happens after the start date.
- The limits are the usual canon rules: 40 lines per file, 40 World lines, 15 boundaries, 400 characters per line.

### 3.5 Entity files

- The wording "about 3 to 8 files per folder" is removed. There is no ceiling: as many entities as the world needs (all continents, seas, rivers, forests, deserts in `environment`; all realms, opposition, guilds and rebels in `factions`; and so on).
- Custom worlds may be inventive within canon (including Imagined details); known worlds follow what is established.
- Each new entity gets one trait with its cause (Task 1.5).
- The rules that stay: every canon and technology id gets a file, no link to an entity not written, no answer to a boundary, no magic beyond the sheet, no technology beyond the files.

### 3.6 Prompts changed

`Chronicler-genesis_turn-prompt.md` (the prolog and the Imagined details; the tone as an input), `Chronicler-genesis_world-prompt.md`, `Chronicler-genesis_entities-prompt.md`. `genesis_fix` is factual and gets only what the new fields need to stay valid.

---

## Task 4: Domain agents' prompts

The 8 prompts: `Arcana`, `Conflict`, `Culture`, `Economy`, `Environment`, `Factions`, `Population` (system prompts) and `Domain-explore`. The shared wording is duplicated in each file, and each tailors it to its domain.

### 4.1 What changes in every prompt

1. **The role.** "You are keeping a record, not telling a story" is removed. The agent builds an immersive, inhabited world and also reports it accurately.
2. **Specific over categorical.** Named, particular things, not category words.
3. **Signature traits.** One by default, up to three, with causes and the retiring rule of Task 1.5. The question the agent asks: what does an ordinary person here do, believe or eat that their neighbour does not?
4. **Lived-in texture.** Details that serve no plot are welcome, at the level of a custom, craft, local dispute, festival or rumour. Dialect words are too fine.
5. **Cross-domain echoes.** Reward connecting an event to what other domains already hold.
6. **Friction.** Doctrine against folk practice, a faction split, an institution that works badly.
7. **Seeds, not plots.** Loose threads (ruins, rumours, odd habits) that later agents may pick up or leave.
8. **Vivid summaries.** Event `summary` lines are what later agents read; they are concrete.
9. **Calm and disaster.** "A quiet period is a correct result" stays. "Never invent a disaster" is reworded: calm and disaster are both acceptable; none is invented to fill space and none is avoided to keep quiet; the test is what the record, the span and the causes support. The existing sentence differs in each file (for example Conflict says "war", Economy says "crisis"), so each prompt keeps its own wording of the same rule and the implementer edits each one.
10. **Guardrails.** No stock fantasy names, no purple prose, no drama in every tick, no repeated tricks, nothing that breaks canon.
11. **Faded entities.** When a stale file comes back (dossier rule 7), the agent decides whether the entity has ended or faded out: a dormant guild, a dissolved band, a drained lake. It ends it with a fate such as "faded from the record". The existing archiving (§7 lifecycle) does the rest. There is no entity ceiling and no counting mechanism.
12. **Inventing.** Domain agents may invent within canon and their domain. Continuity's audit checks the inventions.
13. **Tools.** The new tool names (Task 1.1).

### 4.2 Known worlds

The agents invent in the gaps as freely as in custom worlds, as long as nothing contradicts the known facts or canon (option A), and the inventions follow the source's own logic (rule C). Continuity audits.

### 4.3 Per-domain content (left to the implementer)

What "specific" and "signature trait" mean for each domain, using the domain's own vocabulary (Economy: a named good, a measure, a swindle; Culture: a taboo, a holiday; Factions: a grievance with a history; and so on).

---

## Task 5: Chronicler's creative prompts

### 5.1 `Chronicler-chronicle-prompt.md`

- **Permitted coloring.** A tier of detail that needs no source: light, sound, weather in season, gesture, the mood of a crowd. It asserts no name, number, cause or motive, and nothing a later step could contradict. The prompt states that coloring is never evidence. Facts stay strictly sourced, and `facts_used` is checked as today.
- **Concrete scenes.** Every event that deserves it is rendered concretely, as many as the step needs. Summary is for the margins and for long spans.
- **Quiet steps.** "Say what stayed the same" is where texture and `texture_pool` go.
- **Traits.** The chronicle uses the traits supplied in its input (Task 1.6).
- **Tone.** The tone guideline file (Task 2.3) is loaded when it exists.
- The rules against inventing facts, hindsight without a `caused_by` link, settling boundaries, and machinery in the prose stay.

### 5.2 `Chronicler-confirm_block-prompt.md`

- The two versions differ in the kind of reconciliation: explain how both are true, narrow the scope, shift in time, replace the old fact. They carry the world's flavor.
- The rule "keep the invention as small as possible" is loosened. Versions are options the user chooses among, so the user reviews them like Imagined details.
- The brief stays neutral, at most 3 sentences. The `withdraw` option stays free of new facts.

### 5.3 Prolog

The prolog (written by `genesis_turn`) is the first chronicle entry and uses the same craft: the tone guideline and permitted coloring.

---

## Further code and tests touched (found by review)

The builder verifies each:

- `chronicler/world.py`: `SHEET_SCHEMA`, `TONES` and `check_sheet`. The check that `world.yaml` matches the confirmed sheet (spec §10.8 step 8) must exclude Imagined details.
- `chronicler/genesis.py` and `chronicler/ui/genesis_view.py` (`SHEET_ROWS` gets a row for Imagined details; a tone selector widget with the `other` text field).
- `chronicler/call.py` (where `CallRecord` is built): it carries failed reads, dossier reasons and foreign paths into the log entry.
- `chronicler/entity.py` (frontmatter key tuple, `validate_entity`) and `chronicler/index.py`.
- Debug data: `genesis-debug.json` and the message-log debug entries gain the new fields, and entries written earlier lack them, so readers treat the fields as optional.
- `chronicler/canon.py` and the lint for `source: imagined`. The preflight rule "a decree contradicting an `imagined` line passes" is the model's judgment, like preflight today. No code change is needed here: `canon.py` accepts any `source:` text.
- When an event's `affects` id belongs to a tombstoned entity, the chronicle input carries no traits for it.
- Tests: `tests/test_prompts.py`, `test_config.py`, `test_genesis.py`, `test_tools.py`, `test_runner.py`, `test_chron.py`, `test_canon.py` (a hard-coded 200-character line), `test_lint`, `test_logs`, the Debug view tests, and `fakes.py`.

## Spec sections to edit (in the same commits as the behavior)

§5 (the tone list), §7.1 (entity frontmatter, `traits`), §7.3 (canon line length, `source: genesis` and `imagined`), §7.4, §8.1 (the brief table's `dossier.own` limit), §8.4 and §8.5 (the tools, the read log), §8.7, §9.2 (preflight and imagined lines), §10.4 (dossier), §10.8 (Genesis, Imagined details, tone input, the stored sheet), §10.10 (the turn guard and batches), §12 and §13 (the limit and dossier rows), §17.1 (the log: no longer "one line per model call"), §17.2 (New world screen, tone selector, sheet row), §17.6 (Debug view).

## Risks the user accepted or the builder watches

- Larger calls: 25 own files per dossier in every call's context.
- An unbounded number of entities grows the world; the dossier revisits only 4 of the oldest files per tick.
- Existing `academic` worlds run without a tone guideline.
- Batch writes in tick mode have no distinct-file cap (see 1.1).
- All-or-nothing `write_files` can loop on one bad entry: the agent resends the batch and each retry costs a turn of the 50-turn guard. The error text names every bad entry to keep retries short.
- The dossier's rule 7 may fill nothing when rules 1 to 6 already fill the 40 candidates in a large world.
- Trait retirement depends on the agent noticing that a cause ended; no code checks it.
- The tone guideline files start empty, so tone has no effect until their wording is written.
- Calls per tick multiply the larger context: up to 16 sub-agent calls (spec §10.3).

## Calls made by the author

Marked so the user can check them:

- The task split and order (the user asked for the doc without choosing).
- `dossier_reserved_oldest` 4, `log_bytes` 5,000,000, and the batch size of at least 30.
- The factual prompts for preflight and audit get behavior edits for `source: imagined`, and the Genesis audit checks Imagined details against boundaries.
- No extra user-facing notice when a decree replaces an `imagined` line.
- Whether a world is custom or known is decided by the model from the premise, as today. The user has no switch for it.
- Retired traits are not shown to the user anywhere beyond the entity file's body.
- Inventions in `confirm_block` versions are not canon unless the user chooses that version, which the user accepted.
- `tone` stays in the sheet schema, and the model copies the given tone.
- The tone guideline files for `all-round` exist even though the standard tone is neutral.
- The tone comes only from the selector. The user need not mention tone in the premise, so neither the app nor the model extracts a tone from the premise text.
- Where the prompt wording for traits is silent, the builder follows 1.5.

## Left to the builder

- The exact names of new `Limits` values and the lint error texts.
- The wording of every prompt, within the rules above.
- The layout of the indented log lines and the shared formatter.
- The text of the tone guidelines (after the brainstorm).
