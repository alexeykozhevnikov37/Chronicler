# Chronicler: System Specification (v10)

A Python desktop application that advances an imaginary world through time with the help of language models, stores it in a git repository and reports it to the user as narrative history.
Items marked [Open] are collected in §16. All numbers are starting values to tune and live in configuration.

Changes from v9 in brief: a step is always one tick, however long its span; the Chronicler is a desktop application (§17) in which the user picks an action (Observe, Intervene, Explore, Undo) instead of typing commands; each world is its own git repository and the remote is optional; a span of zero is never allowed, so there is no zero-time decree; an Inquiry offers the user's own answer and three generated ones, and an unclear answer is sent back; a decree that needs confirmation is settled the same way; Explore may ask one clarifying question; Genesis ends with a confirmation sheet and a prolog; call timings are recorded. `docs/specs/UI-spec.txt` is the source of these changes; where it and v9 disagreed, it won. Plan 9 changed how the world is kept and told: canon is kept in six files and holds only what stays true; the moving figures of each domain live in observations files; an agent's account of a period is a free-text report with a headline and the ids of the entities it is about, and the app keeps the latest report of each agent as a file, so there are no events; the requests that must be applied in the same tick are chosen by the Chronicler model; Genesis writes the world in nine calls; and Explore is answered by one or two domain agents, with no separate recall call.

---

## 1. Purpose and scope

The Chronicler is a Python desktop application. On each user action it moves the world forward by a span of time, applies a user decree, or answers a question. It calls a specialised sub-agent for each domain. All state of one world lives in one git repository. The Chronicler turns the agents' results into narrative in the world's tone.

- History is sweeping and epic, not character-driven.
- Each world is its own git repository. The application opens one world at a time and reaches no other world's repository while it is open.
- Each world sets a magic level: `none`, `low`, `medium` or `high`.
- Invariant: nothing is told to the user that is not recorded in the repository.

---

## 2. Design principles

1. **One copy of each fact.** An entity file's frontmatter is the record. The index is a generated view. Pass records are a cold log.
2. **One writer per file, one owner per fact.**
3. **Strictly sequential agents** in a fixed order.
4. **Small, curated starting inputs.** Each call starts from a brief, a capped dossier and a strict report format. An agent may read further; every such read is recorded.
5. **Code first.** Everything mechanical is done by the application. A model is called only where judgment is needed (§15).
6. **Fix forward.** A violation gets one revision from its owner. Later agents are not re-run.
7. **Git is the ledger.** Only the Chronicler writes `master`. Each agent call lives on a short-lived local call branch. Every state-changing prompt ends in a tag, and in a push when a remote is configured.
8. **Reports flow down the pipeline; requests flow up.** Every domain agent starts a call with the latest report of every agent, its own included: the reports of the agents that ran before it are of this tick, the others are of the last tick. An agent changes an earlier agent's domain only by sending it a request.
9. **Rules are enforced in code where they can be.** What a role may read and write is checked by its tools, not only stated in its prompt.

---

## 3. Actors

### 3.1 Chronicler

The Chronicler is the application together with the model calls it makes in the Chronicler's name. In this document "the app" means the code and "the Chronicler model" means those calls.

- **The app** owns the loop, the order of agents, every git operation, limits, lint, index, inbox, schedule, dossiers, briefs, packets, counters and recovery.
- **The Chronicler model**, on a stronger model than the domain agents, is called for the judgments listed in §15: intake of an intervention, the span when the user leaves it to the Chronicler, the wording and answers of an Inquiry or a confirmation, digests, narrative, Explore and Genesis.
- Actions, as code paths: step (Observe), intervention (Intervene), explore, note, rewind (Undo), genesis.
- Only writer of `master`, tags, `world_notes.md`, `state.yaml`, `inbox.yaml`, `index.yaml`, `_archive/`, `chronicle/`, `ticks/` and `genesis/`.
- Never writes an entity, canon or technology file, except to create them at Genesis (§10.8).

### 3.2 Sub-agents

Each is a model call with a tool loop (§8.4). They are called one at a time, in this order.

| # | Agent | Folder | Technology file | Owns the facts about |
|---|---|---|---|---|
| 1 | Environment | `environment/` | none | Land, climate, waters, deposits, natural disasters |
| 2 | Arcana | `arcana/` | `arcana.yaml` | Magical places, artifacts, creatures, phenomena, crafts of magic |
| 3 | Population | `population/` | `population.yaml` | Headcounts, settlements, health, migration |
| 4 | Economy | `economy/` | `economy.yaml` | Output, trade routes, prices, wealth |
| 5 | Culture & Religion | `culture/` | `culture.yaml` | Faiths, customs, languages, arts |
| 6 | Factions | `factions/` | `factions.yaml` | Rulers, laws, borders, diplomacy |
| 7 | Conflict | `conflicts/` | `conflicts.yaml` | Tensions, wars, sieges and their outcomes |
| 8 | Continuity | `canon/` | `general.yaml` | Nothing in the world. It audits and keeps canon. |

Canon is kept in six files (§7.3). Population and Conflict have no canon file of their own; they read `canon/general.md` only.

The moving figures of a domain (headcounts, output, price trends, rates, shares, the sizes of forces) live in that domain's observations file (§7.10). Population is the only source of headcounts, through `observations/population.md`; every other agent copies a headcount from there.

- Arcana is skipped when `magic` is `none`.
- The model for each role is configuration. Defaults: domain agents (1–7) on Claude Haiku 5.5 (`claude-haiku-5-5`); Continuity and the Chronicler model on Claude Sonnet 5.5 (`claude-sonnet-5-5`). The simple Chronicler calls (intake, span and the reply of Explore) and the Genesis calls (`genesis-turn`, `genesis-world`, `genesis-fix` and the seven domain calls `genesis-<domain>`) default to Haiku 5.5; the choice of requests for second calls (§10.3 step 3) uses the same model as the other Chronicler calls; any kind of Chronicler call can be given its own model (`chronicler_<kind>`). Every system prompt file is checked when the application starts, and a missing one stops it.
- A sub-agent never calls another agent and never runs git.

Domain boundaries:

- **Environment** describes physical events only. Human outcomes belong to later agents.
- **Arcana** owns magical things. Orders and practitioners acting in politics belong to Factions. A magical change to the land is a request to Environment.
- **Population** is the only source of headcounts.
- **Culture & Religion** records belief, not truth, and gives spread as a share of a people or place, never as a headcount.
- **Factions** decides intent: claims, demands, declarations. A state's official faith is a link to a Culture entity.
- **Conflict** decides on every unresolved tension on each call. It rules whether there is fighting and how it ends.

---

## 4. Core concepts

| Term | Meaning |
|---|---|
| Prompt | One user action: Observe, Intervene, Explore, Undo, an Inquiry answer or Genesis. State-changing prompts are numbered and tagged `P-NNNN`. |
| Span | A length of time in years, months and days, entered by the user or chosen by the Chronicler model (§10.2). Never zero. |
| Step | One user action that moves time. It is exactly one tick. |
| Tick | One full pass through the agent pipeline. It covers the whole span of its step, however long. |
| Pass | A tick, or a zero-time run of some agents (Explore, Genesis). |
| Message | One user action as shown in the Chronicle panel, with the Chronicler's response (§17). |
| Chronicle panel | The list of messages on the World screen. Not to be confused with `chronicle/`, the step entries in the repository. |
| Choice block | Four options shown under a message when the system needs a decision: the user's own text and three generated answers (§10.9, §10.5). |
| Entity | Anything with its own file: a region, settlement, state, faith, war, artifact and so on. |
| Decree | A fixed fact stated by the user. Agents work out its consequences and do not question it. |
| Mandatory item | A decree or an Inquiry answer, given to agents for one tick. |
| World note | A standing wish of the user about how the world is run or told, such as how new things are named. Kept in `world_notes.md` (§7.9). Not a fact of the world. |
| Boundary | Something the world deliberately leaves undefined. Crossing one triggers an Inquiry. |
| Inquiry | A pause in which the system asks the user for a fact only the user can give. |
| Brief | The input the app builds for one agent call. |
| Dossier | The list of entity files an agent starts from and must leave current, inside the brief. |
| Minimal set | The files every call of a role starts with: its fixed files plus its dossier (§8.4). |
| Read log | The record of every file an agent read beyond its minimal set (§8.4). |
| Report | The final answer of one agent call: a one-line headline, a free text of what happened in its domain in the period, the ids of the entities the text is about, and the agent's requests, answers and questions (§8.3). The app keeps the latest report of each agent as a file (§7.11). |
| Request | An inbox item asking another owner to change its files. |
| Follow-up | A short second call of an agent in the same tick, to apply requests the Chronicler model chose. |
| Main folder | The app's checkout of the repository, always on `master`. |
| Agent folder | A permanent second worktree of the same repository, in which sub-agents' files are written. |
| Call branch | The local git branch one agent call works on. |
| Packet | The audit input the app builds for Continuity. |

---

## 5. World configuration: `world.yaml`

Written once at Genesis and immutable. Any change to it fails the lint. It holds no tone: the narrative voice is a setting of the user, not of the world (§17.8).

| Field | Content |
|---|---|
| `name` | The world's name |
| `magic` | `none`, `low`, `medium` or `high`. It sets how often and how visibly magic acts. With `none`, any supernatural event written as fact is a violation. |
| `magic_notes` | Free text that refines the magic level and overrides the defaults |
| `start_date` | The first date, in the fixed date form |
| `calendar` | `months`: an ordered list, each with `name` and `days`. `seasons`: a list, each with `name` and the months it covers. |

There is no technology field. Technology lives in `technology/`.

The world's `name` cannot be changed after Genesis. The world's id, used for its repository folder and commit subjects, is the name in lower case with every run of characters other than letters and digits replaced by `-`.

There is `world_notes.md` file.

**Dates.** Every stored date has the form `Y-MM-DD`, for example `431-06-12`, where `MM` is the month's position in `calendar.months`. This holds for `state.yaml`, `as_of`, `since`, `until`, `when`, schedule entries and periods. The lint rejects any other form in those fields. Seasons are labels only; they appear in narrative text.

**Date arithmetic.** A year is the sum of the months' days; there is no leap rule unless the world's calendar defines one. Adding years or months keeps the day of the month, clamped to the month's length. Adding days counts days.

---

## 6. Repository layout

Each world is its own git repository, kept as a folder `<world>/` inside the worlds home folder (default `~/Chronicler/worlds`, so a world lives at `~/Chronicler/worlds/ruruk/`). The worlds home is configuration. The repository root is the world folder: the world's files sit directly in it, and the slug appears in the path once. The application's code lives elsewhere.

```
<worlds home>/
  <world>/                        one git repository per world; its root is the world folder, laid out as below
    .git/chronicler/              the application's local files for this world, never committed:
                                  messages.jsonl (§17.4), genesis-debug.json (§17.6),
                                  the lock file
  .agents/<world>/                the world's agent folder (a worktree of <world>/)

<world>/
  world.yaml                    immutable
  world_notes.md                the user's standing notes; created by Genesis and empty by default
  state.yaml
  inbox.yaml                    Genesis writes it empty; a missing file reads as empty
  index.yaml                    generated
  genesis/                      premise.md, the premise image if any, questions.md
  canon/                        general.md, environment.md, arcana.md,
                                economy.md, culture.md, factions.md
  observations/                 environment.md, arcana.md, population.md, economy.md,
                                culture.md, factions.md, conflicts.md (one per domain; none for Arcana
                                in a world without magic)
  reports/                      environment.md, arcana.md, population.md, economy.md,
                                culture.md, factions.md, conflict.md (the latest report of each agent,
                                written by the app)
  technology/                   general.yaml, arcana.yaml, population.yaml, economy.yaml,
                                culture.yaml, factions.yaml, conflicts.yaml
  environment/ arcana/ population/ economy/ culture/ factions/ conflicts/
    <entity>.md                 current state of one entity
  _archive/<domain>/            files of ended entities
  chronicle/                    P-NNNN-<date>.md (one per step)
  ticks/                        NNNN.md (one per tick), P-NNNN-<kind>.md (zero-time passes)
```

Folders on disk:

| Folder | Use |
|---|---|
| Main folder | The world repository's checkout, always on `master`. Only the app writes here. |
| Agent folder | A second worktree of the same repository, `<worlds home>/.agents/<world>/`, created at Genesis (or on first load when it is missing). Before each call the app resets it to a fresh call branch. |

Access between worlds: while a world is open, every path the application reads or writes for it resolves inside that world's main folder, its agent folder or its `.git/chronicler/` folder. Sub-agent tools resolve paths inside the world folder of the agent folder only (§8.4). A path that leads into another world is refused.

Git refs:

