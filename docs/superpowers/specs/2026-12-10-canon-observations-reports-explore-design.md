# Canon, observations, reports and Explore: design

Status: draft for the user's approval. Source: the brainstorm of 2026-12-10 (`docs/conversatio.txt` and the conversation that followed it).

## Intent

A world generated for Earth in 2026 showed three faults in canon. The files held about 10 lines each although the cap is 40. The lines were very short. Many lines were true only on the start date, such as a fertility rate or a share of informal workers. Agents treat canon as fixed, so a line that stops being true holds the world back. Entity files have the same fault: they hold headcounts and prices, but a file is rewritten only in the ticks when its agent is handed it.

The user wants a Chronicler that gives good results on a wide variety of worlds. The way there is to keep each kind of fact where it can be kept true:

- **Canon** holds only what stays true.
- **Observations** hold the figures and trends of a domain. Their owner rewrites them on every tick.
- **Entity files** say what a thing is and how it is doing, in words.
- **Reports** are free text, so agents tell what happened instead of filling a list of events.

## Goals

- Every canon line stays true. A line is as long as it needs to be, up to 700 characters. Files are filled when the world supports it.
- A current figure exists in one place only: an observations file that was rewritten in the last tick.
- Genesis writes a full starting world, one domain at a time, with up to 40 entities per domain, the most important first.
- Agents report in free text. Later agents, the Chronicler's summary and the narrative work from these texts.
- A domain agent answers an Explore question, because only it reads the observations.

## Non-goals

- No migration of existing worlds. They are test worlds and are generated again.
- No code check for numbers in canon or entity files. The rule is in the prompts, and Continuity judges it.
- No audit of observations files.
- No change to the span choice, intake, decrees, confirmation blocks, the tone setting or the screens.
- No automated tests of prompt quality and no UI tests.

## Anti-goals

- An agent that copies an old figure forward instead of working it out again.
- An entity file that never returns to its agent.
- A narrative that tells something the files no longer hold after a correction.
- A model call for something code can do.
- A Genesis that fails after many minutes because one answer was cut off.

## Constraints

From `CLAUDE.md`, all binding: code does what code can; every numeric limit lives in `Limits`; only `gitops.py` runs git; dates are `Y-MM-DD`; paths are POSIX; a change of behaviour edits the spec section it touches in the same commit.

## Approaches considered

**Where current figures live.**
1. Dated lines in canon ("In 2026, 58% of workers held informal jobs"). Costs nothing per tick, but the line still anchors agents.
2. A per-domain trends file where each entry has a date and a cause, and code marks old entries as stale. Rejected by the user: dates must be maintained entry by entry.
3. A per-domain observations file that its owner rewrites whole on every tick. **Chosen.** It needs no dates per line, and the lint can force the rewrite.

**What an agent returns.**
1. Keep events, but thin, and add a narrative field. Keeps today's machinery.
2. Free text plus the few fields code acts on. **Chosen by the user:** events are removed completely.

**Who picks the files an agent is handed.**
1. A Chronicler model call that lists the files and picks. Seven more model calls per tick.
2. The agent lists the ids of the entities its report is about, and code picks. **Chosen.**

**Who answers an Explore question.**
1. Recall: a Chronicler model call that reads the files. It cannot read observations.
2. The domain agents answer. **Chosen.**

## 1. Canon

