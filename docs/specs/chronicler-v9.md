# Chronicler: System Specification (v9)

A Python application that advances an imaginary world through time with the help of language models, stores it in a git repository and reports it to the user as narrative history.
Items marked [Open] are collected in §16. All numbers are starting values to tune and live in configuration.

Changes from v8 in brief: the Chronicler is a Python application that drives everything and calls models through the Anthropic SDK; the system runs on one computer; sub-agents work through file tools on a local call branch and may read beyond their dossier, with every read recorded; the step size can be typed as a span; dates have one fixed form; Genesis is defined.

---

## 1. Purpose and scope

The Chronicler is a Python application. On each user input it moves the world forward by a span of time, applies a user decree, or answers a question. It calls a specialised sub-agent for each domain. All world state lives in one git repository. The Chronicler turns the agents' results into narrative in the world's tone.

- History is sweeping and epic, not character-driven.
- Each world has its own folder in the repository.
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
7. **Git is the ledger.** Only the Chronicler writes `master`. Each agent call lives on a short-lived local call branch. Every state-changing prompt ends in a push and a tag.
8. **Events flow down the pipeline; requests flow up.** Later agents receive earlier agents' events. An agent changes an earlier agent's domain only by sending it a request.
9. **Rules are enforced in code where they can be.** What a role may read and write is checked by its tools, not only stated in its prompt.

---

## 3. Actors

### 3.1 Chronicler

The Chronicler is the application together with the model calls it makes in the Chronicler's name. In this document "the app" means the code and "the Chronicler model" means those calls.

- **The app** owns the loop, the order of agents, every git operation, limits, lint, index, inbox, schedule, dossiers, briefs, packets, counters and recovery.
- **The Chronicler model**, on a stronger model than the domain agents, is called for the judgments listed in §15: intake of free text, boundary comparison, digests, narrative, Explore and Genesis.
- Skills, as code paths: step, intervention, explore, note, rewind, genesis.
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

- Arcana is skipped when `magic` is `none`.
- The model for each role is configuration. Defaults: domain agents (1–7) on Claude Haiku 5.5 (`claude-haiku-5-5`); Continuity and the Chronicler model on Claude Sonnet 5.5 (`claude-sonnet-5-5`).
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
| Prompt | One user input that triggers an action. State-changing prompts are numbered and tagged `P-NNNN`. |
| Span | A length of time typed by the user, such as `24y`, `8m`, `1d` or `2y6m` (§10.2). |
| Step | One user action that moves time. It consists of one or more ticks. |
| Tick | One full pass through the agent pipeline. It covers at most 20 years, at most 5 during war. |
| Pass | A tick, or a zero-time run of some agents (zero-span decree, Explore Detail, Genesis). |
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
| Report | The structured output of one agent call. |
| Event | Something that happened, stated in a report. Later agents receive the relevant ones. |
| Request | An inbox item asking another owner to change its files. |
| Follow-up | A short second call of an agent in the same tick, to apply an urgent request. |
| Main folder | The app's checkout of the repository, always on `master`. |
| Agent folder | A permanent second worktree of the same repository, in which sub-agents' files are written. |
| Call branch | The local git branch one agent call works on. |
| Packet | The audit input the app builds for Continuity. |

---

## 5. World configuration: `world.yaml`

Written once at Genesis and immutable. Any change to it fails the lint.

| Field | Content |
|---|---|
| `name` | The world's name |
| `tone`, `style` | The narrative voice |
| `magic` | `none`, `low`, `medium` or `high`. It sets how often and how visibly magic acts. With `none`, any supernatural event written as fact is a violation. |
| `magic_notes` | Free text that refines the magic level and overrides the defaults |
| `start_date` | The first date, in the fixed date form |
| `calendar` | `months`: an ordered list, each with `name` and `days`. `seasons`: a list, each with `name` and the months it covers. |
| `time_scale_limits` | Shortest and longest span of a step (default 1 day to 100 years) |
| `special_rules` | World rules, such as "The dead stay dead" |

There is no technology field. Technology lives in `technology/`.

**Dates.** Every stored date has the form `Y-MM-DD`, for example `431-06-12`, where `MM` is the month's position in `calendar.months`. This holds for `state.yaml`, `as_of`, `since`, `until`, `when`, schedule entries, event dates and periods. The lint rejects any other form in those fields. Seasons are labels only; they appear in narrative text.

**Date arithmetic.** A year is the sum of the months' days; there is no leap rule unless the world's calendar defines one. Adding years or months keeps the day of the month, clamped to the month's length. Adding days counts days.

---

## 6. Repository layout

The world repository is separate from the application's code. Its path is configuration.