| Ref | Meaning |
|---|---|
| `master` | The ledger. Only the Chronicler commits to it and pushes it. The name is configurable. |
| `call/<pass>-<n>-<agent>` | One agent call. Local only. Deleted after its merge. |
| `P-NNNN` | The end of a state-changing prompt, including a pause. |
| `rewound/P-NNNN` | A prompt that was rewound. Its `P-` tag is no longer live. |
| `abandoned/<hash>` | Work of an unfinished prompt, kept when the repository is reset. |

Tags are repository-wide, and a repository holds one world, so tags belong to that world. Prompt numbers are never reused: the next number is one more than the highest among `P-` and `rewound/P-` tags.

The remote is optional. The application's configuration names one remote (default `origin`); a world uses it when its repository has a remote of that name, which the user adds with git. The application never adds or removes remotes. When the world repository has the configured remote, it is fetched at the start of a prompt and pushed at the end of a state-changing prompt, including a pause; nothing is pushed between calls. Without a remote, nothing is fetched or pushed, and the guard compares with the local tags only.

---

## 7. Documents

### 7.1 Entity file

Frontmatter:

| Field | Content |
|---|---|
| `id`, `name`, `aliases`, `type` | Identity |
| `status` | `active` or `ended` |
| `region` | Where it is. For a state: the lands it holds now. |
| `summary` | At most 200 characters, stating the present condition in words. It holds no current figure; Population gives no headcount here. |
| `traits` | What sets this entity apart from its like, at most `Limits.traits_max` (3) items, each with `what` (at most `summary_chars`), `because` (the cause that exists in the files: a river, a war, a faith) and `since` (a date). A new entity gets one. More come only when something happens to the entity. When the cause ends, the owner ends the trait and leaves a past-tense line in the body ("once known for…"); a fourth trait forces it to retire the one least true now. The lint checks the cap and that each item has its three fields; keeping `because` true is the owner's job, and the app reviews no old traits. |
| `links` | Live relationships, each with `to`, `rel` and `since`. They block archiving. Alliances, rivalries, vassalage, treaties and an official faith are links. |
| `refs` | Past relationships. They may point at tombstones. |
| `ongoing` | Temporary conditions still running, each with `what` and `since` |
| `as_of` | The in-world date the file is current to |
| `fate` | One line, set when the entity ends |

An entity file holds no current figure (headcount, price, output, army size, share, rate) in `summary`, `traits` or the body. Scale is given in words, and the figures live in the observations file of the domain (§7.10). A dated statement about the past may carry a figure ("in 429 the plague took about a tenth").

Body, at most about 400 words: the current state, then `## Recent` with the last three changes, one line each, ending with the date of the change (`Y-MM-DD`). No code reads these lines.

Rules:

- **`as_of`.** The owner sets it to the last day of the period on every file in its dossier, even when nothing else changed. A file with an older `as_of` is out of date, not wrong.
- **`ongoing`.** A file with a non-empty list always returns to its owner's dossier. An entity cannot end while the list is non-empty. Every unresolved tension, war and siege carries an item.
- **Rulers** carry a birth year and the year their reign began.
- **A single battle** is told in a report, not kept as an entity.

Lifecycle:

1. **Active.** The file sits in its domain folder and is selected for dossiers.
2. **Ended.** The owner first writes lasting consequences into surviving files, empties `ongoing` and moves its own links to the entity into `refs`. Conflict first sends each consequence to its owner as a request. The owner then sets `status: ended` and `fate`.
3. **Archived.** The app moves the file to `_archive/<domain>/` once no active entity links to it. Until then it sends an unlink request to each linking owner.
4. **Tombstone.** The index keeps a record for good, so an ended entity is not mistaken for one that never existed. Nothing under `_archive/` enters a dossier, and only Continuity may read it.
5. **Revival.** An agent proposes it in `shared_proposals`. Continuity rules in the audit, reading the archived file if the tombstone is not enough. The app restores the file at the start of the next tick.

### 7.2 `index.yaml`

Generated from frontmatter and fully derivable. No model reads it whole; slices arrive in briefs and packets.

- **Active section:** id, name, type, owner, status, region, summary, links, ongoing, `as_of`.
- **Tombstones:** built from the frontmatter of archived files: id, name, aliases, type, region, fate, epitaph (the last summary) and end date.

### 7.3 Canon

Canon holds settled facts and rules. The present state of things belongs in entity files. Only Continuity writes canon; the Chronicler creates it at Genesis.

Line format:

```
- [id] (about: entity-ids) text (source: genesis, imagined, a decree id, an Inquiry id, or the name of the call whose report it comes from, such as `T37-4-economy`) [until: date]
```

- **`canon/general.md`** has three parts: world-level facts, open boundaries (each with `TRIPWIRE:` text), and decrees that touch more than one domain.
- **Six files:** `canon/general.md`, `environment.md`, `arcana.md`, `economy.md`, `culture.md` and `factions.md`. `canon/population.md` and `canon/conflicts.md` do not exist; the policy treats such a path as no file at all. Continuity is the only writer of every canon file, and it may write only these six.
- **The test for a line:** a canon line states how the world works, or a fact that no event of the simulation is expected to change; only a decree of the user changes it. The present state of things is not canon. Counts, shares, rates, rankings and who holds something now are not canon; they belong in the agent's observations. A fixed measure is allowed, such as the height of a mountain, the length of a year or the lifespan of a people. A timed decree (a line with `until`) and a pinned line are the exceptions and stay. Continuity applies the test to every canon proposal and rejects a moving fact with the reason that it belongs in the agent's observations. At the Genesis audit a line that fails the test is a violation; the fix deletes the line or moves its figure to that domain's observations.
- **Placement test:** would an agent of another domain contradict this if it did not know it? If yes, the line goes in `general.md`; otherwise in the owner's domain file. No line appears twice.
- **Population and Conflict:** they start from `general.md` only. A line that would have gone to their files (a pin, a decree about their domain alone, an Inquiry answer, an accepted proposal) goes to `general.md`.
- **No copy of `world.yaml`:** canon does not restate what `world.yaml` already says (magic level and notes, calendar, start date). A canon line adds a rule or consequence that `world.yaml` does not state. Continuity writes no such line, and at the Genesis audit it deletes one it finds.
- **Reading:** a domain agent starts with `general.md` and its own file, if its domain has one. Continuity starts with `general.md` and the files of domains that changed. The Chronicler model is given `general.md`.
- **Sources `genesis` and `imagined`:** at Genesis, a line that restates the user's own words or a Genesis default carries `(source: genesis)`; a line that comes from the sheet's Imagined details (§10.8) carries `(source: imagined)`. An `imagined` line is weaker than a decree: a decree that contradicts only `imagined` lines passes preflight (§9.2) with no confirmation block, and Continuity replaces the line in the audit by the rule that a later decree replaces a line. No agent overrides an `imagined` line; only the user can. No code reads the source tag; Continuity reads it from the line.
- **Decrees:** a timed decree has a line with `until`, a permanent decree a line without. An instant decree has no line.
- **Deletion:** a line goes when its `until` date has passed, when every entity in its `about` has ended, when a later decree replaces it, or when its boundary is resolved.
- **Pinned lines:** when a violation carried over from the last tick is still open, Continuity writes the version that stands into the losing agent's domain file, or into `general.md` when that domain has none. Pins are reviewed in every audit and deleted once the file agrees.

Caps, enforced by the lint on Continuity's branch:

| Part | Cap | At the cap |
|---|---|---|
| World-level lines in `general.md` | 40 | Merge or retire in the same call |
| Open boundaries | 15 | Merge two related boundaries |
| Standing decrees | 20 | Preflight asks the user which decree to replace |
| Each domain file | 40 | Merge or retire in the same call |
| Any line | 700 characters | Shorten it |

Retirement order: satisfied pins, then lines an entity file already states, then merges of lines with the same `about`.

Open boundary lifecycle:

1. **Created** at Genesis, or by Continuity when an Inquiry answer opens a new unknown.
2. **Read** by every domain agent on every call.
3. **Tripped** when an agent raises it in `inquiries`, or Continuity spots it in the audit (a late trip).
4. **Answered** by the user (§10.9).
5. **Resolved** in that tick's audit: the boundary line is replaced by the answer, and a new boundary is added for each unknown the answer opens. A Veto leaves it open.

### 7.4 Technology

Anything not listed does not exist. This allows gaps and anachronisms.

| File | Owner | Holds |
|---|---|---|
| `general.yaml` | Continuity | Foundations: a material, an energy source, a way of recording, a means of travel |
| `population.yaml` | Population | Subsistence and health |
| `economy.yaml` | Economy | Production and exchange |
| `culture.yaml` | Culture & Religion | Learning, teaching and expression |
| `factions.yaml` | Factions | Rule and administration |
| `conflicts.yaml` | Conflict | War |
| `arcana.yaml` | Arcana | The supernatural |

Entry fields: `id`, `name`, `status` (`common`, `limited`, `secret`, `lost`), `known_by`, `since`, `requires`, `notes`, and `absorbs` after a merge.

Placement test, first yes decides:

1. Supernatural → `arcana`
2. A new material, energy source, way of recording or means of travel → `general`
3. Made for war → `conflicts`
4. A way to rule or administer → `factions`
5. A way to feed, house or heal people → `population`
6. A way to make, carry or trade goods → `economy`
7. A way to learn, teach or express → `culture`

A custom, an institution or a single object is an entity, not a technology.

Rules:

- **One home, never moved.** Spread is shown by `status` and `known_by`.
- **Foundations are gated.** A domain agent proposes one in `shared_proposals`. Continuity adds it in the audit, so it exists from the next tick.
- **Applied technologies are direct.** The owner writes them, later agents see them in the same tick, and Continuity audits them.
- **Prerequisites.** A new entry must follow from its `requires`, which may point into any file.
- **Loss.** When every holder in `known_by` has ended, the status becomes `lost`. Lost entries stay.
- **Budget.** About 20 entries per file. When full, the owner merges entries of one kind that share `status` and `known_by` and lists the old ids in `absorbs`. References to an absorbed id resolve to the new entry.

Read matrix. These are the technology files in each role's minimal set, and the only technology files its `read_files` allows:

| Reader | general | population | economy | culture | factions | conflicts | arcana |
|---|---|---|---|---|---|---|---|
| Environment | ✓ | ✓ | ✓ | | | | |
| Arcana | ✓ | | | | | | ✓ |
| Population | ✓ | ✓ | | | | | ✓ |
| Economy | ✓ | ✓ | ✓ | | ✓ | | |
| Culture & Religion | ✓ | | | ✓ | | | ✓ |
| Factions | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | |
| Conflict | ✓ | | ✓ | | ✓ | ✓ | ✓ |
| Continuity | ✓ | Starts with the files of the domains that changed; may read all | | | | | |

Reading a later agent's file means reading last tick's state.

### 7.5 `state.yaml`

| Field | Content | Updated |
|---|---|---|
| `date` | Current in-world date | End of each tick |
| `open_threads` | About 80 words: matters still unresolved | End of each tick |
| `last_tick_digest` | About 150 words on the last tick | End of each tick |
| `narration` | Density and tone adjustments from the user | On request |
| `ongoing_shown` | The most important ongoing conditions for the status line (§17.3): at most 7, each with `entity` and `what`, chosen by the Chronicler model from the `ongoing` items of active entities | End of each tick |
| `last_span` | The span of the last step, as `years`, `months`, `days` | End of each step |
| `texture_pool` | Up to 10 unused lines of colour, each copied closely from a report of the tick it was added (at most `summary_chars` characters), as `{id, text, added_tick}`. The app gives each line an id `tx-T<tick>-<n>`. An item leaves when used or after 10 ticks. | End of each tick |
| `schedule` | Future events already determined, each with `date`, `about` and `what` | After each call |
| `paused` | Set while a step waits on an Inquiry (§10.9) | At pause and resume |
| `counters` | Next tick, decree and Inquiry numbers | When an id is taken |

A schedule entry that falls within a tick's period becomes a `due` inbox item for the agent that scheduled it, and leaves the schedule.

### 7.6 `inbox.yaml`

Item fields: `id`, `from`, `to`, `kind`, `about`, `when`, `source`, `text`, `created_tick`. `source` is the name of the call whose report wrote the request (for example `T37-4-economy`), or `archive`, `schedule` or `audit-T37` for the app's own items; the app fills it, never the agent.

| Kind | Origin | Meaning |
|---|---|---|
| `effect` | An agent's report | Change your files because of what I did |
| `due` | The schedule | Something you scheduled has come due |
| `unlink` | The archive sweep | An entity you link to has ended |
| `violation` | The audit | A ruling of the audit that was not fixed; fix the named file as the ruling states |

Rules:

- A request goes only to an agent that ran earlier in the tick. Environment sends none; Conflict may send to all six.
- A request is applied in the next tick, dated by `when`, unless the Chronicler model chooses it for a second call in the same tick (§10.3 step 3). It chooses only requests without which the target's files would be wrong about what exists or who is in charge when the tick ends. Amounts and slow effects wait. A request not chosen stays pending and appears in the target's brief in the next tick.
- A pending item appears in its target's brief every tick until the agent answers it `done` or `rejected` with a reason.
- An item unanswered for 3 ticks becomes a violation. No item is dropped.
- A pending request excuses a mismatch between files. An effect on an earlier agent's domain with no request is a violation.