- **The test for a line.** It states how the world works, or a fact that no event of the simulation is expected to change. Only a decree of the user changes it. The present state of things is not canon.
- **Not canon:** counts, shares, rates, rankings, and who holds something now.
- **Allowed:** a fixed measure, such as the height of a mountain, the length of a year or the lifespan of a people.
- **Exceptions that stay:** a timed decree (a line with `until`) and a pinned line.
- **Files.** `canon/general.md`, `environment.md`, `arcana.md`, `economy.md`, `culture.md` and `factions.md`. `canon/population.md` and `canon/conflicts.md` no longer exist.
- **Population and Conflict** start from `general.md` only. A line that would have gone to their files (a pin, a decree about their domain alone, an Inquiry answer, an accepted proposal) goes to `general.md`.
- **Continuity** may write only the six files. It stays the only writer of every canon file, `general.md` included.
- **Number of lines.** The caps are unchanged: 40 world lines, 15 boundaries and 20 decrees in `general.md`, and 40 lines in each domain file. `general.md` gets no extra room for Population and Conflict, because few lines of theirs pass the test.
- **Line cap:** 700 characters (`canon_line_chars`). The same cap holds for the Imagined details of the world sheet, which become canon lines.
- **Proposals.** Continuity applies the test to every canon proposal. It rejects a moving fact with the reason that it belongs in the agent's observations.
- **Genesis audit.** A canon line that fails the test is a violation. The fix deletes it or moves the figure to that domain's observations.

## 2. Observations

One file per domain: `observations/environment.md`, `arcana.md`, `population.md`, `economy.md`, `culture.md`, `factions.md`, `conflicts.md`. There is no Arcana file in a world without magic.

```
The following observations are true on 431-06-30.

- World population is about 8.2 billion and grows by about 0.8% a year.
- Headcounts: Karth 40,000; Velm 12,000; Sorn 3,000.
```

- **Format.** The first line is that sentence with a date. Then come lines that start with `- `: at most 40 (`observations_max`), each at most 200 characters (`observation_chars`), one sentence each. A line may list one measure for several entities.
- **Content.** Facts of the owner's domain that move: figures, rates, trends, shares, rankings. They may be about one entity or the whole domain. A condition with a start and an end that belongs to one entity stays in that entity's `ongoing` list.
- **Writing.** The owner rewrites the whole file in every tick call. The prompt tells it to:
  - work out every number again for the whole span, and not carry it over;
  - remove a line that is no longer true or no longer worth a line;
  - change a trend when conditions call for it (a trend may last while its causes last);
  - write the header with the last day of the period.
- **Lint.** In a tick call the owner's file must exist, its header must carry the period's last day, and the format and caps must hold. A failure gets the usual one revision. This is what forces the rewrite. The rule looks only at the file of the agent that was called; the files of agents that have not run yet in the tick keep their older date. At Genesis the header carries the start date, and the check of the whole world compares it with the date in `state.yaml`.
- **Reading.** Every domain agent starts every call with all the observations files. The header shows which were written in this tick (by agents that ran earlier) and which in the last one.
- **Standing.** An observation is the owner's statement of a figure, and other agents copy figures from it. It never establishes that something exists, has ended or has changed hands. That is the job of entity files.
- **Not read.** No Chronicler model call reads them. Continuity does not read them: they are not in its starting files or its packet, and its tools refuse them. They are not audited. A figure reaches the narrative only through a report.
- **Access.** A domain agent reads all of them and writes its own.
- **Explore.** An explore call may change at most one line (`explore_observation_rows`), and not the header. The file counts as one of the 5 files of that call.
- **Genesis.** Each domain call writes its first observations file, dated the start date. The statistics of a known world at its start date go here.

## 3. Entity files

- **No current figures.** No headcounts, prices, output, army sizes, shares or rates, in `summary`, `traits` or the body. Scale is given in words ("a small market town").
- **Allowed:** a dated statement about the past ("In 431 the plague killed a third of the town"), and the birth and accession years of a ruler.
- **`summary`** states the present condition in words. Population no longer puts the headcount there. Population stays the only source of headcounts, now through its observations.
- **`## Recent`** lines end with the date of the change, not an event id. No code reads these lines. This one change is built with the reports (the second stage), while events still exist in the first.
- **`ongoing`** is unchanged.
- **Audit.** A current figure in a changed entity file is a violation. The fix removes it from the file.
- **Summaries given to other agents** carry the file's `as_of` date, so an old file is visibly old. Every entity file and every index record already has this date.

## 4. Reports

The final message of a domain agent is one JSON object:

| Field | Content |
|---|---|
| `headline` | One line of at most 120 characters (`headline_chars`): the most important thing that happened in the domain, or that the period was quiet. |
| `report` | Free text of at most 1000 words (`report_words`): what happened in the domain during the period, the most consequential first, with dates. It carries the figures that moved, and an entity's trait where the trait shaped what happened. Its length follows the amount of change; a quiet day is a sentence or two. |
| `entities` | The ids of the entities the report is about. Code checks that each one exists. |
| `inbox_done`, `inbox_out`, `schedule`, `shared_proposals`, `inquiries`, `log` | As today. A request in `inbox_out` loses its `urgent` mark and its `source`. |

There are no events, no event ids and no importance.

**Report files.** The app keeps the latest report of each agent as `reports/<role>.md`: the tick, the period, the headline, the entity ids and the text. Only the app writes these files, after a tick call. Genesis and explore calls never write them.

- Domain agents read them and cannot write them.
- Continuity gets the reports of the pass in its packet and does not read the files; its tools refuse the folder.
- The Chronicler model gets report text in the input of its calls.
- The index ignores the folder. The list of changes in Continuity's packet already covers only entity folders and technology files, so `reports/` and `observations/` stay out of it.
- `reports/` and `observations/` are added to the layout of a world (spec §6) and to the access table (spec §12).

**Who sees which report.** Every domain agent starts a tick call with all the report files, its own included. Economy therefore reads this tick's reports of Environment, Arcana and Population, last tick's reports of Culture, Factions and Conflict, and its own last report. Explore never writes these files, so "last" always means the last tick that moved time.

**A second call in the same tick** (a follow-up, an audit fix, an Inquiry answer) returns a short correction: what changed, and which earlier statement it replaces. The app appends it to the report file under a heading. The summary and the narrative read the corrections, and a correction wins. A lint fix continues the same conversation and returns the whole report again, which replaces the first.

What replaces the other uses of events:

| Used events for | Becomes |
|---|---|
| Commit subject | `[world] T37 431-06-30 \| Economy: <headline>` |
| Continuity's packet | Each call's headline and report. A claim in a report that the files or canon contradict, with no file at fault, goes to the verdict's `notes`. |
| End-of-tick call | Reads this tick's reports with their corrections, and the verdict notes. |
| Texture pool | The end-of-tick call returns short lines (at most `summary_chars`) copied closely from reports. Code gives each an id such as `tx-T37-1`. `used_texture` lists those ids. |
| Narrative | Written from this tick's reports with their corrections, the summary of the tick and the texture pool. The app no longer adds traits. Hindsight is allowed only along a cause that a report states. |
| `facts_used` | Entity ids and canon ids. |
| `source:` of a canon line | `genesis`, `imagined`, a decree id, an Inquiry id, or the name of the call whose report it comes from, such as `T37-4-economy`. |
| Late boundary trip | The verdict names the `agent` and the `boundary`. |
| Lead-up of an Inquiry block | The headlines of the reports so far. |

## 5. The tick

1. Start: unchanged.
2. Agents 1 to 7 in order: unchanged, and a report with an Inquiry pauses the step as today.
3. **Second calls.** An agent that runs later may write a request to an agent that ran earlier, for example Conflict asking Population to record that a city was destroyed. When this tick's agents wrote any such request:
   - One Chronicler model call (`followups`) gets those requests and the headlines of this tick's reports.
   - It returns the ids of the requests that must be applied in this tick: those without which the earlier agent's files would be wrong about what exists or who is in charge when the tick ends.
   - Code calls each earlier agent once with its chosen requests, in pipeline order. This is a `revision` call of at most 3 files. At most 3 agents are called (`followups_per_tick`), within the ceiling of 16 calls.
   - Requests written during these calls, and requests not chosen, wait for the next tick. Such a request stays pending: it appears in the earlier agent's brief in the next tick and its entities enter that agent's dossier, exactly as a request without the `urgent` mark does today.
   - Nothing else depended on `urgent`. `source` was used only to rank second calls by the importance of an event; the app keeps recording which call a request came from.