```
worlds/<world>/
  world.yaml                    immutable
  world_notes.md                the user's standing notes; empty by default
  state.yaml
  inbox.yaml
  index.yaml                    generated
  genesis/                      premise.md, the premise image if any, questions.md
  canon/                        general.md, environment.md, arcana.md, population.md,
                                economy.md, culture.md, factions.md, conflicts.md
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
| Main folder | The app's checkout, always on `master`. Only the app writes here. |
| Agent folder | A second worktree of the same repository, created once at setup, outside the main folder. Before each call the app resets it to a fresh call branch. |

Git refs:

| Ref | Meaning |
|---|---|
| `master` | The ledger. Only the Chronicler commits to it and pushes it. The name is configurable. |
| `call/<pass>-<n>-<agent>` | One agent call. Local only. Deleted after its merge. |
| `P-NNNN` | The end of a state-changing prompt, including a pause. |
| `rewound/P-NNNN` | A prompt that was rewound. Its `P-` tag is no longer live. |
| `abandoned/<hash>` | Work of an unfinished prompt, kept when the repository is reset. |

Tags are repository-wide. Prompt numbers are never reused: the next number is one more than the highest among `P-` and `rewound/P-` tags.

The remote is fetched at the start of a prompt and pushed at the end of a state-changing prompt, including a pause. Nothing is pushed between calls.

---

## 7. Documents

### 7.1 Entity file

Frontmatter:

| Field | Content |
|---|---|
| `id`, `name`, `aliases`, `type` | Identity |
| `status` | `active` or `ended` |
| `region` | Where it is. For a state: the lands it holds now. |
| `summary` | At most 200 characters, stating the present condition. Population puts the headcount here. |
| `links` | Live relationships, each with `to`, `rel` and `since`. They block archiving. Alliances, rivalries, vassalage, treaties and an official faith are links. |
| `refs` | Past relationships. They may point at tombstones. |
| `ongoing` | Temporary conditions still running, each with `what` and `since` |
| `as_of` | The in-world date the file is current to |
| `fate` | One line, set when the entity ends |

Body, at most about 400 words: the current state, then `## Recent` with the last three changes, one line each, ending with the event id.

Rules:

- **`as_of`.** The owner sets it to the last day of the period on every file in its dossier, even when nothing else changed. A file with an older `as_of` is out of date, not wrong.
- **`ongoing`.** A file with a non-empty list always returns to its owner's dossier. An entity cannot end while the list is non-empty. Every unresolved tension, war and siege carries an item.
- **Rulers** carry a birth year and the year their reign began.
- **A single battle** is an event, not an entity.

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
- [id] (about: entity-ids) text (source: event, decree or Inquiry id) [until: date]
```

- **`canon/general.md`** has three parts: world-level facts, open boundaries (each with `TRIPWIRE:` text), and decrees that touch more than one domain.
- **Placement test:** would an agent of another domain contradict this if it did not know it? If yes, the line goes in `general.md`; otherwise in the owner's domain file. No line appears twice.
- **Reading:** a domain agent starts with `general.md` and its own file. Continuity starts with `general.md` and the files of domains that changed. The Chronicler model is given `general.md`.
- **Decrees:** a timed decree has a line with `until`, a permanent decree a line without. An instant decree has no line.
- **Deletion:** a line goes when its `until` date has passed, when every entity in its `about` has ended, when a later decree replaces it, or when its boundary is resolved.
- **Pinned lines:** when a violation carried over from the last tick is still open, Continuity writes the version that stands into the losing agent's domain file. Pins are reviewed in every audit and deleted once the file agrees.

Caps, enforced by the lint on Continuity's branch:

| Part | Cap | At the cap |
|---|---|---|
| World-level lines in `general.md` | 40 | Merge or retire in the same call |
| Open boundaries | 15 | Merge two related boundaries |
| Standing decrees | 20 | Preflight asks the user which decree to replace |
| Each domain file | 40 | Merge or retire in the same call |
| Any line | 200 characters | Shorten it |

Retirement order: satisfied pins, then lines an entity file already states, then merges of lines with the same `about`.

Open boundary lifecycle:

1. **Created** at Genesis, or by Continuity when an Inquiry answer opens a new unknown.
2. **Read** by every domain agent on every call, and compared with every report by the Chronicler model.
3. **Tripped** when an agent raises it in `inquiries`, the Chronicler model spots it in a report, or Continuity spots it in the audit (a late trip).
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

Read matrix. These are the technology files in each role's minimal set, and the only technology files its `read_file` allows:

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
| `texture_pool` | Up to 10 unused minor events with their event ids. An item leaves when used or after 10 ticks. | End of each tick |
| `schedule` | Future events already determined, each with `date`, `about` and `what` | After each call |
| `paused` | Set while a step waits on an Inquiry (§10.9) | At pause and resume |
| `counters` | Next tick, decree and Inquiry numbers | When an id is taken |

A schedule entry that falls within a tick's period becomes a `due` inbox item for the agent that scheduled it, and leaves the schedule.

### 7.6 `inbox.yaml`

Item fields: `id`, `from`, `to`, `kind`, `about`, `when`, `source`, `urgent`, `text`, `created_tick`.

| Kind | Origin | Meaning |
|---|---|---|
| `effect` | An agent's report | Change your files because of what I did |
| `due` | The schedule | Something you scheduled has come due |
| `unlink` | The archive sweep | An entity you link to has ended |

Rules:

- A request goes only to an agent that ran earlier in the tick. Environment sends none; Conflict may send to all six.
- An ordinary request is applied in the next tick, dated by `when`.
- An urgent request is applied in the same tick's follow-up round. It is urgent only if the target's files would otherwise be wrong about who or what exists or is in charge. Amounts are never urgent.
- A pending item appears in its target's brief every tick until the agent answers it `done` or `rejected` with a reason.
- An item unanswered for 3 ticks becomes a violation. No item is dropped.
- A pending request excuses a mismatch between files. An effect on an earlier agent's domain with no request is a violation.

### 7.7 Pass records

`ticks/NNNN.md` for a tick, `ticks/P-NNNN-<kind>.md` for a zero-time pass. A record holds:

- a header: period, open threads, last tick digest, call counter;
- for each call: its brief, the files in its minimal set, its read log, the files it wrote, its report and its token usage;
- a read table for the pass: per agent, the size of the minimal set and the list of extra reads;
- the Chronicler's notes and Continuity's verdict.

It is written before the audit. Nothing reads old records by default; Recall searches them by event id on request.

### 7.8 Chronicle

One entry per step, named by the prompt that completed it. Its frontmatter lists the prompts and ticks covered and `facts_used`; the app checks that every id resolves. The Chronicler model is given the last two entries.

### 7.9 `world_notes.md`

Notes that pin aspects the user has told the Chronicler: how new things are to be named, what to dwell on, what to avoid. Empty by default.

- **What belongs here:** guidance on how the world is run and told. A fact of the world is a decree and goes to canon (§10.5); a density or tone adjustment of the narrative stays in `state.yaml` `narration`. Intake decides which of the three a user's statement is.
- **Format:** one note per line, `- [n-NN] text (source: P-NNNN)`. At most 30 notes of 200 characters each. At the cap, the Chronicler model merges or drops the least used in the same call and says so to the user.
- **Writing:** only the Chronicler model writes it, through the Note skill (§10.11), or at Genesis when the premise or the answers contain such wishes. It is not immutable: a later note may replace an earlier one.
- **Reading:** the Chronicler model is given the whole file in every call it makes: intake, boundary comparison, digests, narrative, Explore, Inquiry wording. The app also puts the whole file into every sub-agent brief, because the agents are the ones that create and name things.
- **Standing:** a note never overrides `world.yaml`, canon or a decree. Continuity does not audit against notes; ignoring a note is not a violation.

---

## 8. Contracts

### 8.1 Brief for a domain agent

| Field | Content |
|---|---|
| `mode` | `tick` or `explore` |
| `period` | Date range, or none for a zero-time call |
| `mandatory` | Items the agent must apply, each with id, text, `about`, and the canon lines it replaces |
| `inbox` | All pending items addressed to this agent |
| `open_threads`, `last_tick_digest` | From `state.yaml` |
| `world_notes` | The whole of `world_notes.md` |
| `upstream_events` | Events from earlier agents this tick, at most 12 lines |
| `dossier.own` | Paths of own entity files, at most 12, each with a reason |
| `dossier.foreign` | Index summaries of foreign entities, and at most 4 paths |
| `recently_ended` | Relevant tombstones from the last 5 ticks |
| `revision` | Filled in a narrow call: errors to fix or items to apply |
| `question`, `date` | Explore only |

Upstream events are selected by the app in two passes: first those of importance 4 or more or touching a seed, then others touching dossier entities.

### 8.2 Brief for Continuity

| Mode | Content |
|---|---|
| `audit` | The packet (§9.1), and `world_notes` |
| `preflight` | `text`, `kind`, `about` with the status of each entity, `date`, and `world_notes` |

### 8.3 Report of a domain agent

The report is the agent's final message: one JSON object. Its JSON schema is fixed in code and sent with every request as the required output format, so the model must return an object of that shape. The app checks the object again against the same schema, then against the rules below that a schema cannot express (ids, dates, the period, who may receive a request). An invalid report gets one request to correct it.

| Field | Content |
|---|---|
| `events` | Each with `id`, `date`, `summary`, `caused_by`, `affects`, `importance` (1–5) |
| `inbox_done` | Answers to inbox items: `id`, `result` (`done` or `rejected`), `note` |
| `inbox_out` | Requests: `to`, `kind`, `about`, `when`, `urgent`, `text` |
| `schedule` | Entries with `date`, `about`, `what` |
| `shared_proposals` | Entries with `target` (`canon` or `technology`), `text`, `reason`. Also used to ask for a revival. |
| `inquiries` | A question and the boundary it touches |
| `log` | Every assumption and problem. Tags: `[contradiction]`, `[high]`. |

Event ids are built from tick and agent, such as `evt-T37-eco-2`, so no counter is needed. The agent codes are env, arc, pop, eco, cul, fac and con. An event's `summary` must be understandable alone, because other agents see only that line.

There is no `needs` field. What an agent lacked is known from its read log.

### 8.4 Tools and file access

A sub-agent reaches files only through three tools. All paths resolve inside the world folder in the agent folder, so an agent sees its own writes. A path outside the role's policy is refused with an error result the agent can react to. The tool schemas are strict, so every tool input matches its schema.

| Tool | Behaviour |
|---|---|
| `read_necessary_files` | Returns the role's minimal set in one result. The app inserts this call and its result into the conversation at the start of every call; the agent does not choose whether to call it. |
| `read_file(path)` | Returns one file the role may read. There is no limit on the number of reads. |
| `write_file(path, content)` | Writes one whole file inside the role's write area. |

Minimal set:

- **Domain agent:** `world.yaml`, `canon/general.md`, its own canon file, its technology files (§7.4), the files in `dossier.own` and the paths in `dossier.foreign`.
- **Continuity:** `world.yaml`, `canon/general.md`, `technology/general.yaml`, and the canon and technology files of the domains that changed.

Policy:

| Role | May read | May write |
|---|---|---|
| Domain agent | Its minimal set, and any active entity file of any domain | Its own folder, its own technology file |
| Continuity | All canon, all technology, any active entity file, `_archive/` | `canon/`, `technology/general.yaml` |
| No sub-agent | `world_notes.md` (its text is in the brief), `state.yaml`, `inbox.yaml`, `index.yaml`, `ticks/`, `chronicle/`, `genesis/` | Anything else |

Read log:

- Every `read_file` call is recorded in the pass record under its call, with the path and its class: own, foreign, canon, technology or archive.
- The log of each call is part of Continuity's packet.
- Entity files an agent read beyond its minimal set become seeds for its next dossier (§10.4).

Limits enforced by the tools:

- A `revision` call may write at most 3 files; an `explore` call at most 5.
- A call is stopped after 50 model turns without a report. This is a guard against a looping call, not a limit on reading: one turn may hold many reads.

### 8.5 Rules for every domain agent

- Start from the minimal set. Read further only when the task needs it; every read is recorded.
- Write only through `write_file`. The app makes the commit.
- Follow the world notes in the brief wherever they apply, such as when naming something new.
- Treat mandatory items and upstream events as fixed. If an event contradicts the agent's files, follow the event and log `[contradiction]`.
- State only facts of its own domain. Take foreign facts from their owner's summary or file.
- Use only technology that is listed.
- Scale change to the length of the period. A quiet period is a valid result; for a span of days it is the usual one. Date every event in the fixed form and spread events through the period.
- Leave every file in `dossier.own` current.
- Raise an Inquiry only for a fact that only the user can give. Decide everything else. Leave out what `world.yaml` forbids.

### 8.6 Call kinds

| Call | For | Limits |
|---|---|---|
| `tick` | Normal simulation of a period | — |
| `tick` with `revision` | Fixing lint errors, applying an audit correction, a follow-up for urgent requests, applying an Inquiry answer. The period is already simulated. | At most 3 files |
| `explore` | Adding description of the present state so a question can be answered | At most 5 files. No events, status changes or technology changes. |
| `audit` | Continuity, at the end of every pass | — |
| `preflight` | Continuity, before a decree or Inquiry answer reaches the agents | No write tool |

### 8.7 Precedence and conflicts

When two sources disagree, precedence is: `world.yaml`, then canon and decrees, then the owner of the fact, then the earlier agent in the tick.

| Conflict | Caught by | Outcome |
|---|---|---|
| Two agents write one file | Cannot occur: `write_file` refuses paths outside the role's write area | — |
| Two agents create the same thing | Duplicate guard in the lint | The second agent links to the existing entity |
| Two files state one fact differently | Continuity | The owner's version stands; the other agent revises |
| A later agent disputes an earlier event | Its `[contradiction]` log line | The event stands for the tick; Continuity rules |
| An agent breaks canon, a decree or `world.yaml` | Lint or Continuity | The agent revises |

---

## 9. Continuity

Continuity rules on what is wrong and who must fix it. It never edits an entity file or a domain technology file.

### 9.1 Audit

Input is the packet, built by the app and delivered as the brief:

- the changes since the pass began, limited to entity folders and technology files, grouped by call, with each call's mode and period;
- per call: mandatory items, events, inquiries, tagged log lines, shared proposals and the read log;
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
- A change in an earlier agent's domain with no request.
- A mandatory item that does not show in the changes of an agent it was given to.
- An ended entity acting.
- The impossible: numbers that do not add up, an age no one reaches, places that do not connect, a date outside the period.
- Change out of scale with the period.
- A zero-time call that changes something its mandatory items do not call for.
- An `explore` call that adds anything other than description of the present state.
- An ending whose lasting consequences no surviving file records.

Not violations: a mismatch covered by a pending request, a file with an older `as_of`, an unusual event that no rule forbids, reading beyond the dossier.

A late boundary trip is reported, not ruled on.

Writes in an audit:

- canon lines for the timed and permanent decrees and the Inquiry answers among the mandatory items, with the lines they replace deleted;
- accepted canon proposals and foundations;
- deletions of expired and orphaned lines, and pins;
- merges that keep each file within its cap.

Verdict fields: `result`, `violations` (agent, file, rule, version that stands, fix), `mandatory`, `proposals`, `revivals`, `canon_changes`, `inquiries`, `pending`, `notes`.

After the verdict, the app gives each violation one revision by the named agent, at most 3 per tick. A violation still open is carried to the next tick as an inbox item and pinned in canon at the next audit.

### 9.2 Preflight

Run before any agent sees a decree or an Inquiry answer. It writes nothing.

| Status | When | What follows |
|---|---|---|
| `accepted` | No conflict | The agents receive the text as a mandatory item |
| `declined` | It contradicts `world.yaml` | The decree is refused |
| `needs_confirmation` | It contradicts a canon line in force or the technology files, has an ended entity act, or exceeds the decree cap | The user is asked yes or no. On yes, the conflicting lines are replaced in the next audit. |

Not conflicts: changing the present state of something, defining what an open boundary leaves undefined, and openly introducing a new entity or technique. Relying on an unlisted technique without introducing it is a conflict.

---

## 10. Processes

### 10.1 One agent call

1. The app commits its own pending changes to `master` and notes the commit.
2. In the agent folder it creates the call branch at that commit, with a clean tree.
3. It builds the brief and the conversation: the role's system prompt, the brief, then the inserted `read_necessary_files` call and its result.
4. Tool loop. The agent reads and writes through its tools until it returns its report.
5. The app commits everything in the agent folder to the call branch as one commit.
6. The app checks that `master` has not moved, then lints the difference between `master` and the branch.
7. On a failed lint the agent gets one revision, continuing the same conversation with the errors, on the same branch. If the lint fails again, only the passing files are merged and the failure is noted.
8. The app files the report: it stores it in the pass record and merges its requests, answers and schedule entries.
9. The app squash-merges the branch into `master` as one commit, rebuilds the index, parks the agent folder on `master` and deletes the branch.

Commit subjects start with the world in brackets and take their summary from the call's most important event: `[valdoria] T37 431-06-30 | Economy: Grain crisis in Karth.`

A call that fails outright is handled by §10.10.

### 10.2 Every prompt

1. **Lock.** A lock file makes a second app process on the same repository refuse to start.
2. **Guard.** Fetch the remote. `master` must be at the latest live `P-` tag, locally and on the remote, with a clean tree and no call branch left over. Otherwise the unfinished work is tagged `abandoned/<hash>` and the repository is reset to the tag. Commits the Chronicler did not make are never discarded; they block the prompt.
3. **Parse the input.**

| Input | Handling | Model call |
|---|---|---|
| A span alone: `24y`, `8m`, `1d`, `2y6m` | Step of that span | None |
| A span followed by text | Intervention: the text is the decree, the span its step. `0d` makes it a zero-time decree. | Intake |
| `rewind` | Rewind | None |
| `define <text>`, `veto`, `delegate` | Answer to an Inquiry, only while `paused` is set | None |
| Any other text | Routed by intake: Step, Intervention, Explore, Note or Genesis | Intake |
| Anything else while `paused` is set | Only Recall is allowed; the user is told a step is waiting | Intake |

Span grammar: one or more of `<n>y`, `<n>m`, `<n>d`, in that order, without spaces, case-insensitive. A span outside `time_scale_limits` is refused; nothing runs.

**Intake** is one Chronicler model call with a structured answer: the skill; for a decree its kind (instant, timed, permanent), `until`, `about`, and for a zero-time decree the owners in scope; and the span when the user typed none. One input may hold both a note and something else ("advance 10 years, and from now on name towns in the old tongue"); intake then returns both, and the note is written first. It is given `world.yaml`, `world_notes.md`, `state.yaml`, `canon/general.md` and the last two chronicle entries.

### 10.3 Step

The span is the user's. If none was typed, intake chooses it: short during an important war, long in quiet times, within `time_scale_limits`.

The app splits the span into equal ticks no longer than the tick limit: 20 years, or 5 years while any conflict entity of type war is active.

For each tick:

1. **Start.** Open the pass record. Rebuild the index, which archives ended entities and restores approved revivals. Move due schedule entries to the inbox. Commit.
2. **Agents 1–7 in order.** For each: build the dossier and the brief, run the call (§10.1), then have the Chronicler model compare the report with the open boundaries, and pause if one is crossed (§10.9).
3. **Follow-up round.** The app collects the urgent requests addressed to agents that have already run and serves at most 3, one per agent, highest importance first, each as a `revision` call. Requests raised in a follow-up are ordinary. Unserved urgent requests wait for the next tick.
4. **Audit.** Build the packet, call Continuity, merge its branch, record the verdict and apply it (§9.1).
5. **End.** The Chronicler model writes the tick digest and open threads and picks texture; the app advances `date`, ages the texture pool and commits.

After the last tick: the Chronicler model writes the chronicle entry; the app checks `facts_used`, pushes, tags `P-NNNN` and shows the narrative.

Call limits, enforced by the app:

| Call type | Limit |
|---|---|
| Scheduled calls | 8 per tick, 7 without magic |
| Follow-ups | 1 per agent, 1 round, 3 per tick |
| Revision after the lint | 1 per call |
| Revision after the audit | 1 per violation, 3 per tick |
| Inquiries | 2 per step; extra ones are deferred |
| Ceiling | 16 sub-agent calls per tick; remaining work is carried to the next tick |

### 10.4 Dossier rule

Candidates for an agent's own files, in order, up to 30:

1. Seeds: entities named in mandatory items, in the agent's pending inbox items, and own entity files it read beyond its minimal set in its last call.
2. Own entities with a non-empty `ongoing` list.
3. One hop of links from the seeds.
4. Own entities in the affected regions.
5. Entities changed in the last 3 ticks.
6. Entities named in upstream events.
7. Own entities with the oldest `as_of`, to fill the remaining slots.

The first 12 candidates are delivered as `dossier.own`; 2 of those slots are reserved for rule 7. When more qualify than fit, the files left unattended longest go first. Each file comes with its reason; for rule 7 the reason states how long ago the file was current, and the agent applies change for that whole gap.

Foreign entity files an agent read in its last call are the first choice for the 4 paths of `dossier.foreign`.

With E active files in a domain, every file is revisited within E/2 ticks at worst.

### 10.5 Intervention

An Intervention is a Step with one addition: the decree is preflighted, then given to the agents as a mandatory item.

| Kind | Canon | Ends |
|---|---|---|
| Instant | No line | With the first tick. Its effects live in entity files. |
| Timed | Line with `until` | When the date passes |
| Permanent | Line without `until` | When a later decree replaces it |

1. Take a decree id. The kind, `until` and `about` come from intake.
2. Run preflight (§9.2). Decline, ask the user yes or no, or continue.
3. With a span, or with none given: run Step with the decree as a mandatory item in the first tick.
4. With a span of zero: run a zero-time pass. Only the owners in scope are called, then the audit.

A mandatory item lives for one tick. The audit of that tick writes its canon line, and agents meet it in canon from then on.

When the decree cap is reached, the user picks the decree to replace from a numbered list.

There is no cancel. A decree stays in force until its date passes or a later decree replaces it. The user can also Rewind the prompt that issued it.

### 10.6 Explore

No time passes. The Chronicler model takes the first path that fits.

| Situation | Path |
|---|---|
| A step is paused | Recall only; the answer says so |
| The record answers the question | Recall |
| The question touches an open boundary | Say it is not established and that the user can settle it by stating it |
| The question asks what happened or why, and the record does not say | Say it is not recorded |
| The question asks what will happen | Say that only the passing of time will tell |
| The question asks what something is like now, and the record is silent | Detail |

**Recall** gives the Chronicler model a read-only tool loop over the main folder: `find(name)`, a code lookup of names and aliases in the index including tombstones, and `read_file` over entity files, canon, technology and the chronicle, and over pass records when the user asks. It writes nothing to the repository, takes no prompt number and makes no tag; its reads go to a local application log. It answers in the world's voice, names any part that is not recorded, and says when a file was last current if its `as_of` is behind the present date.

**Detail:**

1. Open a pass record. The Chronicler model names the owner of the kind of fact asked, and a second agent only if the question plainly needs two. Never more.
2. Call each agent in `explore` mode (§10.1).
3. Audit. On a violation, the agent gets one revision and the audit runs once more.
4. On failure, reset local `master` to the last tag and answer by Recall, saying the detail could not be established. Nothing was pushed.
5. On success, push and tag. Answer from the merged files and mark the new details as newly established.

### 10.7 Rewind

Rewind undoes the last state-changing prompt. It is all code.

1. The target is the highest live `P-` tag.
2. If any commit between the previous tag and the tip is not the Chronicler's, stop and report.
3. Tag the tip `rewound/P-NNNN` and push the tag.
4. Reset `master` to the previous live tag and force-push with lease.
5. Report what was undone, the date the world is back at, and the number of commits.

- Repeated Rewind walks back one prompt at a time.
- Rewinding an Inquiry answer returns the step to its paused state.
- Rewinding a prompt that paused a step abandons the step.
- Genesis cannot be rewound.

### 10.8 Genesis

Genesis runs when the world folder does not exist.

1. **Premise.** The user submits the premise of the world as plain text, optionally with one image, which the Chronicler model receives as vision input. The premise may name a known world or describe a completely new imaginary one.
2. **Questions.** The Chronicler model may ask the user up to three questions about the simulation, one at a time, each only after the previous answer. It may ask fewer, or none. The app counts them and stops at three.
3. **World files.** The Chronicler model writes `world.yaml`, the canon files with the open boundaries, the technology files and the first `state.yaml`. Whatever the premise and the answers leave unsaid, it decides. For a known world it writes what it knows of that world at the starting date, within the same caps; what does not fit is not canon and is left for agents to establish later.
4. **Entity files.** The Chronicler model writes the starting entity files of every domain folder itself. No domain agent is called during Genesis. From the first step on, each file belongs to its domain agent.
5. **Checks.** The app validates and lints everything written: schema, calendar, dates, canon caps, paths. Continuity then audits the starting files once. A failure of either gets one correction by the Chronicler model.
6. **Record.** The premise, the image and the questions with their answers are stored under `genesis/`. The pass record is `ticks/P-0001-genesis.md`.
7. The app builds the index, writes chronicle entry 0, pushes and tags `P-0001`. The world is ready for the first step.

### 10.9 Inquiry

An Inquiry is raised only when the simulation needs a fact that only the user can give: the world leaves it undefined on purpose, and no rule lets an agent decide it. Large events that the rules allow are decided by the agents.

1. **Detection.** An agent lists the question in `inquiries` and leaves the event out. The Chronicler model compares every report with the open boundaries. Continuity reports late trips.
2. **Pause.** The app writes `paused`: prompt, tick, agent reached, remaining tick plan, the question, its lead-up, the raising event, deferred Inquiries and any pending instant decree. It commits, pushes and tags. The Chronicler model words the question to the user.
3. **Answer**, typed as a command:
   - **`define <text>`:** the user states what is true.
   - **`veto`:** the event does not happen and the boundary stays open.
   - **`delegate`:** the raising agent proposes a definition within the rules, which is then treated as a Define.
4. **Resume.** The answer is preflighted and becomes a mandatory item. The raising agent applies it in a `revision` call and the tick continues with the agents after it. The audit records the answer and resolves the boundary.
5. **Late trip.** After the answer, the tick is reset to the raising agent's commit and re-run from there. [Open]

### 10.10 A call that fails outright

Three cases: the 50-turn guard stops a call, the report is still invalid after its one correction, or the API fails after the SDK's own retries.

1. The call branch is discarded and the call is run once more from scratch.
2. If it fails again, the tick is discarded: local `master` is reset to the end of the last finished tick.
3. The step ends early there. The chronicle entry and narrative cover the finished ticks, the prompt is pushed and tagged as usual, and the user is told which agent failed and how much of the span was not simulated.
4. If no tick finished, the prompt is abandoned: reset to the last tag, nothing tagged, the user told why.

The same applies to a failed audit call. A tick is never merged with an agent missing. A crashed application is not resumed: the guard of the next prompt (§10.2) abandons the unfinished work.

### 10.11 Note

The user states a standing wish that is not a fact of the world. No time passes and no sub-agent is called.

1. Intake recognises the note and returns its text, and the id of any earlier note it replaces.
2. The Chronicler model writes the new version of `world_notes.md`; the app checks the format and the caps.
3. The app commits, pushes and tags `P-NNNN`, and confirms the note to the user in one line.

A note written alone is a state-changing prompt and can be rewound. A note that arrives with a Step or an Intervention is written before the first tick, in the same prompt. While a step is paused, a note is refused until the Inquiry is answered.

The note takes effect from the next call. It does not rename or rewrite what already exists; for that the user issues a decree.

---

## 11. Narration

The Chronicler model writes one chronicle entry per step, and the app shows it as the narrative.

- **Spine:** the events that drive the step, in order, mostly importance 4–5 plus any tied to open threads.
- **Presence:** every tick gets at least a sentence.
- **Margins:** minor events and flavour as background, about a quarter of the text, adjustable in `narration`.
- **Hindsight** is allowed only along a real `caused_by` link.
- **Narrator rule:** wording and order are free. Names, numbers and causes come only from reports and files.
- The narrative never suggests the user's next action.
- World effects do not depend on narration. Agents record consequences whether or not they are told.

---

## 12. Document access

W = writes, R = always given or in the minimal set, r = may read through `read_file` (logged), — = never.
"App" is the code; "Chronicler model" is what the app passes into Chronicler model calls.

| Document | Written by | App | Chronicler model | Domain agents | Continuity |
|---|---|---|---|---|---|
| `world.yaml` | Genesis, once | R | R | R | R |
| `world_notes.md` | App, text by the Chronicler model | W | R (every call) | R (text in the brief) | R (text in the brief) |
| `genesis/` | App, at Genesis | W | — | — | — |
| `prompts/` | Maintainer | R | — | — | — |
| `canon/general.md` | Continuity | R (lint) | R | R | R/W |
| `canon/<domain>.md` | Continuity | R (lint) | r (Recall) | R (own) | R (changed domains), r (others) / W |
| `technology/general.yaml` | Continuity | R (lint) | r (Recall) | R | R/W |
| `technology/<domain>.yaml` | Owning agent | R (lint) | r (Recall) | R per §7.4 / W (own) | R (changed domains), r (others) |
| `state.yaml` | App | R/W | R | — | — |
| `inbox.yaml` | App | R/W | — | — (items in the brief) | — (items in the packet) |
| `index.yaml` | App | R/W | — (through `find`) | — (slices in the brief) | — (slice in the packet) |
| Own entity files | Owning agent | R (lint, index) | r (Recall) | R (dossier), r (others) / W | r |
| Foreign entity files | Their owner | R | r (Recall) | R (dossier paths), r (others) | r |
| `_archive/` | App | W | — | — | r (revival) |
| `ticks/` | App | W | r (Recall, on request) | — | — (extract in the packet) |
| `chronicle/` | App, text by the Chronicler model | W | R (last 2) | — | — |
| `master`, tags | App | W | — | — | — |
| Call branches | App | Creates, commits, merges, deletes | — | Files only, through `write_file` | Files only, through `write_file` |

At Genesis the Chronicler model also writes the first version of `world.yaml`, canon, technology, `state.yaml` and the entity files (§10.8).

---

## 13. Limits and budgets

| Item | Budget |
|---|---|
| Step span | 1 day to 100 years |
| Tick length | At most 20 years; at most 5 while a war is active |
| Entity body | About 400 words |
| Summary | 200 characters |
| Dossier | 30 candidates, 12 own files delivered, 2 of them reserved for the oldest files, 4 foreign paths |
| Reads beyond the minimal set | Unlimited, all logged |
| Model turns per call | 50, then the call is stopped |
| `upstream_events` | 12 lines |
| Tick digest / open threads | About 150 / 80 words |
| Canon | See §7.3 |
| Technology file | About 20 entries |
| World notes | 30 notes, 200 characters each |
| Texture pool | 10 items, 10 ticks each |
| Request left unanswered | 3 ticks, then a violation |
| `recently_ended` | Last 5 ticks |
| `revision` call / `explore` call | 3 files / 5 files written |
| Explore Detail | 2 domain agents, 1 revision each, 2 audits |
| Genesis | 1 image, 3 questions, 1 correction |
| Calls per tick | See §10.3 |
| Retry of a failed call | 1 |

---

## 14. Runtime requirements

- One computer. One application process per world repository, enforced by a lock file.
- Python with the official `anthropic` package, and git.
- An Anthropic API credential available to the application.
- One remote for the world repository, with credentials that work without a prompt. Only the application uses them: it fetches, pushes `master` and tags, and may force-push `master` for Rewind.
- The agent folder is created once at setup as a second worktree outside the main folder.
- Sub-agents have no credentials, no shell and no git. Their only reach is the three tools of §8.4.
- A model per role, set in configuration. The design does not depend on forcing a tool call, which several current models reject.
- Every sub-agent output is JSON checked against a schema: tool inputs through strict tool schemas, and the final report or verdict through a JSON schema sent as the required output format. The chosen models must support structured outputs.

---

## 15. Division of work

Model calls. This list is closed: anything not on it is code.

| Call | Role | When |
|---|---|---|
| Domain simulation, revisions, follow-ups, `explore` | Agents 1–7 | §10.1 |
| Audit, preflight | Continuity | §9 |
| Intake of free text, including the span when none was typed | Chronicler model | §10.2 |
| Comparing a report with the open boundaries | Chronicler model | After each domain call |
| Tick digest, open threads, texture picks | Chronicler model | End of each tick |
| Chronicle entry and narrative | Chronicler model | End of a step |
| Recall; choice of Explore path and of the owner for Detail | Chronicler model | §10.6 |
| Wording of an Inquiry | Chronicler model | §10.9 |
| Writing `world_notes.md` | Chronicler model | §10.11 |
| Genesis questions, world files and starting entity files | Chronicler model | §10.8 |

Done by code: parsing spans and commands; date arithmetic and tick splitting; the lock and the guard; every git operation; the order of agents and skipping Arcana; dossier building; upstream-event selection; brief and packet assembly; the tools and their policies; the read log; report validation; the lint; filing reports; inbox and schedule movement and the 3-tick rule; follow-up selection; call limits; the index, archive sweep and revival moves; mechanical findings for the packet; applying the verdict's revisions; the `facts_used` check; counters; commit subjects; tags; Rewind; failure handling.

The user's replies to the system's own questions are commands or choices, not text for a model to interpret: `define`, `veto`, `delegate`, yes or no, and a pick from a numbered list.

---

## 16. Open decisions

2. **Late boundary trips.** Resetting the tick to the raising agent's commit is the one exception to fix-forward (§10.9).
3. **Preflight rulings.** A decree may define what a boundary leaves open, and may introduce a technique outright, without confirmation (§9.2).
4. **Explore rulings.** History questions never trigger Detail; Recall takes no prompt number; stale files are disclosed (§10.6).
5. **Foreign commits.** A commit on `master` that the Chronicler did not make blocks the next prompt (§10.2). The alternative is to let such commits pass.
6. **Counters.** Tick, decree and Inquiry numbers are stored in `state.yaml`; the alternative is to derive them from file names.
7. **Numbers.** Every cap and budget in §7.3, §10.3 and §13 is a starting value.
8. **The inserted first tool call.** If a chosen model rejects an inserted `read_necessary_files` turn, the same content goes into the first message and is logged identically (§8.4).
9. **The Genesis audit.** One Continuity audit of the starting files is kept (§10.8); the alternative is the lint alone.
10. **War ticks.** The 5-year limit and the test "any active war entity" replace v8's unspecified "less during war" (§10.3).
11. **Existing prompts.** The eight system prompts and the two skills in the repository predate v9 and must be revised: no git instructions, tools instead of clones, full dates, no `needs`, v9's caps.

12. **World notes and sub-agents.** The notes are put into every sub-agent brief so that naming wishes reach the agents that create things (§7.9). The alternative is that only the Chronicler model reads them and passes wishes on case by case.
13. **World notes are not audited.** Ignoring a note is not a violation (§7.9). The alternative is to have Continuity enforce them.

Settled since v8: Genesis (§10.8), the single Chronicler (the lock file, §10.2), and the default models (§3.2): Continuity runs on the Chronicler's model, Claude Sonnet 5.5.