### 7.7 Pass records

`ticks/NNNN.md` for a tick, `ticks/P-NNNN-<kind>.md` for a zero-time pass. A record holds:

- a header: period, open threads, last tick digest, call counter;
- for each call: its brief, the files in its minimal set, its read log, the files it wrote, its report, its token usage and its timing (start, end, seconds spent waiting on the model, seconds in tools);
- the app's own moves in the pass: files archived, revived and restored;
- for each Chronicler model call in the pass: its kind, timing and token usage;
- a read table for the pass: per agent, the size of the minimal set and the list of extra reads;
- the Chronicler's notes and Continuity's verdict.

It is written before the audit. An Explore pass that changes no file writes none. Nothing reads old records.

### 7.8 Chronicle

One entry per step, named by the prompt that completed it. Its frontmatter lists the prompts and the tick covered and `facts_used`; the app checks that every id resolves: `facts_used` holds entity ids (active or tombstoned) and canon ids, and no others. The Chronicler model is given the last two entries and the reports of the tick (§7.11), each with its role, headline, text, entity ids and corrections.

Entry 0, `chronicle/P-0001-<start date>.md`, is written at Genesis and holds the prolog from the confirmed sheet. `world.yaml` does not carry it, so it is not loaded into every agent's context.

### 7.9 `world_notes.md`

Notes that pin aspects the user has told the Chronicler: how new things are to be named, what to dwell on, what to avoid. Empty by default.

- **What belongs here:** guidance on how the world is run and told. A fact of the world is a decree and goes to canon (§10.5); a density or tone adjustment of the narrative stays in `state.yaml` `narration`. Intake decides which of the three a user's statement is.
- **Format:** one note per line, `- [n-NN] text (source: P-NNNN)`. At most 30 notes of 200 characters each. Intake keeps to both caps (§10.11): when the file is full, a new note must replace an existing one, and Intake words it to carry any earlier wish that should stand.
- **Writing:** the app writes it in code from the notes Intake returns (§10.11), or at Genesis from the confirmed sheet, whose world notes the Chronicler model wrote from the premise and the answers. No model call of its own writes it. It is not immutable: a later note may replace an earlier one.
- **Reading:** the Chronicler model is given the whole file in every call it makes: intake, digests, narrative, Explore, Inquiry wording. The app also puts the whole file into every sub-agent brief, because the agents are the ones that create and name things.
- **Standing:** a note never overrides `world.yaml`, canon or a decree. Continuity does not audit against notes; ignoring a note is not a violation.

### 7.10 Observations

One file per domain, `observations/<folder>.md`, holds the facts of that domain that move: the figures, rates, trends, shares and rankings. Its owner rewrites it in every tick call. There is no Arcana file in a world without magic.

```
The following observations are true on 431-06-30.

- World population is about 8.2 billion and grows by about 0.8% a year.
- Headcounts: Karth 40,000; Velm 12,000; Sorn 3,000.
```

- **Format:** the first line is the sentence `The following observations are true on <date>.`, with a date in the form `Y-MM-DD`. Then come lines that start with `- `: at most `Limits.observations_max` (40) lines, each at most `Limits.observation_chars` (200) characters, one sentence each. A line may list one measure for several entities.
- **Content:** facts of the owner's domain that move. They may be about one entity or about the whole domain. A condition with a start and an end that belongs to one entity stays in that entity's `ongoing` list. Economy observations hold no exact prices: they hold the overall state of trade, trends, shares, rankings and volumes, and a price only as a level in words relative to the usual one or as a trend.
- **Standing figure:** an observation holds for the whole period and on any day of the year. Test: move the header date to any other day of the year, or to any other year of the period; the line must stay true. If it does not, it is weather or a passing state and does not belong in the file: a condition that runs for a while goes to `ongoing` and a notable one to the report. A quantity that swings with the seasons is given as its mean over the year, or as its usual value for a named season, never as its value on the day. A figure that no tick changes (the height of a mountain) is canon, not an observation. This holds for every span, including a span of one day, and at Genesis, where the start date is no reason to write the weather of that day.
- **Writing:** the owner rewrites the whole file in every tick call. It works out every number again for the whole span and does not carry it over; it removes a line that is no longer true or no longer worth a line; it changes a trend when conditions call for it (a trend may last while its causes last); and it writes the header with the last day of the period. Only the owner writes the file. At Genesis each domain call writes its first file, dated the start date; the statistics of a known world at its start date go here.
- **Lint:**
  - In a tick call of a domain agent the file of that agent must exist, its header must carry the last day of the period, and the format and the caps must hold. A failure gets the usual lint revisions (§10.1); this is what forces the rewrite. The error says what the agent did wrong: that the file was not written, or that it still carries an earlier date, and how to write it. A tick call whose file still fails after the revisions fails outright (§10.10), so a tick never merges without the update. The rule looks only at the file of the agent that was called: the files of agents that have not yet run in the tick keep their older date.
  - A revision call, which continues a simulated period, does not have to write the file again.
  - In an explore call the file may not be created, the header must stay as it is and at most `Limits.explore_observation_rows` (1) line may change, where a reworded line counts once.
  - The check of the whole world (Genesis) validates every file and compares its header with the date in `state.yaml`; a world with no observations files passes it.
- **Reading:** every domain agent starts every call with all the observations files that exist, in pipeline order. The header shows which were written in this tick (by agents that ran earlier) and which in the last one.
- **Standing:** an observation is the owner's statement of a figure, and other agents copy figures from it. It never establishes that something exists, has ended or has changed hands; that is the job of the entity files.
- **Not read:** no Chronicler model call reads these files. Continuity does not read them: they are not in its minimal set or its packet, and its tools refuse them. They are not audited. A change to one is not a change of its domain, so it does not make Continuity read that domain's canon and technology files. A figure reaches the narrative only through a report.
- **Access:** a domain agent reads all of them and writes its own (§8.4, §12).

### 7.11 Reports

The final message of a domain agent is a report (§8.3). The app keeps the latest report of each domain agent as a file, `reports/<role>.md`, named after the role (`reports/conflict.md` for Conflict). There is no Arcana file in a world without magic, and a role has no file until it has had a tick call.

```
---
role: economy
tick: 37
period:
  from: 431-06-01
  to: 431-06-30
headline: Grain crisis in Karth.
entities:
- karth
- velm
---
The harvest failed in Karth on 431-06-12 ...

## Correction

The levy was 400 men, not 500. This replaces the figure in the first paragraph.
```

- **Format:** YAML frontmatter with the role, the tick, the period (`from` and `to`), the headline and the entity ids, then the text of the report. Each correction follows under a `## Correction` heading, in the order it was made. The file ends with a newline.
- **Writing:** only the app writes these files, never an agent. After a tick call the app writes the file with the report as returned (after the lint revisions, the last valid report). A zero-time pass writes no report file, and neither does an explore call or a Genesis call, so the files always describe the last tick that moved time.
- **Continuity's audit file:** after an audit that moved time, the app also writes `reports/continuity.md` in the same format: the headline says the result and the number of violations, the text is the verdict as YAML, the entity list is empty. It is for debugging only. No agent reads it, it is not in `shared_files`, in any minimal set, in the packet or in the narrative, and a new audit replaces it.
- **Corrections:** a second call of the same role in the same tick (a follow-up, an audit fix, an Inquiry answer) returns a short correction: what changed, and which earlier statement it replaces. The app appends its text to the file under a `## Correction` heading and adds its entity ids to the list, without repeats. The summary and the narrative read the corrections, and a correction wins over the text it replaces. A lint revision continues the same conversation and returns the whole report again, which replaces the first report; it is not a correction. The report of a lint revision is checked like any report and gets the same corrections (`Limits.report_corrections`); if it is still invalid, the first report stays. A second call in a later tick starts a new file. In the rare case that a role's first call in a tick is a second call (a `revision`), the app writes a new report file whose text is that correction, and the role's tick call, if it comes, replaces it.
- **Reading:** every domain agent starts a tick call with all the report files that exist, in pipeline order, its own included. Economy therefore reads this tick's reports of Environment, Arcana and Population, the last tick's reports of Culture, Factions and Conflict, and its own last report.
- **Not read:** Continuity does not read the files: they are not in its minimal set, and its tools refuse the folder. Continuity gets the reports of the pass in its packet. The index ignores the folder.
- **Access:** a domain agent reads all of them and writes none (§8.4, §12). The app writes them and they are committed with the next commit of the main folder.

---

## 8. Contracts

### 8.1 Brief for a domain agent

| Field | Content |
|---|---|
| `role` | The id of the agent's domain (`environment`, `arcana`, `population`, `economy`, `culture`, `factions` or `conflict`); the first key of the brief. The shared Explore prompt reads the domain from it |
| `mode` | `tick` or `explore` |
| `period` | Date range, or none for a zero-time call |
| `mandatory` | Items the agent must apply, each with id, text, `about`, and the canon lines it replaces |
| `inbox` | All pending items addressed to this agent |
| `open_threads`, `last_tick_digest` | From `state.yaml` |
| `world_notes` | The whole of `world_notes.md` |
| `dossier.own` | Paths of own entity files, at most 25, each with a reason |
| `dossier.foreign` | Index summaries of foreign entities, each with the `as_of` date of its file, and at most 4 paths |
| `recently_ended` | Relevant tombstones from the last 5 ticks |
| `revision` | Filled in a narrow call: errors to fix or items to apply |
| `question`, `date` | Explore only |
| `answers` | Explore only, in the agent's first call, when an agent was asked before this one: the answers of those agents, each with its `role` and its `answer` |
| `paused` | Explore only: `true` when the call may not write, because a step is paused (§10.6) |

### 8.2 Brief for Continuity

| Mode | Content |
|---|---|
| `audit` | The packet (§9.1), and `world_notes` |
| `preflight` | `text`, `kind` (`instant`, `timed`, `permanent` or `answer`), `about` with the status of each entity, `date`, for an answer the Inquiry's `question`, and `world_notes` |

### 8.3 Report of a domain agent

The report is the agent's final message: one JSON object. Its JSON schema is fixed in code and sent with every request as the required output format, so the model must return an object of that shape. The app checks the object again against the same schema, then against the rules below that a schema cannot express (ids, dates, the period, who may receive a request). An invalid report gets one request to correct it. The schema that is sent leaves out the keywords the API does not accept (`minimum`, `maximum`, `maxItems`, a `minItems` above 1, length limits); the app's own check uses the full schema, so those limits still hold and a breach gets the same one correction. The same applies to the schemas of the Chronicler model's answers.

| Field | Content |
|---|---|
| `headline` | One line of at most `Limits.headline_chars` (140) characters; the prompts ask for `Limits.headline_prompt_chars` (120), so a small overshoot passes: the most important thing that happened in the domain, or that the period was quiet. It may be empty only in a call that is not a tick call. |
| `report` | Free text of at most `Limits.report_words` (1000) words: what happened in the domain during the period, the most consequential first, with dates. It carries the figures that moved, and an entity's trait where the trait shaped what happened. It is never empty. In a second call of the tick it is a short correction (§7.11). |
| `entities` | The ids of the entities the report is about, each listed once. Each must be an active entity, a tombstone or an entity file written in the same call. |
| `inbox_done` | Answers to inbox items: `id`, `result` (`done` or `rejected`), `note` |
| `inbox_out` | Requests: `to`, `kind`, `about`, `when`, `text` |
| `schedule` | Entries with `date`, `about`, `what`; a `date` must be after the period end |
| `shared_proposals` | Entries with `target` (`canon` or `technology`), `text`, `reason`. Also used to ask for a revival. |
| `inquiries` | Entries with the `question` and the `boundary` id it touches |
| `log` | Every assumption and problem. Tags: `[contradiction]`, `[high]`. |

There are no events, no event ids and no importance. The `headline` and the `report` must be understandable alone, because other agents, the Continuity agent and the Chronicler model see nothing else of the call's account of the period. A request in `inbox_out` has no `urgent` mark and no `source`; the app fills the source (§7.6).

There is no `needs` field. What an agent lacked is known from its read log.

### 8.4 Tools and file access

A sub-agent reaches files only through three tools, and a domain agent has three more, `list_files`, `touch_files` and `replace_in_files`; `read_files`, `write_files`, `touch_files` and `replace_in_files` work on batches. All paths resolve inside the world folder in the agent folder, so an agent sees its own writes. A path outside the role's policy is refused with an error result the agent can react to. The tool schemas are strict, so every tool input matches its schema.