4. Audit, then the end of the tick: unchanged apart from section 4.

## 6. Files an agent starts with

**Dossier.** Code picks, by today's rule. The rules that never used events stay as they are: entities named in decrees, in pending requests or read last time; entities with a running condition; their linked entities; entities changed recently; and the files untouched longest, with 4 reserved slots. The two rules that read events change:
- "Own entities in affected regions" uses the regions of the entities listed in this tick's earlier reports.
- "Entities named in upstream events" becomes: own entities listed in the latest report of any agent, its own included.

Foreign summaries and paths are fed by the same lists.

**Starting files of a domain agent:** `world.yaml`, `canon/general.md`, its own canon file if its domain has one, its technology files, all observations files, all report files, and the dossier files.

**New tool `list_files(folder)`.** For one of the seven domain folders it returns the active entity files in it, one per line: path, name and type, taken from the index. Archived files are not listed. It lets an agent find a file outside its dossier and check that a thing does not exist before creating it. A listing is not recorded as a read.

**Brief.** `upstream_events` is removed. The rest is unchanged.

## 7. Genesis

After the user confirms the sheet, the Chronicler model makes these calls in order. Each has a complete prompt of its own; there is no shared base.

| # | Prompt file | Writes |
|---|---|---|
| 1 | `Chronicler-genesis-world-prompt.md` | `world.yaml`, `state.yaml`, the seven technology files |
| 2–8 | `Chronicler-genesis-<domain>-prompt.md` for environment, arcana, population, economy, culture, factions, conflict | Its canon file (not Population, not Conflict), its observations file, and at most 40 entity files (`genesis_entities`) |
| 9 | `Chronicler-genesis-general-canon-prompt.md` | `canon/general.md`: the world lines the domain files do not cover, the open boundaries, an empty Decrees part |

- `Chronicler-genesis_entities-prompt.md` is deleted. The turn and fix prompts are renamed with hyphens (`genesis-turn`, `genesis-fix`).
- In a world without magic the Arcana call is skipped; the app writes an empty `canon/arcana.md`, which is what such a world holds today. The world call writes `technology/arcana.yaml` as an empty list.

**What a call is given:** the premise, the questions and answers, the changes and the sheet; `world.yaml`, the technology files, and every canon and observations file written so far, in full; and one row per entity written so far (id, name, type, folder, region, summary) instead of the full files.

**What every domain prompt says:**
- Write the entities that matter most to this domain at the scale of the world, not those the prolog happens to name.
- Give a file to every id in a technology `known_by` that belongs to this folder, and to every id in the `about` of your own canon lines.
- A link points to an entity that an earlier call wrote or that this answer writes.
- Canon passes the test of section 1. Figures go to observations. Entity files hold no current figures.
- Leave open what the premise leaves open; the boundaries are written last.
- Carry out the Imagined details that belong to this domain. The general canon call takes the rules that touch several domains.
- A paragraph on what carries weight in this domain, and a list of mistakes to avoid, both written for this domain.

**Checks.** Each call may write only its own paths. After the last call, code lists every `known_by` and `about` id that has no file; these go to the one Genesis correction together with the lint errors. The check goes by ids, not folders, so an id that points at an Arcana thing in a world without magic is reported like any other missing id. Continuity's Genesis audit follows as today. Since Continuity owns canon, it may itself move a canon line that sits in the wrong canon file.

**Engine changes that Genesis needs:**
- Requests are streamed. The installed SDK (anthropic 2.17.0) refuses a request that is not streamed above about 21,300 `max_tokens`.
- Genesis calls use `genesis_max_tokens` (32000). Other calls keep `max_tokens`.
- An answer cut off at the token limit is asked again at most 2 times (`cut_off_retries`), then the call fails. Today it is asked up to 50 times.
- A Genesis call that fails is run once more. A second failure ends Genesis as today.

## 8. Explore