| Tool | Behaviour |
|---|---|
| `read_necessary_files` | Returns the role's minimal set in one result. The app inserts this call and its result into the conversation at the start of every call; the agent does not choose whether to call it. The inserted result leaves out `world.yaml` and `canon/general.md`: they are in the system prompt (see Prompt cache below). A call by the agent returns the whole set. |
| `read_files(paths)` | Returns `{files: {path: text}, errors: {path: reason}}` for the paths given. Each path passes the role's policy and the world-folder check on its own: a path that fails appears in `errors` only and the others are returned. At most `Limits.tool_batch_files` paths per call; there is no limit on the number of calls. |
| `list_files(folder)` | Domain agents only; Continuity does not have it. `folder` is one of the seven domain folders; any other value is an error result. Returns one line per active entity file of that folder, `<path> | <name> | <type>`, sorted by path, or `(no files)` for an empty folder. A file whose frontmatter cannot be parsed is listed by its path alone. The folder is read from the agent folder, so a file the agent wrote in the same call is listed. Archived files are not listed. A listing is not a read: it is not written to the read log and does not make a file a seed (§10.4). |
| `write_files(files)` | Writes a batch of whole files, each `{path, content}`, inside the role's write area. The batch is all or nothing: the app checks every entry first (path, write area, content is a string, no path twice, the distinct-file cap of a revision or Explore call counted over the whole batch, no writes in a preflight call) and writes nothing if any entry fails; the error names every bad entry. At most `Limits.tool_batch_files` files per call. |
| `touch_files(paths)` | Domain agents only. Sets `as_of` to the period end in each entity file the role may write and that needs no other change; only that line of the frontmatter changes. A write is not all or nothing: each path succeeds or fails on its own (path outside the write area, file missing, not an entity file, distinct-file cap of a revision or Explore call, no writes in a preflight call or a paused step). The result is `{ok, succeeded: [path], failed: {path: reason}}`, with `ok` true when nothing failed. At most `Limits.tool_batch_files` paths per call. A touched file counts as written. |
| `replace_in_files(edits)` | Domain agents only. Each edit is `{path, old_text, new_text}`; `old_text` must occur exactly once in the file. The edits of one file apply in order and are all or nothing for that file; each file succeeds or fails on its own, with the same reasons as `touch_files` plus an edit whose `old_text` is empty, missing or not unique. The result has the shape of the `touch_files` result. At most `Limits.tool_batch_files` distinct files per call. A changed file counts as written and is linted like a file written with `write_files`. |

In an explore call (§8.6) `list_files` also accepts `chronicle`, which lists the chronicle entries by path, and `_archive/<the agent's own folder>`, which lists the agent's archived files as `<path> | <name> | <type>`. The match is exact: no other path, no other role's archive and nothing with `..`, a backslash or a leading `/` is accepted, and any other path is refused. In any other call both are refused.

Minimal set:

- **Domain agent:** `world.yaml`, `canon/general.md`, its own canon file (if its domain has one), its technology files (§7.4), all the observations files that exist (§7.10), all the report files that exist (§7.11), the files in `dossier.own` and the paths in `dossier.foreign`.
- **Continuity:** `world.yaml`, `canon/general.md`, `technology/general.yaml`, and the canon files (of the domains that have one) and technology files of the domains that changed.

Prompt cache. A request has three cache breakpoints:

1. The end of the system prompt, with a lifetime of `PROMPT_CACHE_TTL` (one hour, in `config.py`). The tools come before the system prompt and are cached with it.
2. The end of a second system block that holds `world.yaml` and `canon/general.md`, rendered like the inserted result and with the same lifetime. They change rarely, so a call finds them cached even when the call of the same role before it was a tick ago. They are not repeated in the inserted `read_necessary_files` result.
3. The end of the conversation, with the default lifetime of five minutes. It moves forward with every request, so each request of a call reads the whole conversation before it from the cache. This holds after the first request and after turns that only read, not only after a `write_files` batch.

The brief and every file that changes from tick to tick come after breakpoint 2, so a change in them does not invalidate it.

Policy:

| Role | May read | May write |
|---|---|---|
| Domain agent | Its minimal set, any active entity file of any domain, every observations file and every report file; in an `explore` call also the chronicle entries (`chronicle/<x>.md`) and the archived files of its own folder (`_archive/<its folder>/<x>.md`) | Its own folder, its own technology file, its own observations file; no report file |
| Continuity | All canon, all technology, any active entity file, `_archive/`; no observations file, no report file | `canon/`, `technology/general.yaml` |
| No sub-agent | `world_notes.md` (its text is in the brief), `state.yaml`, `inbox.yaml`, `index.yaml`, `ticks/`, `chronicle/` (except in an explore call, as the row for a domain agent says), `genesis/` | Anything else |

Read log:

- Every path read through `read_files` outside the minimal set is recorded in the pass record under its call, with the path and its class: own, foreign, canon, technology or archive. A path that failed to read is not a read: it is kept as a failed read and goes to the log (§17.1) and the Debug view (§17.6).
- The log of each call is part of Continuity's packet.
- Entity files an agent read beyond its minimal set become seeds for its next dossier (§10.4).

Limits enforced by the tools:

- An `explore` call may write at most 5 files; a `revision` call has no file cap.
- A call is stopped after 50 model turns without a report. This is a guard against a looping call, not a limit on reading: one turn may hold many reads, and a whole `write_files` batch is one turn. A rejected batch costs a turn like any other request, so the error text names every bad entry to keep retries short.
- Text that an agent has written leaves the conversation. After a `write_files` batch succeeds, the app replaces the `content` of each entry in the recorded tool call with a short note that gives its length and says to read the file; the paths stay. The change is made before the next request, so the cached beginning of the conversation is unchanged. The file is on disk, and the agent can read it back. A rejected batch keeps its text, because the agent has to correct it.
- Every request of a call is logged on one line of the application log: the role, the turn, the fresh, cache-read and cache-written input tokens, their sum and the output tokens.
- Every tool call that is refused, and every file of a batch that fails (`read_files` errors, `failed` of `touch_files` and `replace_in_files`), is logged as one warning of the application log: `tool error <call> tool=<tool> [path=<path>] reason=<reason>`. A refused `write_files` batch is one line with the error text, which names every bad entry.
- An answer that the model cut off at the token limit (a stop reason of `max_tokens`) is asked again, and so is a tool call cut off in the middle; nothing of a cut-off tool call runs, and its half-written input leaves the conversation, as the text of a written file does; so does the text of a cut-off report, which a one-line stub replaces before the model is asked for the whole report again. A call of a domain agent has the limit `Limits.domain_max_tokens` (32000) on one answer, so that a write of several files is cut off rarely. A session counts these cut-offs over its whole life, across corrections included. When the count passes `Limits.cut_off_retries` (2), that is, at the third cut-off, the call fails with the reason `cut_off`.

### 8.5 Rules for every domain agent

- Start from the minimal set. Read further only when the task needs it; every read is recorded.
- Write only through `write_files`. The app makes the commit.
- Follow the world notes in the brief wherever they apply, such as when naming something new.
- Treat mandatory items and the reports of earlier agents of this tick as fixed. If such a report contradicts the agent's files, follow the report and log `[contradiction]`.
- State only facts of its own domain. Take foreign facts from their owner's file; a foreign figure comes from the owner's observations file (§7.10), never from a summary.
- Write no current figure into an entity file (§7.1). Rewrite the agent's own observations file in every tick call (§7.10).
- Use only technology that is listed.
- Scale change to the length of the period. A quiet period is a valid result; for a span of days it is the usual one. Date everything in a report in the fixed form and spread what happens through the period.
- Leave every file in `dossier.own` current.
- Raise an Inquiry only for a fact that only the user can give. Decide everything else. Leave out what `world.yaml` forbids.

### 8.6 Call kinds

| Call | For | Limits |
|---|---|---|
| `tick` | Normal simulation of a period | — |
| `tick` with `revision` | Fixing lint errors, applying an audit correction, a second call for the requests the Chronicler model chose, applying an Inquiry answer. The period is already simulated. | At most 3 files |
| `explore` | Adding description of the present state so a question can be answered | At most 5 files. No status changes or technology changes, no new entity files, and no change to `links`, `ongoing` or `as_of`. In the agent's observations file it may change one line and not the header (§7.10); the file counts as one of the 5. |
| `audit` | Continuity, at the end of every pass | — |
| `preflight` | Continuity, before a decree or Inquiry answer reaches the agents | No write tool |

What a call may read is decided by the call kind it was built as, for the whole call: an `explore` call that is later asked for a revision keeps its chronicle and archive reads. A call may also be built read-only, as when a step is paused: its `write_files` fails at once with "A step is paused: this call may not write." and nothing is written, not even the agent's observations file.

For an `explore` call the app picks the files an agent is handed from the question, by code: the agent's own active entities whose id, name or alias occurs in the question as whole words, ignoring case, then its own entities linked to or from those, at most `Limits.dossier_own`; and the summaries of foreign entities that occur in the question, with at most `Limits.dossier_foreign_paths` of their paths.

### 8.7 Precedence and conflicts

When two sources disagree, precedence is: `world.yaml`, then canon and decrees, then the owner of the fact, then the earlier agent in the tick.

| Conflict | Caught by | Outcome |
|---|---|---|
| Two agents write one file | Cannot occur: `write_files` refuses paths outside the role's write area | — |
| Two agents create the same thing | Duplicate guard in the lint | The second agent links to the existing entity |
| Two files state one fact differently | Continuity | The owner's version stands; the other agent revises |
| A later agent disputes a statement of an earlier report | Its `[contradiction]` log line | The report stands for the tick; Continuity rules |
| An agent breaks canon, a decree or `world.yaml` | Lint or Continuity | The agent revises |

---

## 9. Continuity

Continuity rules on what is wrong and who must fix it. It never edits an entity file or a domain technology file.

### 9.1 Audit

Input is the packet, built by the app and delivered as the brief:

- the changes since the pass began, limited to entity folders and technology files (observations files are not in it), grouped by call, with each call's mode and period;
- per call: mandatory items, the headline and the report, inquiries, tagged log lines, shared proposals and the read log;
- pending inbox items;
- index records for the entities touched, the entities they link to and the tombstones they reference;
- mechanical findings: expired canon lines, canon lines whose entities have all ended, tombstone ids in changed text, requests unanswered for 3 ticks, pinned lines, violations carried over.

Continuity starts from its minimal set. It opens an entity file only when a change cannot be judged from the diff, and an archived file only to rule on a revival.

Violations:

- A break of `world.yaml`, including more magic than the magic level allows.
- A contradiction of a canon line in force.
- Use of a technique that is not listed, by someone not in its `known_by`, or without its `requires`.
- A new technique that does not follow from its `requires`, or a foundation in a domain technology file.
- A fact stated outside the agent's domain, or against the owner's version.
- A current figure (headcount, price, output, army size, share, rate) in the `summary`, `traits` or body of a changed entity file. The fix removes the figure from the file; Continuity does not read observations files (§7.10).
- A change in an earlier agent's domain with no request.
- A mandatory item that does not show in the changes of an agent it was given to.
- An ended entity acting.
- The impossible: numbers that do not add up, an age no one reaches, places that do not connect, a date outside the period.
- Change out of scale with the period.
- A zero-time call that changes something its mandatory items do not call for.
- An `explore` call that adds anything other than description of the present state.
- An ending whose lasting consequences no surviving file records.

Observations files (§7.10) are not audited and are not in the packet.

Not violations: a mismatch covered by a pending request, a file with an older `as_of`, an unusual event that no rule forbids, reading beyond the dossier.

A late boundary trip is reported, not ruled on.

Writes in an audit:

- canon lines for the timed and permanent decrees and the Inquiry answers among the mandatory items, with the lines they replace deleted;
- accepted canon proposals and foundations;
- deletions of expired and orphaned lines, and pins;
- merges that keep each file within its cap.

A claim in a report that the files or canon contradict, with no file at fault, is not a violation; Continuity writes it into the verdict's `notes`, and the end-of-tick call reads the notes.

Verdict fields: `result`, `violations` (agent, file, rule, version that stands, fix), `mandatory`, `proposals`, `revivals`, `canon_changes`, `inquiries` (each with the `agent` whose call crossed the boundary, and the `boundary`), `pending`, `notes`.

After the verdict, the app gives each violation one revision by the named agent, at most 3 per tick. A violation still open is carried to the next tick as an inbox item and pinned in canon at the next audit.

### 9.2 Preflight

Run before any agent sees a decree or an Inquiry answer. It writes nothing. A conflict only with canon lines whose source is `imagined` is no conflict: the status is `accepted`, and the audit replaces those lines (§7.3).

| Status | When | What follows |
|---|---|---|
| `accepted` | No conflict | The agents receive the text as a mandatory item |
| `declined` | It contradicts `world.yaml` | The decree is refused, and the user is told why in the message |
| `unclear` | The text cannot be read as a definite statement of what is true: it is a question, it hedges between alternatives, or it does not say what it is about | The user's text is sent back with `notes`, Continuity's one-sentence explanation (§10.5, §10.9) |
| `needs_confirmation` | It contradicts a canon line in force or the technology files, or has an ended entity act | A confirmation choice block (§10.5). The chosen text is preflighted again. The conflicting lines named in `conflicts` are replaced in the next audit. |

A preflight verdict carries `status`, `conflicts` (canon line ids and short descriptions of the other conflicts) and `notes`, which explains a `declined`, `unclear` or `needs_confirmation` status in one or two sentences. The decree cap is not a preflight finding; the app checks it in code (§10.5).

Not conflicts: changing the present state of something, defining what an open boundary leaves undefined, and openly introducing a new entity or technique. Relying on an unlisted technique without introducing it is a conflict.

---

## 10. Processes

### 10.1 One agent call

1. The app commits its own pending changes to `master` and notes the commit.
2. In the agent folder it creates the call branch at that commit, with a clean tree.
3. It builds the brief and the conversation: the role's system prompt (an explore or preflight call has a prompt of its own instead) followed by a system block with `world.yaml` and `canon/general.md`, the brief, then the inserted `read_necessary_files` call and its result (the rest of the minimal set).
4. Tool loop. The agent reads and writes through its tools until it returns its report.
5. The app commits everything in the agent folder to the call branch as one commit.
6. The app checks that `master` has not moved, then lints the difference between `master` and the branch.
7. On a failed lint the agent gets up to `Limits.lint_revisions` (3) revisions, each continuing the same conversation with the errors, on the same branch. If the lint still fails, only the passing files are merged and the failure is noted. The exception is a tick call whose observations file still fails (§7.10): it fails outright (§10.10, reason `observations`).
8. The app files the report: it stores it in the pass record, writes or extends the agent's report file (§7.11; not in a zero-time pass) and merges its requests, answers and schedule entries.
9. The app squash-merges the branch into `master` as one commit, rebuilds the index, parks the agent folder on `master` and deletes the branch.

Commit subjects start with the world in brackets and take their summary from the call's headline, or, when the headline is empty, `quiet period.` (`correction.` for a revision call): `[valdoria] T37 431-06-30 | Economy: Grain crisis in Karth.`

A call that fails outright is handled by §10.10.

### 10.2 Every prompt

1. **Lock.** A lock file in `.git/chronicler/` makes a second app process on the same world refuse to open it. The lock is taken when the World screen opens and released when it closes.
2. **Guard.** Fetch the remote, if any. `master` must be at the latest live `P-` tag, locally and on the remote when there is one, with a clean tree and no call branch left over. Otherwise the unfinished work is tagged `abandoned/<hash>` and the repository is reset to the tag. Commits the Chronicler did not make are never discarded; they block the prompt.
3. **The action.** The user picks the action on the World screen (§17.3); nothing typed is routed by a model.

| Action | Handling | Model call before the agents |
|---|---|---|
| Observe, span given | Step of that span | None |
| Observe, span left to the Chronicler | Step; the span is chosen first | Span choice |
| Intervene | Intervention: the text is the decree, the span its step | Intake; span choice when the span is left to the Chronicler |
| Explore | Explore (§10.6) | Explore path choice |
| Undo | Rewind (§10.7) | None |
| A choice in an Inquiry block | Answer to the Inquiry (§10.9) | Preflight |

While `paused` is set, the World screen offers only the Inquiry block, Explore and Undo; Explore then runs read-only: the agents answer from what is recorded and may not write (§10.6).

**Span.** The user enters years, months and days, as whole numbers (§17.3). A span with every part zero or empty is never valid. A span left empty is chosen by the Chronicler model. The span of a step is at least 1 day and at most 1,000,000 years in every world (`Limits.span_min_days`, `Limits.span_max_years`). Either way the span is checked before anything runs; a span above the longest is refused with "The time span is too long" and nothing runs.

**Span choice** is one Chronicler model call with a structured answer `{years, months, days, reason}`: short during an important war, long in quiet times. A chosen span outside the limits is clamped to them by the app. It is given `world.yaml`, `world_notes.md`, `state.yaml`, `canon/general.md`, the last two chronicle entries and, for an Intervention, the decree text.

**Intake** of an Intervention is one Chronicler model call with a structured answer: whether the text is a decree, a note or both ("Karth's king dies, and from now on name towns in the old tongue"); for a decree its text, kind (instant, timed, permanent), `until` and `about`; for a note its text and the id of any note it replaces. Notes are written first, by code (§10.11). Text that is only notes is written as notes, and the step then runs as an Observe of the same span. Intake is given the same files as span choice and the note caps (§7.9).

### 10.3 Step

The span is the user's, or the Chronicler model's when the user left it empty (§10.2). The World screen shows which: "Choosing time span duration" until the span is known, then "Generating the chronicle for next <span>" (§17.3).

A step is one tick covering the whole span; the span is never split. Agents scale change to the length of the period (§8.5), whether it is a day or a century.

The tick:

1. **Start.** Open the pass record. Rebuild the index, which archives ended entities and restores approved revivals. Move due schedule entries to the inbox. Commit.
2. **Agents 1–7 in order.** For each: build the dossier and the brief, run the call (§10.1), and pause if the report lists an Inquiry (§10.9).
3. **Second calls.** An agent that runs later may write a request to an agent that ran earlier.
   - The choice. When this tick's agents wrote any such request, one Chronicler model call gets those requests (`id`, `from`, `to`, `about`, `when`, `text`), the headlines of this tick's reports and the limit. It returns the ids of the requests that must be applied in this tick: those without which the earlier agent's files would be wrong about what exists or who is in charge when the tick ends. It may return only offered ids, each once; an answer that breaks this is sent back once.
   - The calls. The app calls each earlier agent that has a chosen request once, in pipeline order, as a `revision` call with the chosen requests in its brief, for at most `Limits.followups_per_tick` (3) agents and within the ceiling.
   - Offered again. A request is offered to the choice once per tick. After a late boundary trip (§10.9) the tick is reset to before the named agent, which undoes every second call, so the choice is made again for every pending request.
   - What waits. A request that was chosen but whose second call did not happen, because the call failed or the tick paused, waits for the next tick like one that was not chosen. So do a request written during a second call, a request not chosen and a request beyond the limit: they stay pending, and in the next tick they appear in the earlier agent's brief and their entities enter its dossier. With no request, there is no call.
4. **Audit.** Build the packet, call Continuity, merge its branch, record the verdict and apply it (§9.1).
5. **End.** The Chronicler model reads this tick's reports (each with its entity ids and its corrections) and the verdict notes, writes the tick digest and open threads and copies texture lines from the reports; the app advances `date`, ages the texture pool and commits.

After the tick: the Chronicler model writes the chronicle entry; the app checks `facts_used`, tags `P-NNNN`, pushes when there is a remote, and shows the narrative as the message's response.

Call limits, enforced by the app:

| Call type | Limit |
|---|---|
| Scheduled calls | 8 per tick, 7 without magic |
| Second calls | 1 per agent, 1 round, 3 per tick (`followups_per_tick`) |
| Revision after the lint | 1 per call |
| Revision after the audit | 1 per violation, 3 per tick |
| Inquiries | 2 per step; extra ones are deferred |
| Ceiling | 16 sub-agent calls per tick; remaining work is carried to the next tick |

### 10.4 Dossier rule

Candidates for an agent's own files, in order, up to 40:

1. Seeds: entities named in mandatory items, in the agent's pending inbox items, and own entity files it read beyond its minimal set in its last call.
2. Own entities with a non-empty `ongoing` list.
3. One hop of links from the seeds.
4. Own entities in the regions of the entities listed in this tick's earlier reports.
5. Entities changed in the last 3 ticks.
6. Own entities listed in the latest report of any agent, its own included. This rule matters mostly across ticks: within one tick, rule 4 usually picks the same entities first, because they lie in the regions of the entities of this tick's reports.
7. Own entities with the oldest `as_of`, to fill the remaining slots.

The first 25 candidates are delivered as `dossier.own`; 4 of those slots are reserved for rule 7. When more qualify than fit, the files left unattended longest go first. Each file comes with its reason; for rule 7 the reason states how long ago the file was current, and the agent applies change for that whole gap.

Foreign entity files an agent read in its last call are the first choice for the 4 paths of `dossier.foreign`.

With E active files in a domain, every file is revisited within E/4 ticks at worst.

### 10.5 Intervention

An Intervention is a Step with one addition: the decree is preflighted, then given to the agents as a mandatory item.

| Kind | Canon | Ends |
|---|---|---|
| Instant | No line | With its step's tick. Its effects live in entity files. |
| Timed | Line with `until` | When the date passes |
| Permanent | Line without `until` | When a later decree replaces it |

1. Take a decree id. The kind, `until` and `about` come from intake. The span is the user's or the span choice's (§10.2); it is never zero.
2. Run preflight (§9.2):
   - `accepted`: continue.
   - `declined`: the decree is refused; the message says why, and nothing is tagged.
   - `unclear`: the Intervene input returns with the user's text and Continuity's `notes` as the error; nothing is tagged.
   - `needs_confirmation`: the **confirmation block**. The Chronicler model writes a brief of at most 3 sentences on the conflict, ending with a specific question about what the user means, and three answers of at most 200 characters, worded in world terms: options 2 and 3 are versions of the decree that settle the conflict in two different kinds of reconciliation (both are true, a narrowed scope, a shift in time, or a replaced fact) and carry the world's flavor, and may add a name or detail since the user reviews and chooses among them (the brief stays neutral and free of new facts, as does option 4); option 4 means "the decree is withdrawn and time simply passes". Option 1 is the user's own text, which cannot be empty. Options 1–3 replace the decree's text and go through preflight again, once; a second `needs_confirmation` or an `unclear` returns to the same block with the error. Option 4 drops the decree and runs the step as an Observe of the same span.