1. **Route.** The Chronicler model chooses among: ask the user one clarifying question; unclear; the question touches an open boundary; the question is about the future; or ask one or two domain agents (never more). The paths "recall" and "not recorded" are gone.
2. **The agents answer.** Each chosen agent is called in explore mode, in pipeline order.
   - Code picks its dossier: own entities whose name, alias or id appears in the question, and their linked entities.
   - The agent finds more with `list_files` and `read_files`. In an explore call both also reach `chronicle/` and the agent's own `_archive/` folder.
   - It writes the answer in `report`, from what is recorded. A past that is not recorded is answered as not recorded; it is never invented.
   - It may add missing detail of the present under today's explore limits (5 existing files of its own, nothing moves), and change one observations line.
   - A second agent is given the first one's answer.
3. **If a file changed:** audit as today (one revision, then a second audit), commit, prompt number, tag and push.
4. **If nothing changed:** `master` returns to where it was. There is no audit, prompt number, tag or pass record.
5. **The answer.** One Chronicler model call without tools (`explore_answer`, in place of `recall`) gets the question, the agents' answers and the text that was newly added, as code reads it from the changes. It writes the reply in the world's voice and the user's tone, says what is not recorded, and marks new detail as newly established.
6. **While a step is paused:** the same, but the write tool refuses every write, the observations file included (it is written with the same tool). The reply says that a step is paused.
7. **On failure:** `master` is reset and the user is told that the question could not be answered.

Removed: the Recall tool loop and its two tools, the local log of Recall reads, and questions about the tick-by-tick records.

## 9. Limits

| Limit | Value |
|---|---|
| `canon_line_chars` | 700 (was 400) |
| `observations_max` | 40 |
| `observation_chars` | 200 |
| `explore_observation_rows` | 1 |
| `report_words` | 1000 |
| `headline_chars` | 120 |
| `genesis_entities` | 40 |
| `genesis_max_tokens` | 32000 |
| `cut_off_retries` | 2 |
| `upstream_events` | removed |

## 10. Build order

One plan (the user's decision), `docs/superpowers/plans/2026-12-10-chronicler-plan-9-canon-observations-reports-explore.md`, built in three stages. The test world is generated again after each stage.

1. **Canon, observations, entity files and Genesis** (sections 1, 2, 3 and 7, with the streaming and cut-off changes). The tick still uses events.
2. **Reports and the tick** (sections 4, 5 and 6).
3. **Explore** (section 8).

Spec sections touched: 2, 3.2, 4, 6, 7.1, 7.3, 7.5, 7.6, 7.7, 7.8, 8.1, 8.3 to 8.6, 9.1, 10.1, 10.3, 10.4, 10.6, 10.8, 10.9, 11, 12, 13, 15, 16 and 17.6.

## 11. Calls made by Claude, for the user to check

The user decided the direction of every section. These details are Claude's:

- The `headline` and `entities` fields of the report.
- Reports kept as files under `reports/`, and corrections appended to them.
- The `followups` call as described; requests lose `urgent` and `source`.
- Continuity flags a current figure in an entity file, and puts a wrong claim of a report in its notes.
- `as_of` shown next to summaries given to other agents.
- Lines for Population and Conflict go to `general.md`.
- The wording of the canon test, with fixed measures allowed.
- No Arcana observations file and no Arcana Genesis call in a world without magic.
- All Genesis prompts renamed with hyphens.
- Streaming for every request; the cap on cut-off answers; one retry of a failed Genesis call.
- Later Genesis calls get one row per entity instead of full entity files.
- The check of `known_by` and `about` ids after the last Genesis call.
- In Explore: the `explore_answer` call, no commit when nothing changed, no questions about tick records, and a plain failure message instead of a fallback.
- A `role` field in every brief, so an agent and the tests know which domain a call is for.

## 12. Left to the builder

- The wording of every prompt, within the rules above.
- Names of functions, modules and schema keys not named here.
- The exact order of the dossier rules.
- When and in which commit the app writes a report file.
- Which existing tests change, and the new tests of the inner layer.