3. **Decree cap.** For a timed or permanent decree, when `canon/general.md` already holds the cap of standing decrees, a choice block asks which one this decree replaces. It is built by code, with no model call: the brief names the cap, options 2–4 are the three standing decrees sharing the most `about` ids with this one (ties to the earlier line), each shown by its text, and option 1 is the user's own text naming a decree. The user's text is matched to a decree id by code (an id such as `d-4`, or a unique substring of one decree's text); no match returns to the block with an error.
4. Run Step with the decree as a mandatory item of its tick.

**Order of the calls.** Intake, then preflight and any confirmation block, then the decree cap, then span choice when the span was left to the Chronicler (it is given the final decree text), then the note and the decree commit, then the tick. When the user picks option 1, 2 or 3 of a confirmation block, intake runs again on the chosen text, so `kind`, `until` and `about` follow it; its note part is ignored, since the note came from the original text. `until` is an absolute date chosen by intake from the current date. Nothing is committed before every block is settled: a declined or unclear decree drops the note too, and nothing of the prompt remains. Option 4 keeps the note and runs an Observe.

A mandatory item lives for one tick. The audit of that tick writes its canon line, and agents meet it in canon from then on.

There is no zero-time decree. A decree always comes with a span of at least the shortest step.

There is no cancel. A decree stays in force until its date passes or a later decree replaces it. The user can also Rewind the prompt that issued it.

### 10.6 Explore

No time passes. The user's text cannot be empty.

**Clarification.** When the Chronicler model cannot tell what the request is about, it may ask the user one question instead of choosing a path. The user's reply and the original text then go to the path choice once more, which may now take a path or answer `unclear`, but may not ask again. On `unclear`, the message ends with the Chronicler's one-line explanation and the World screen returns to Next actions; nothing is recorded in the repository.

Otherwise the Chronicler model takes the first path that fits.

| Situation | Path |
|---|---|
| The question touches an open boundary | Say it is not established and that the user can settle it by stating it |
| The question asks what will happen | Say that only the passing of time will tell |
| Anything else that the world can answer | Ask one or two domain agents |

A question about the past that no file answers is answered by an agent, who says that it is not recorded. No path reads the tick-by-tick records.

**Ask.** The Chronicler model names the owner of the kind of fact asked, and a second agent only if the question plainly needs two. Never more. The owners are listed in pipeline order, and Arcana is not an owner in a world without magic.

1. Open a zero-time pass. Call each agent in `explore` mode (§10.1), in pipeline order.
2. The agent's dossier is picked by code from the question (§8.6). The agent finds more with `list_files` and `read_files`; in an `explore` call both also reach `chronicle/` and the agent's own `_archive/` folder.
3. The agent writes the answer in `report`, from what is recorded. A past that is not recorded is answered as not recorded; it is never invented. It may add missing detail of the present under the `explore` limits (5 existing files of its own, nothing moves), and change one line of its observations file. A second agent is given the first one's answer in `answers`.
4. If a file changed: audit as for any pass, with one revision and a second audit after it; then commit, take a prompt number, tag and, with a remote, push. The pass record is written; no report file is (§7.11), because the pass takes no time.
5. If no file changed: `master` returns to where it was. There is no audit, prompt number, tag or pass record, and the message takes no prompt.
6. On failure (an agent that fails twice, or a second failed audit): reset local `master` to where it was before the question and tell the user that the question could not be answered. Nothing was pushed.
7. While a step is paused the same path runs read-only: `write_files` refuses every write, the observations file included, and nothing changes. The input of the answer says that a step is paused, and the reply says so.

**The reply.** One Chronicler model call without tools (`explore_answer`) is given the question, the agents' answers and the text that was newly added, as code reads it from the changes (the lines of each changed file that the file before the question did not have). It writes the reply in the world's voice and the user's tone, says what is not recorded, and marks the new detail as newly established. The tone guideline opens its input, as in the chronicle call.

### 10.7 Rewind

Rewind undoes the last state-changing prompt. It is all code. The user starts it with Undo, after confirming the dialog "This action will erase the previous step progress. Are you sure?".

1. The target is the highest live `P-` tag.
2. If any commit between the previous tag and the tip is not the Chronicler's, stop and report.
3. Tag the tip `rewound/P-NNNN` and, with a remote, push the tag.
4. Reset `master` to the previous live tag and, with a remote, force-push with lease.
5. Remove the messages of the undone prompt and every later message from the Chronicle panel (§17.4).
6. Report what was undone, the date the world is back at, and the number of commits.

- Repeated Rewind walks back one prompt at a time.
- Rewinding an Inquiry answer returns the step to its paused state.
- Rewinding a prompt that paused a step abandons the step.
- Genesis cannot be rewound; Undo is not offered when the only live tag is `P-0001`.

### 10.8 Genesis

Genesis runs from the New world screen (§17.2). Nothing is written to disk until the user confirms the world sheet; Back abandons it.

1. **Premise.** The user enters the world's name, a description and optionally one map image, which the Chronicler model receives as vision input. The name must not be empty and its world id (§5) must not be taken by an existing world in the worlds home. The premise may name a known world, say that the world copies one (a copy is a known world: it keeps every feature of the original, invents nothing and differs only where the user says), or describe a completely new imaginary one. The name is only a label: no Genesis call is given it, and it never decides which world this is or what the world holds. The calls read the description alone; the app puts the name into the sheet and into `world.yaml` in code. Each characteristic is set by the first that applies: what the user says; for a known world, what is known of it; the default (such as the standard calendar); what the Chronicler model imagines. The tone is not part of this order and not part of the premise: it is the user's tone setting (§17.8), whatever it is when the call starts. Its guideline (§11) is loaded into the conversation of the Genesis call that writes the prolog, so the prolog follows it.
2. **Questions.** The Chronicler model may ask the user up to three questions about the world, one at a time, each only after the previous answer. It asks when the request is unclear: when the description can be read in ways that give different worlds, or leaves out what the world cannot be built without; it does not guess then. Otherwise it may ask fewer, or none. The app counts them and stops at three. A legitimate example: "Does magic exist in this world, and how common is it?"
3. **World sheet.** The Chronicler model fills the sheet: name, magic level, magic notes, prolog, world notes, Imagined details and calendar (months, days per month, seasons, starting date). Imagined details are for custom worlds only (a known world gets none): short statements of what Genesis invents beyond the user's words (regions, peoples, features, institutions, customs), each one line of at most `canon_line_chars`, at most `Limits.imagined_items`. They never contradict the user's words and never answer or hint at an open boundary; the Genesis audit checks that. The sheet screen shows them so the user can reject any of them with Deny and "Things to change", which is binding. Magic notes and world notes may be empty. The calendar is the standard one unless the user specified another or the known world has its own. The standard calendar has the twelve months January to December with their usual lengths (February has 28 days; there is no leap rule, §5) and four seasons: Winter (December, January, February), Spring (March, April, May), Summer (June, July, August) and Autumn (September, October, November). The user confirms or denies the sheet.
4. **Changes.** On deny, the user writes "Things to change" and may also change the description and the map (never the name); the text may be empty when one of those changed. The Chronicler model may ask up to three more questions, then fills a new sheet, and step 3 repeats. There is no limit on rounds.
5. **World files.** On confirm, the Chronicler model makes the world call. It writes `world.yaml` from the sheet (magic, notes and calendar exactly as confirmed; it writes no `name`, which the app adds, plus the start date; not the prolog, which only chronicle entry 0 holds), the first `state.yaml` and the seven technology files (the Arcana file is an empty list in a world without magic); the app writes `world_notes.md` from the sheet's world notes. Whatever the premise, answers and sheet leave unsaid, it decides. For a known world it writes what it knows of that world at the starting date, within the same caps; what does not fit is not technology and is left for agents to establish later.
6. **Domain files.** The Chronicler model then makes one call for each domain, in the order of the agents: Environment, Arcana, Population, Economy, Culture & Religion, Factions, Conflict. In a world without magic the Arcana call is not made and the app writes an empty `canon/arcana.md`. Each call is given the premise, the questions with their answers, the changes and the sheet; `world.yaml`, the technology files and every canon and observations file written so far, in full; and one row per entity written so far (id, name, type, folder, region and summary). It writes its canon file (not Population and Conflict, which have none), its first observations file (§7.10), dated the start date, and the starting entity files of its own folder, the most important for the world first, at most `Limits.genesis_entities` (40). A link in an entity file points to an entity that an earlier call or the same answer wrote. Canon holds only what stays true (§7.3); figures go to the observations, and an entity file holds no current figure (§7.1). One last call writes `canon/general.md`: the world lines that no domain file holds, the open boundaries and an empty Decrees part. Each answer may hold only the files of its call, and a file that fails its check is sent back once with the error. Genesis calls use `Limits.genesis_max_tokens`; a Genesis call that fails is run once more, and a second failure stops Genesis. No domain agent is called during Genesis. From the first step on, each file belongs to its domain agent. While a domain call runs, the screen shows the waiting text of that domain (§17.2).
7. **Repository.** The app creates the world repository and its agent folder (§6) and writes the files.
8. **Checks.** The app validates and lints everything written: schema, calendar, dates, canon caps, paths, and that `world.yaml` matches the confirmed sheet (Imagined details excluded: they are not a `world.yaml` field). Every id in a technology `known_by` and every id in the `about` of a canon line must have an entity file; the check goes by ids, not folders. Continuity then audits the starting files once; the general canon was written last, so Continuity may itself move a canon line that sits in the wrong canon file, and it treats a canon line that fails the test for a line (§7.3) and a current figure in a starting entity file (§7.1) as violations. A failure of either gets one correction by the Chronicler model, which may also be given and change the observations file of the domain that owns a named canon or entity file, so that a figure moved out of canon lands there. If the files still fail, Genesis stops, the new repository is deleted, and the user returns to the confirmed sheet with the error.
9. **Record.** The premise, the image, the questions with their answers, every "Things to change" and the confirmed sheet, Imagined details included, are stored under `genesis/`; the Imagined details become canon lines with `(source: imagined)` and entity files. Sheets that were denied are not stored. The pass record is `ticks/P-0001-genesis.md`.
10. The app builds the index, writes chronicle entry 0 from the sheet's prolog, tags `P-0001` and, with a remote, pushes. The World screen opens; the first message in the Chronicle panel is the Genesis message, whose response is the prolog.

### 10.9 Inquiry

An Inquiry is raised only when the simulation needs a fact that only the user can give: the world leaves it undefined on purpose, and no rule lets an agent decide it. Large events that the rules allow are decided by the agents.

1. **Detection.** An agent lists the question in `inquiries` and leaves the matter out of its files and its report. Continuity reports late trips.
2. **Pause.** The app writes `paused`: prompt, tick, agent reached, the step's span, the question, its lead-up (the headline of each report of this tick so far, with the agent's name), the raising agent, deferred Inquiries and any pending instant decree. It commits, tags and, with a remote, pushes.
3. **Inquiry block.** The Chronicler model writes a brief of at most 3 sentences, ending with the question, and three answers of at most 200 characters each, worded in world terms like the brief:
   - option 1: the user's own text, which cannot be empty;
   - options 2 and 3: two different definitions of what is true;
   - option 4: what was about to happen does not happen and the matter stays undefined, said as a statement about the world, not as "veto".
   The brief and the options are stored only in the message log (§17.4).
4. **Answer.** While the answer is weighed, the World screen shows "The Chronicler thinks about Fate". Options 1–3 are a definition: it is preflighted (§9.2). `unclear`, `declined` or `needs_confirmation` returns to the same Inquiry block, with the same brief and options, and Continuity's `notes` as the error; `needs_confirmation` here does not open a confirmation block, the user rewrites or picks another option. Option 4 is a veto: what was about to happen does not happen and the boundary stays open; it is not preflighted.
5. **Resume.** The answer becomes a mandatory item. For a definition, the raising agent applies it in a `revision` call; for a veto, no call is made. The tick continues with the agents after it. The audit records the answer and, for a definition, resolves the boundary.
6. **Late trip.** Continuity names the `agent` whose call crossed the boundary and the `boundary`. After the answer, the tick is reset to the commit before that agent's call, which takes that agent's report file back with it, and re-run from there. [Open]

### 10.10 A call that fails outright

Four cases: the 50-turn guard stops a call, the report is still invalid after its corrections, the API fails after the SDK's own retries, or a tick call's observations file still fails the lint after the lint revisions (§7.10).

1. The call branch is discarded and the call is run once more from scratch.
2. If it fails again, the tick is discarded and the prompt is abandoned: local `master` is reset to the last tag, nothing is tagged, and the user is told which agent failed. The world stays at its date. When the tick had resumed after an Inquiry answer, the reset goes to the pause tag, so the step stays paused (§10.9).

The same applies to a failed audit call. A tick is never merged with an agent missing. A crashed application is not resumed: the guard of the next prompt (§10.2) abandons the unfinished work.

### 10.11 Note

The user states a standing wish that is not a fact of the world, in the text of an Intervene action. No sub-agent and no model call beyond Intake is made for it.

1. Intake recognises the notes and returns, for each, its text and the id of any earlier note it replaces. The app returns Intake's answer with the errors for its one correction (§10.10) while:
   - a note is empty, or longer than 200 characters;
   - `replaces` is not the id of an existing note, or two notes replace the same one;
   - the new notes without `replaces` would take the file over 30 notes. Intake then sets `replaces` on enough of them, wording each so that it keeps any earlier wish that should stand (a merge). The user is never asked.
2. The app writes the new version of `world_notes.md` in code. A replacing note takes the place and the id of the note it replaces; any other note gets the number above the highest in the file. Every note written has the number of this prompt as its source. Whitespace inside a text is reduced to single spaces.
3. The app commits it before the tick of the same prompt. The message's response confirms the notes in one line before the narrative, composed by the app: `Noted: <text>` for a new note and `Note n-NN replaced: <text>` for a replacement.

A note is part of the Intervene prompt that carried it and is rewound with it. There is no Note action of its own.

The note takes effect from the next call. It does not rename or rewrite what already exists; for that the user issues a decree.

---

## 11. Narration

The Chronicler model writes one chronicle entry per step, and the app shows it as the narrative.

- **Spine:** what the reports of the tick say drove the step, in order, the most weighty first, plus anything tied to open threads. The Chronicler model reads the reports with their corrections, not event lists.
- **Margins:** the smaller matters in the reports and flavour as background, about a quarter of the text, adjustable in `narration`.
- **Hindsight** is allowed only along a cause that a report states.
- **Narrator rule:** wording and order are free. Names, numbers and causes come only from reports and files.
- **Coloring:** light, sound, weather in season, gesture and the mood of a crowd need no source if they assert no name, number, cause or motive and nothing a later step could contradict. Coloring is never evidence and never goes into `facts_used`.
- **Scenes:** every matter that deserves it is rendered concretely, as many as the step needs; margins and long spans are summarised. A quiet step says what stayed the same and carries the texture pool.
- **Tone:** the user's tone setting (§17.8) names a guideline file `tone/Tone-<tone>.md`, outside `prompts/`; for `other` the guideline is the user's one-line note. When it has text, the app puts it before the chronicle input; the prolog follows the same guideline. The setting may change at any time, in any world; it applies to the calls that start after the change, and no world stores it.
- **Traits:** the app adds no traits to the chronicle input. A claim built on an entity's file cites the entity id in `facts_used`.
- The narrative never suggests the user's next action.
- World effects do not depend on narration. Agents record consequences whether or not they are told.

---

## 12. Document access

W = writes, R = always given or in the minimal set, r = may read through `read_files` (logged), — = never.
"App" is the code; "Chronicler model" is what the app passes into Chronicler model calls; it reads no entity, canon or technology file through tools, because it has no file tools at all.

| Document | Written by | App | Chronicler model | Domain agents | Continuity |
|---|---|---|---|---|---|
| `world.yaml` | Genesis, once | R | R | R | R |
| `world_notes.md` | App; text from Intake, and at Genesis from the sheet | W | R (every call) | R (text in the brief) | R (text in the brief) |
| `genesis/` | App, at Genesis | W | — | — | — |
| `prompts/` | Maintainer | R | — | — | — |
| `tone/` (in the application, not in a world) | Maintainer | R | — | — | — |
| `canon/general.md` | Continuity | R (lint) | R | R | R/W |
| `canon/<domain>.md` (five files; none for Population and Conflict) | Continuity | R (lint) | — | R (own, if any) | R (changed domains), r (others) / W |
| `technology/general.yaml` | Continuity | R (lint) | — | R | R/W |
| `technology/<domain>.yaml` | Owning agent | R (lint) | — | R per §7.4 / W (own) | R (changed domains), r (others) |
| `observations/<domain>.md` (§7.10) | Owning agent | R (lint) | — | R (all) / W (own) | — |
| `reports/<role>.md` (§7.11) | App | W | R (report text in the input of its calls) | R (all) | — (the reports of the pass are in the packet) |
| `state.yaml` | App | R/W | R | — | — |
| `inbox.yaml` | App | R/W | — | — (items in the brief) | — (items in the packet) |
| `index.yaml` | App | R/W | — | — (slices in the brief) | — (slice in the packet) |
| Own entity files | Owning agent | R (lint, index) | — | R (dossier), r (others) / W | r |
| Foreign entity files | Their owner | R | — | R (dossier paths), r (others) | r |
| `_archive/` | App | W | — | — (r in an explore call: its own folder) | r (revival) |
| `ticks/` | App | W | — | — | — (extract in the packet) |
| `chronicle/` | App, text by the Chronicler model | W | R (last 2) | — (r in an explore call) | — |
| `master`, tags | App | W | — | — | — |
| Call branches | App | Creates, commits, merges, deletes | — | Files only, through `write_files` | Files only, through `write_files` |

At Genesis the Chronicler model also writes the first version of `world.yaml`, canon, technology, observations, `state.yaml` and the entity files (§10.8).

---

## 13. Limits and budgets

| Item | Budget |
|---|---|
| Step span | 1 day to 1,000,000 years; never zero |
| Tick length | The whole span of the step |
| Entity body | About 200 words; the lint stops a body over `Limits.body_words` (225) |
| Summary | 200 characters |
| Dossier | 40 candidates, 25 own files delivered, 4 of them reserved for the oldest files, 4 foreign paths |
| Reads beyond the minimal set | Unlimited, all logged |
| Model turns per call | 50, then the call is stopped (a whole batch of reads or writes is one turn) |
| Files per `read_files` / `write_files` call | 40 |
| Traits per entity | 3 |
| Observations file | 40 lines of 200 characters; an explore call changes 1 line |
| Imagined details on a sheet | 40 items, at most 700 characters each |
| Report | Headline 140 characters (the prompts ask for 120); text 1000 words |
| Answer cut off at the token limit | 2 repeats, then the call fails (§8.4) |
| Genesis answer length | `Limits.genesis_max_tokens` (32000) tokens |
| Domain agent answer length | `Limits.domain_max_tokens` (32000) tokens |
| Tick digest / open threads | About 150 / 80 words |
| Canon | See §7.3 |
| Technology file | About 20 entries |
| World notes | 30 notes, 200 characters each |
| Texture pool | 10 items, 10 ticks each |
| Request left unanswered | 3 ticks, then a violation |
| `recently_ended` | Last 5 ticks |
| `explore` call | 5 files written |
| Explore | 1 clarifying question; 2 domain agents; for the whole pass 1 revision after the first audit, then a second audit |
| Genesis | 1 image, 3 questions before the first sheet and 3 after each denial, 9 calls for the files (world, 7 domains, general canon; 8 in a world without magic), 40 entity files per domain call, 1 correction after the lint and 1 after the audit |
| Choice block | Brief of 3 sentences; 3 generated options of 200 characters each |
| Confirmation block | 1 more preflight per chosen text |
| Status line | 7 ongoing items shown |
| Load world list | 5 rows visible before it scrolls |
| Ongoing events list | 5 lines visible before it scrolls |
| Window | Opens at 1200 × 800 pixels |
| Calls per tick | See §10.3 |
| Retry of a failed call | 1 |

---

## 14. Runtime requirements

- One computer. One application process per world repository, enforced by a lock file.
- Python with the official `anthropic` package, and git.
- An Anthropic API credential available to the application.
- Optionally, one remote per world repository, with credentials that work without a prompt. Only the application uses them: it fetches, pushes `master` and tags, and may force-push `master` for Rewind.
- PySide6 for the desktop application (§17). The application's own configuration (worlds home, models, limits, remote name) lives in a file beside the application, not in any world.
- The application reads and writes only inside the open world's repository, its agent folder and the worlds home listing (§6).
- The agent folder is created once at setup as a second worktree outside the main folder.
- Sub-agents have no credentials, no shell and no git. Their only reach is the tools of §8.4.
- A reasoning effort per role and per kind of Chronicler call, set in configuration. Each defaults to `low` (`DEFAULT_EFFORT`): the time of a tick is the time the model takes to write its output.
- A model per role, set in configuration. The design does not depend on forcing a tool call, which several current models reject.
- Every sub-agent output is JSON checked against a schema: tool inputs through strict tool schemas, and the final report or verdict through a JSON schema sent as the required output format. The chosen models must support structured outputs.
- Requests to the model are streamed: the application opens every request as a stream and takes the final message when it ends. The SDK refuses a long request that is not streamed, and a request with a large token limit (such as the one of Genesis, `Limits.genesis_max_tokens`) is long.

---

## 15. Division of work

Model calls. This list is closed: anything not on it is code.

| Call | Role | When |
|---|---|---|
| Domain simulation, revisions, second calls, `explore` | Agents 1–7 | §10.1 |
| Audit, preflight | Continuity | §9 |
| Intake of an Intervene text | Chronicler model | §10.2 |
| Span choice, when the user left the span empty | Chronicler model | §10.2 |
| Brief and generated options of an Inquiry block or a confirmation block | Chronicler model | §10.9, §10.5 |
| Explore clarifying question | Chronicler model | §10.6 |
| Choice of the requests applied in the same tick | Chronicler model | §10.3 step 3 |
| Tick digest, open threads, texture lines, the ongoing conditions shown in the status line | Chronicler model | End of each tick |
| Chronicle entry and narrative | Chronicler model | End of a step |
| Choice of Explore path and of the owners; the reply of Explore | Chronicler model | §10.6 |
| Wording of an Inquiry | Chronicler model | §10.9 |
| Genesis questions; the world files; for each domain its canon, observations and starting entity files; the general canon | Chronicler model | §10.8 |

Done by code: checking spans; writing `world_notes.md` from Intake's notes, with its numbering, sources and confirmation line; matching a typed decree reference; date arithmetic; the lock and the guard; every git operation; the order of agents and skipping Arcana; dossier building; brief and packet assembly; the tools and their policies; the read log; report validation; the lint; filing reports; inbox and schedule movement and the 3-tick rule; the second calls themselves (grouping, order, the limit); call limits; the index, archive sweep and revival moves; mechanical findings for the packet; applying the verdict's revisions; the `facts_used` check; counters; commit subjects; tags; Rewind; failure handling.

The user's replies to the system's own questions are choices in a choice block (§17.5) or text. Text that states a fact (an Inquiry answer, a confirmation answer) is judged only by preflight, which may find it `unclear`; text that names a decree to replace is matched by code; text that answers a Genesis or Explore question is read by the Chronicler model that asked it.

**Units.** Every model call starts its system prompt with the text for the user's measuring system (§17.1); this is the only text the application adds to a role's prompt.

**Generated options stay out of the record.** The brief and the three generated options of a choice block are stored only in the message log (`.git/chronicler/messages.jsonl`, §17.4), which no model reads. An option reaches an agent, a pass record, canon or a chronicle entry only when the user chooses it, and then only as the chosen text. Options not chosen, and Genesis sheets that were denied, never reach any model call or any file in the repository.

---

## 16. Open decisions

2. **Late boundary trips.** Resetting the tick to the raising agent's commit is the one exception to fix-forward (§10.9).
3. **Preflight rulings.** A decree may define what a boundary leaves open, and may introduce a technique outright, without confirmation (§9.2).
4. **Explore rulings.** An Explore that changes no file takes no prompt number and leaves no trace; a question about the past is answered as not recorded, never invented (§10.6).
5. **Foreign commits.** A commit on `master` that the Chronicler did not make blocks the next prompt (§10.2). The alternative is to let such commits pass.
6. **Counters.** Tick, decree and Inquiry numbers are stored in `state.yaml`; the alternative is to derive them from file names.
7. **Numbers.** Every cap and budget in §7.3, §10.3 and §13 is a starting value.
8. **The inserted first tool call.** If a chosen model rejects an inserted `read_necessary_files` turn, the same content goes into the first message and is logged identically (§8.4). `world.yaml` and `canon/general.md` stay in the system prompt.
9. **The Genesis audit.** One Continuity audit of the starting files is kept (§10.8); the alternative is the lint alone.
10. **One tick per step.** A step is never split into ticks, so a century passes in one pass of the agents (§10.3). The alternative is v9's split into ticks of at most 20 years, 5 during war.
12. **World notes and sub-agents.** The notes are put into every sub-agent brief so that naming wishes reach the agents that create things (§7.9). The alternative is that only the Chronicler model reads them and passes wishes on case by case.
13. **World notes are not audited.** Ignoring a note is not a violation (§7.9). The alternative is to have Continuity enforce them.
14. **Message log outside git.** The Chronicle panel's messages live in `.git/chronicler/messages.jsonl`, not in the repository, so Explore answers and generated options leave no trace in the ledger. Copying a world repository elsewhere loses the panel's history except what the chronicle entries hold (§17.4).
15. **"Ongoing events".** When more than 7 conditions are ongoing, the Chronicler model picks the most important in its end-of-tick call (§7.5 `ongoing_shown`). With 7 or fewer, the app lists them all without asking.

Settled since v9: the Inquiry answers (§10.9), the confirmation of a conflicting decree (§10.5), one repository per world with an optional remote (§6), the removal of zero-time decrees (§10.5), canon in six files, observations files, reports instead of events, second calls chosen by the Chronicler model, and Explore answered by domain agents with no Recall (Plan 9: §7.3, §7.10, §7.11, §8.3, §10.3, §10.6, §10.8), the existing prompts (Plan 5: the eight system prompts are revised to v10 with no git instructions, tools instead of clones, full dates, no `needs`, v10's caps and the `unclear` preflight status; the skills are gone, and an explore call and a preflight call have system prompts of their own; the Chronicler prompts of §15 are written).

---

## 17. The desktop application

### 17.1 General

- A PySide6 desktop application. Every text is in Verdana, falling back to the system sans-serif.
- One world is open at a time. Model calls and git work run on a background thread; the window stays responsive and receives progress from the work as it happens.
- An API credential is read from the environment. Without one, the start menu says so and New world and Load world are disabled.
- The application writes one rotating log file per world, `logs/<world>/chronicler.log` in the application's folder, and its own log, `logs/chronicler.log`, while no world is open (Load world, Genesis before the name is known, the start menu). The folder is `[app] logs_dir` in the configuration file, or the environment variable `CHRONICLER_LOG_DIR`; `logs/` is ignored by git. The log switches when a world is opened, when Genesis gets a name and when the user returns to the start menu. A folder that cannot be written costs the log, not the program: one line goes to the console. A log holds a short line for each step of the user's work (`Application started`, `Start menu`, `Load world: '<id>'`, `Start Genesis`, `A new world created: '<id>'`, `Update settings: units=<units>` or `tone=<tone>`), every failure with its traceback (also the uncaught ones and those on the background thread), every failed git command, and for each model call a line (what it was, seconds, tokens, why it failed, and for a failure that has details, such as the validation errors of an invalid report, the details after the reason: `failed=invalid_report: report: 1200 words, at most 1000 are allowed`; tokens are `input/output`, where input counts every input token of the call: the fresh ones and those read from or written to the prompt cache) followed by indented lines: first the tools the call used with how many times each (`tools: read_files=3; write_files=1`, left out when the call used none), then, for a sub-agent call, the files of `dossier.own`, each with its reason, the foreign paths, the voluntary reads (reads beyond the minimal set, with their class), the files the call wrote and the files it merged, and, as one warning per path naming the agent and the reason, every failed read. Each model request of a call has its own line (`request <call> turn=<n>` with its token split); when the model asked for tools in that turn, the line ends with `tools=<names>`, in the order asked (`tools=read_files,read_files`), so that a call repeating one tool shows it; `write_files`, `touch_files` and `replace_in_files` also name the paths they were asked to touch (`tools=write_files[a.md;b.md],read_files`). It never holds a prompt or a model answer; a failure message may quote a short piece of what the model wrote. Its size and the number of old files kept are `Limits.log_bytes` and `Limits.log_backups`.
- The user's measuring system, `SI` (default) or `US`, is set in the menu (§17.8) and kept in `~/.chronicler/preferences.json` (the environment variable `CHRONICLER_PREFS` names another file). The first part of every system prompt, for a sub-agent and for the Chronicler model alike, is the text of `prompts/Units-SI.md` or `prompts/Units-US.md`: real-world measures written from then on use that system. Figures already in the files stay as they are. The tone setting (§17.8) is kept in the same file, as `tone` and `tone_note`, and the tone guideline files live in `tone/`.
- Closing the window while work runs asks "The Chronicler is still working. Closing abandons the current action. Close anyway?". On yes, the work is stopped; the guard of the next prompt (§10.2) abandons what it left.

### 17.2 Start menu and Genesis

**Start menu:** New world / Load world / Exit, and the path of the log file (§17.1).

**Load world:** the worlds in the worlds home, one row each: name, current date (from `state.yaml` at the latest live `P-` tag) and last change (that tag's commit date). Listing reads only; it takes no lock and runs no guard. A folder of the worlds home that is not a git repository with a `P-0001` tag is left out of the list. The list scrolls when it holds more than 5 rows. Picking a row opens the World screen. A world locked by another process, or whose guard fails, shows the reason and stays in the list. Back returns to the start menu.

**New world (Genesis, §10.8):**

1. Fields: World name, with the tooltip "World name cannot be changed"; Description, several lines; Map, a picture chosen from disk and shown as a preview (PNG, JPEG, GIF or WebP), with a full-width button "Attach the map". Buttons: Submit and Back, side by side, each of a fixed width (`Limits.button_width`), not full width. Name and Description cannot be empty.
2. While the Chronicler model works, the screen shows the waiting text of §17.3 ("The Chronicler thinks about ..."), which follows the work as it moves. No other window opens.
3. A question from the Chronicler model is shown with an answer field (not empty) and Send. At most three, one at a time.
4. The world sheet shows, read-only: name, magic level, magic notes, prolog, world notes, Imagined details (one per line, "(none)" when empty), calendar. The calendar is shown short: "Standard" for the standard calendar (January to December, February 28 days, the four seasons of the Genesis prompt); otherwise, when all months have the same length, their count, that length and their names, else one line per month; then the seasons; then the start date. The fields scroll when they do not fit, and the buttons stay in view. Buttons: Confirm and Deny, side by side in one row.
5. Deny shows under the sheet the field "Things to change", the description and a Map button, all prefilled from the current premise (the name stays fixed), with Send, and takes Confirm and Deny away. Send is enabled when "Things to change" has text or any other field differs. Questions (at most three) and a new sheet follow; a new sheet brings the two buttons back. If the call fails, the text stays.
6. Confirm shows the waiting text while the files are written and checked: during the call of a domain, the text of that domain (§17.3), otherwise the default text. Then it opens the World screen. If it fails, the sheet comes back with its two buttons and the reason.
7. Back is offered on every Genesis screen before Confirm and returns to the start menu; nothing is kept.

### 17.3 World screen

**Left panel: the Chronicle.** A header "Chronicle" over the list of messages, newest at the bottom. The list scrolls when the messages do not fit. Each row shows the user's message in one line. Selecting a row shows that message and its response in the main area. A message just sent becomes the selected one.

**Main area for the last message.**

- The user's message, then the response so far.
- While an Observe or Intervene action runs, a header above the response: "Choosing time span duration" until the span is known, then "Generating the chronicle for next <span>". The span is written in words with its non-zero parts: "23 years", "6 months", "29 years, 2 months and 3 days" (singular for 1).
- While work runs, the waiting text of what is running:

| Running | Waiting text |
|---|---|
| Environment | The Chronicler thinks about nature... |
| Arcana | The Chronicler thinks about magic... |
| Population | The Chronicler thinks about population... |
| Economy | The Chronicler thinks about economy... |
| Culture & Religion | The Chronicler thinks about culture... |
| Factions | The Chronicler thinks about politics... |
| Conflict | The Chronicler thinks about war... |
| Continuity (audit, preflight) | The Chronicler thinks about consistency... |
| Weighing an Inquiry answer (preflight and the raising agent's call) | The Chronicler thinks about Fate |
| Anything else during Observe or Intervene (Chronicler model calls, git, lint) | The Chronicler thinks about future... |
| Anything else during Explore | The Chronicler ponders over your question... |
| Anything else during an Inquiry answer | The Chronicler answers your question... |
| Anything else during Undo | The time turns back... |
| Anything else, when no action is known | The Chronicler thinks about philosophy... |

Genesis (§17.2) has its own texts: "Imagining the world..." for the interview and the world sheet; "The world is being created" during the world-file call; "<Domain> is being created" during the call of a domain (Environment, Arcana, Population, Economy, Culture & Religion, Factions, Conflict); "Establishing core facts" during the general-canon call; "Adding finishing touches to the world" during the repair call; the Continuity audit shows the consistency text.

- The status line: `<World name> Year <Y>`, then `Month <M>` when the span of the last step (the user's or the Chronicler's) had a non-zero month count, then `Day <D>` when it had a non-zero day count; a shown day always brings its month. After Genesis, before any step, only the year is shown. Under it, "Ongoing events:" and at most 7 entries from `state.yaml` `ongoing_shown`, each as `<entity name>: <what>`. Other ongoing conditions still exist in their entity files; they are only not listed here. The entries show at most 5 lines; with more, the list scrolls.
- When no work runs: the Inquiry block if a step is paused (§17.5), then the Next actions block.

**Main area for an older message.** Its user message and response only. The waiting text, the header and the status line are not shown. While the last message's answer is in progress, its row in the list shows an animated hourglass. Older messages never show the Next actions block.

**Layout of the main area.** Only the message and its response scroll. The waiting text, the status line, the notice, the Debug button (§17.6), the header (world and date) and the Next actions block stay in view at any window size, in this order from top to bottom, clinging to the bottom: the four action buttons lowest, their title "Next actions" directly above them, the header directly above the title. The message and its response take all the room that is left above. A question or a choice block that the work waits on is scrolled into view when it appears.

**Next actions block.** A title "Next actions" over four buttons side by side in one row, with no letters before the names:

```
Next actions
[Observe] [Intervene] [Explore] [Undo]
```

- **Observe** shows "Choose time span" and under it `__ years`, where `__` is a field.
  - Clicking the years field puts 0 in it and shows a `__ months` field. Clicking the months field puts 0 in it and shows a `__ days` field. Typing digits in a field replaces its 0. Days have no default; empty days are ignored. A 0 that the user did not type is removed again when the user leaves the span fields (by clicking or tabbing elsewhere), and the fields return to their first state; a 0 the user typed stays. Back empties the span fields too.
  - Buttons: Proceed and Back. While the years field has not been clicked, Proceed reads "Let the Chronicler decide".
  - On Proceed the span is checked: a span of all zeros, or one above 1,000,000 years (the error is "The time span is too long"), shows an error under the fields and nothing runs.
- **Intervene** shows "Describe the intervention" and a field (not empty), with Proceed and Back. Proceed shows Choose time span as for Observe, with its own Back to the description.
- **Explore** shows a field (not empty) with Proceed and Back. A clarifying question (§10.6) appears in the response with an answer field (not empty) and Send. The reply marks detail that the question newly established.
- **Undo** shows the dialog "This action will erase the previous step progress. Are you sure?". It is disabled when the only live prompt is Genesis.
- Back returns to the four action buttons. While a step is paused, only Explore and Undo can be chosen.

### 17.4 Messages and the message log

A message is one user action and everything it led to: the user's text (Observe as `Observe: 23 years` or `Observe: the Chronicler decides`; Intervene as `Intervene: 23 years` or `Intervene: the Chronicler decides`; where the Chronicler chooses the span, `the Chronicler decides` becomes the span (`Observe: 400 years`, `Intervene: 400 years`) as soon as it is chosen, before the step runs; Explore as its text; Genesis as the world's name), the prompts it created, and its response: notes, the narrative, errors, choice blocks with the option chosen, Explore's question and reply, and its state (running, done, failed, paused).

- An Inquiry answer belongs to the message whose step paused. The block shows the chosen option and the response continues.
- Messages are kept in `.git/chronicler/messages.jsonl`, one JSON object per line, rewritten in full after each change. No model reads this file.
- When a world is opened, messages whose prompts are no longer live (rewound or abandoned) are dropped, and so are the messages after them. An Explore message that took no prompt belongs to the prompt that was live when it ran and goes with it.
- Undo removes the undone prompt's message and every later message. Undoing an Inquiry answer keeps the message, clears the chosen option and shows the Inquiry block again.

### 17.5 Choice blocks

A choice block shows a brief and four radio buttons, then Proceed:

1. a field for the user's own text, which cannot be empty when this option is chosen;
2. to 4. the generated options, each at most 200 characters.

An error from the last attempt is shown above the options; the brief and options stay as they were. Used for the Inquiry (§10.9), the confirmation of a decree (§10.5) and the decree cap (§10.5). Blocks appear in the response of their message, on the World screen, never in a dialog.

### 17.6 Debug view

A Debug button on any selected message that has a response: a small square button with a bug pictogram and the tooltip "Debug", in the bottom right corner of the main area, above the Next actions block. It opens a large window (`DEBUG_WIDTH` × `DEBUG_HEIGHT` in `ui/debug_view.py`) with a read-only monospace text of every call the message's actions made, including preflights and Chronicler calls made before a pass was opened. The text has the lines of the world log (§17.1), each led by the call's start time and the level. The text is built from the message's debug entries in the message log, which hold timings, file lists, token counts and notes, never model output text:

- each sub-agent call: agent, mode, start, duration, seconds waiting on the model, input and output tokens, the tools it used with their counts, the files of its minimal set, the files of its `dossier.own` with their reasons, its foreign paths, its extra reads with their class, its failed reads with the reason, the files it wrote and whether they merged, and any lint or validation errors. The log (§17.1) and the Debug view draw these lists from one shared formatter, so they show the same text. A debug entry written before the dossier, foreign and failed-read lists existed shows those cells empty;
- each Chronicler model call: kind, duration, tokens;
- the app's moves: files archived, revived and restored;

The Genesis message has no action of its own in the log, so Genesis saves its call log (every Chronicler call and the starting audit) in `.git/chronicler/genesis-debug.json` just before it commits, and the Genesis message takes its debug entries from that file when the world is first opened. A world made before this file existed shows an empty list.

### 17.7 Interruptions and Undo

- **Progress.** The engine reports progress through a callback it is given: an event when a model call starts (with its role or Chronicler call kind), when the span is known, when a choice block is needed, and when the action ends. The window turns these into the waiting text, the header and the blocks.
- **Stopping.** Closing the window sets a stop flag. The engine checks it between model turns, between calls and before the tick starts, and then raises; a model request already sent is not waited for. Work stopped in the middle is unfinished work for the guard of the next prompt (§10.2), which tags it `abandoned/<hash>` and resets to the last live tag.
- **Blocks that are not answered.** An Inquiry block survives closing, because the pause is recorded in `state.yaml` and tagged (§10.9); on the next open it is shown again from the message log. A confirmation block, a decree-cap block and an Explore clarifying question do not survive: nothing of their action was committed, and on the next open the message is marked "Abandoned when the Chronicler was closed." with no response. Genesis does not survive either; its world repository is only created after the sheet is confirmed (§10.8 step 7), and a folder left without `P-0001` by a crash during the writing is deleted the next time the start menu opens.
- **Undo** creates no message. After a successful Undo, the main area shows a notice under the remaining last message: what was undone and the date the world is back at, for example "Undone: Observe: 23 years. The world is back at 3876-01-01". The notice does not mention commits. The notice is not stored and goes when another action starts.

### 17.8 Menu

The Genesis screens (the premise, the questions, the world sheet) and the World screen each show a small menu button (☰, tooltip "Menu") in the top right. It opens an overlay inside the window, over the screen, and no other window; Escape closes it, and so does a click anywhere in the window outside the panel.

- **To main menu.** Closes the open world (or drops the Genesis in progress) and shows the start menu. If work is running, it asks "The Chronicler is still working. Leaving abandons the current action. Leave anyway?" first; on yes the work is stopped as when the window is closed (§17.7), and Genesis removes its unfinished world folder (§10.8 step 7). The log switches back to the application's own (§17.1).
- **Settings.** Two settings. "Metric system", with the choices `US` and `SI`. "Tone", a selector with `all-round` (the default), `epic`, `realistic`, `intrigue` and `other`, where `other` shows a one-line note of at most `Limits.note_chars` characters that serves as the guideline. The tone is the user's, not the world's: it can be changed at any time, in any world and during Genesis, and no world stores it. A choice is kept at once (§17.1) and applies to the model calls that start after it; a call that is already running keeps the old one. Back returns to the menu.
- **Exit.** Closes the window (§17.1, §17.7).
- **Back.** Closes the overlay and shows the screen under it again.
