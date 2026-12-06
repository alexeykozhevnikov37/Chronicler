# Chronicler: System Specification (v8)

A multi-agent simulation that advances an imaginary world through time, stores it in a git repository and reports it to the user as narrative history.
Items marked [Open] are collected in §16. All numbers are starting values to tune.

---

## 1. Purpose and scope

The Chronicler is a coordinator agent. On each user prompt it moves the world forward by a span of time, applies a user decree, or answers a question. It delegates each domain to a specialised sub-agent. All world state lives in one git repository. The Chronicler turns the agents' results into narrative in the world's tone.

- History is sweeping and epic, not character-driven.
- Each world has its own folder in the repository.
- Each world sets a magic level: `none`, `low`, `medium` or `high`.
- Invariant: nothing is told to the user that is not recorded in the repository.

---

## 2. Design principles

1. **One copy of each fact.** An entity file's frontmatter is the record. The index is a generated view. Pass records are a cold log.
2. **One writer per file, one owner per fact.**
3. **Strictly sequential agents** in a fixed order.
4. **Small, curated inputs.** Each call gets a brief, a capped dossier and a strict report format.
5. **Mechanics in a script, judgment in agents.**
6. **Fix forward.** A violation gets one revision from its owner. Later agents are not re-run.
7. **Git is the ledger.** Only the Chronicler writes `main`. Each agent call lives on a short-lived call branch. Every state-changing prompt ends in a push and a tag.
8. **Events flow down the pipeline; requests flow up.** Later agents receive earlier agents' events. An agent changes an earlier agent's domain only by sending it a request.

---

## 3. Actors

### 3.1 Chronicler

- Coordinator and narrator, on a stronger model than the domain agents.
- Skills: step, intervention, explore, rewind, genesis. [Open: genesis]
- Only writer of `main`, tags, `state.yaml`, `inbox.yaml`, `index.yaml`, `_archive/`, `chronicle/` and `ticks/`.
- Never writes an entity, canon or technology file, except to seed them at Genesis.

### 3.2 Sub-agents

Each runs in its own sandbox with its own clone. They are called one at a time, in this order.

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
- Domain agents (1–7) run on a small, fast model. [Open: Continuity's model]
- A sub-agent never spawns a sub-agent.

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
| Prompt | One user message that triggers an action. State-changing prompts are numbered and tagged `P-NNNN`. |
| Step | One user action that moves time. It consists of one or more ticks. |
| Tick | One full pass through the agent pipeline. It covers at most 20 years, less during war. |
| Pass | A tick, or a zero-time run of some agents (zero-span decree, Explore Detail, Genesis). |
| Entity | Anything with its own file: a region, settlement, state, faith, war, artifact and so on. |
| Decree | A fixed fact stated by the user. Agents work out its consequences and do not question it. |
| Mandatory item | A decree, an Inquiry answer or a Genesis setup fact, given to agents for one tick. |
| Boundary | Something the world deliberately leaves undefined. Crossing one triggers an Inquiry. |
| Inquiry | A pause in which the system asks the user for a fact only the user can give. |
| Brief | The input the Chronicler builds for one agent call. |
| Dossier | The list of entity files an agent may read in one call, inside the brief. |
| Report | The structured output of one agent call. |
| Event | Something that happened, stated in a report. Later agents receive the relevant ones. |
| Request | An inbox item asking another owner to change its files. |
| Follow-up | A short second call of an agent in the same tick, to apply an urgent request. |
| Call branch | The git branch one agent call works on. |
| Packet | The audit input the script builds for Continuity. |

---

## 5. World configuration: `world.yaml`

Written once at Genesis and immutable. Any change to it fails the lint.

| Field | Content |
|---|---|
| `name` | The world's name |
| `tone`, `style` | The narrative voice |
| `magic` | `none`, `low`, `medium` or `high`. It sets how often and how visibly magic acts. With `none`, any supernatural event written as fact is a violation. |
| `magic_notes` | Free text that refines the magic level and overrides the defaults |
| `start_date`, `calendar` | The first date, and the months and seasons |
| `time_scale_limits` | Shortest and longest span of a step (default 1 month to 100 years) |
| `special_rules` | World rules, such as "The dead stay dead" |

There is no technology field. Technology lives in `technology/`.

---

## 6. Repository layout

```
worlds/<world>/
  world.yaml                    immutable
  state.yaml
  inbox.yaml
  index.yaml                    generated
  canon/                        general.md, environment.md, arcana.md, population.md,
                                economy.md, culture.md, factions.md, conflicts.md
  technology/                   general.yaml, arcana.yaml, population.yaml, economy.yaml,
                                culture.yaml, factions.yaml, conflicts.yaml
  environment/ arcana/ population/ economy/ culture/ factions/ conflicts/
    <entity>.md                 current state of one entity
  _archive/<domain>/            files of ended entities
  chronicle/                    P-NNNN-<date>.md (one per step), eras/era-NN.md
  ticks/                        NNNN.md (one per tick), P-NNNN-<kind>.md (zero-time passes)
```

Git refs:

| Ref | Meaning |
|---|---|
| `main` | The ledger. Only the Chronicler pushes to it. |
| `call/<pass>-<n>-<agent>` | One agent call. Deleted after its merge. |
| `P-NNNN` | The end of a state-changing prompt, including a pause. |
| `rewound/P-NNNN` | A prompt that was rewound. Its `P-` tag is no longer live. |
| `abandoned/<hash>` | Work of an unfinished prompt, kept when the repository is reset. |

Tags are repository-wide. Prompt numbers are never reused: the next number is one more than the highest among `P-` and `rewound/P-` tags.

---

## 7. Documents

### 7.1 Entity file

Frontmatter:

| Field | Content |
|---|---|
| `id`, `name`, `aliases`, `type` | Identity |
| `status` | `active` or `ended` |
| `region` | Where it is. For a state: the lands it holds now. |
| `summary` | At most 200 characters, stating the present condition. Other agents see only this. Population puts the headcount here. |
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
3. **Archived.** The script moves the file to `_archive/<domain>/` once no active entity links to it. Until then it sends an unlink request to each linking owner.
4. **Tombstone.** The index keeps a record for good, so an ended entity is not mistaken for one that never existed. Nothing under `_archive/` enters a dossier.
5. **Revival.** An agent proposes it in `shared_proposals`. Continuity rules in the audit. The script restores the file at the start of the next tick.

### 7.2 `index.yaml`

Generated from frontmatter and fully derivable. Agents never read it; slices arrive in briefs.

- **Active section:** id, name, type, owner, status, region, summary, links, ongoing, `as_of`.
- **Tombstones:** built from the frontmatter of archived files: id, name, aliases, type, region, fate, epitaph (the last summary) and end date.

### 7.3 Canon

Canon holds settled facts and rules. The present state of things belongs in entity files. Only Continuity writes canon; the Chronicler seeds it at Genesis.

Line format:

```
- [id] (about: entity-ids) text (source: event, decree or Inquiry id) [until: date]
```

- **`canon/general.md`** has three parts: world-level facts, open boundaries (each with `TRIPWIRE:` text), and decrees that touch more than one domain.
- **Placement test:** would an agent of another domain contradict this if it did not know it? If yes, the line goes in `general.md`; otherwise in the owner's domain file. No line appears twice.
- **Reading:** a domain agent reads `general.md` and its own file. Continuity reads `general.md` and the files of domains that changed. The Chronicler reads `general.md`.
- **Decrees:** a timed decree has a line with `until`, a permanent decree a line without. An instant decree has no line.
- **Deletion:** a line goes when its `until` date has passed, when every entity in its `about` has ended, when a later decree replaces it, or when its boundary is resolved.
- **Pinned lines:** when a violation carried over from the last tick is still open, Continuity writes the version that stands into the losing agent's domain file. Pins are reviewed in every audit and deleted once the file agrees.

Caps, enforced by the lint on Continuity's branch:

| Part | Cap | At the cap |
|---|---|---|
| World-level lines in `general.md` | 30 | Merge or retire in the same call |
| Open boundaries | 15 | Merge two related boundaries |
| Standing decrees | 20 | Preflight asks the user which decree to replace |
| Each domain file | 40 | Merge or retire in the same call |
| Any line | 200 characters | Shorten it |

Retirement order: satisfied pins, then lines an entity file already states, then merges of lines with the same `about`.

Open boundary lifecycle:

1. **Created** at Genesis, or by Continuity when an Inquiry answer opens a new unknown.
2. **Read** by every domain agent on every call, and compared with every report by the Chronicler.
3. **Tripped** when an agent raises it in `inquiries`, the Chronicler spots it in a report, or Continuity spots it in the audit (a late trip).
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

Read matrix:

| Reader | general | population | economy | culture | factions | conflicts | arcana |
|---|---|---|---|---|---|---|---|
| Environment | ✓ | ✓ | ✓ | | | | |
| Arcana | ✓ | | | | | | ✓ |
| Population | ✓ | ✓ | | | | | ✓ |
| Economy | ✓ | ✓ | ✓ | | ✓ | | |
| Culture & Religion | ✓ | | | ✓ | | | ✓ |
| Factions | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | |
| Conflict | ✓ | | ✓ | | ✓ | ✓ | ✓ |
| Continuity | ✓ | Files of the domains that changed | | | | | |

Reading a later agent's file means reading last tick's state.

### 7.5 `state.yaml`

| Field | Content | Updated |
|---|---|---|
| `date` | Current in-world date | End of each tick |
| `era_capsule` | About 80 words: era name, dominant dynamics, open threads | End of each tick |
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

`ticks/NNNN.md` for a tick, `ticks/P-NNNN-<kind>.md` for a zero-time pass. A record holds a header (period, era capsule, last tick digest, call counter), then for each call its brief and report, then the Chronicler's notes and Continuity's verdict. It is written before the audit. Nothing reads old records by default; Recall searches them by event id on request.

### 7.8 Chronicle

One entry per step, named by the prompt that completed it. Its frontmatter lists the prompts and ticks covered and `facts_used`; the script checks that every id resolves. An era digest of about 500 words is written when the era changes. The Chronicler reads the last two entries and the latest digest.

---

## 8. Contracts

### 8.1 Brief for a domain agent

| Field | Content |
|---|---|
| `mode` | `tick` or `explore` |
| `period` | Date range, or none for a zero-time call |
| `base`, `branch` | The commit to start from and the call branch to push |
| `mandatory` | Items the agent must apply, each with id, text, `about`, and the canon lines it replaces |
| `inbox` | All pending items addressed to this agent |
| `era_capsule`, `last_tick_digest` | From `state.yaml` |
| `upstream_events` | Events from earlier agents this tick, at most 12 lines |
| `dossier.own` | Paths of own entity files, at most 12, each with a reason |
| `dossier.foreign` | Index summaries of foreign entities, and at most 4 paths |
| `recently_ended` | Relevant tombstones from the last 5 ticks |
| `revision` | Filled in a narrow call: errors to fix or items to apply |
| `question`, `date` | Explore only |

Upstream events are selected in two passes: first those of importance 4 or more or touching a seed, then others touching dossier entities.

### 8.2 Brief for Continuity

| Mode | Content |
|---|---|
| `audit` | The packet (§9.1) |
| `preflight` | `text`, `kind`, `about` with the status of each entity, `date` |

### 8.3 Report of a domain agent

| Field | Content |
|---|---|
| `events` | Each with `id`, `summary`, `caused_by`, `affects`, `importance` (1–5) |
| `inbox_done` | Answers to inbox items: `id`, `result` (`done` or `rejected`), `note` |
| `inbox_out` | Requests: `to`, `kind`, `about`, `when`, `urgent`, `text` |
| `schedule` | Entries with `date`, `about`, `what` |
| `shared_proposals` | Entries with `target` (`canon` or `technology`), `text`, `reason`. Also used to ask for a revival. |
| `inquiries` | A question and the boundary it touches |
| `needs` | Ids of entities the agent needed but could not read. They become seeds in its next dossier. |
| `log` | Every assumption and problem. Tags: `[contradiction]`, `[high]`. |

Event ids are built from tick and agent, such as `evt-T37-eco-2`, so no counter is needed. The agent codes are env, arc, pop, eco, cul, fac and con. An event's `summary` must be understandable alone, because other agents see only that line.

### 8.4 Rules for every domain agent

- Read only `world.yaml`, `canon/general.md`, the agent's own canon file, its technology files (§7.4) and the paths in its dossier.
- Write only its own folder and its own technology file, in one commit on its call branch.
- Treat mandatory items and upstream events as fixed. If an event contradicts the agent's files, follow the event and log `[contradiction]`.
- State only facts of its own domain. Copy foreign facts from their owner's summary, or name the entity in `needs`.
- Use only technology that is listed.
- Scale change to the length of the period. A quiet period is a valid result. Date every event and spread events through the period.
- Leave every file in `dossier.own` current.
- Raise an Inquiry only for a fact that only the user can give. Decide everything else. Leave out what `world.yaml` forbids.

### 8.5 Call kinds

| Call | For | Limits |
|---|---|---|
| `tick` | Normal simulation of a period | — |
| `tick` with `revision` | Fixing lint errors, applying an audit correction, a follow-up for urgent requests, applying an Inquiry answer. The period is already simulated. | At most 3 files |
| `explore` | Adding description of the present state so a question can be answered | At most 5 files. No events, status changes or technology changes. |
| `audit` | Continuity, at the end of every pass | — |
| `preflight` | Continuity, before a decree or Inquiry answer reaches the agents | Writes nothing |

### 8.6 Precedence and conflicts

When two sources disagree, precedence is: `world.yaml`, then canon and decrees, then the owner of the fact, then the earlier agent in the tick.

| Conflict | Caught by | Outcome |
|---|---|---|
| Two agents write one file | Cannot occur: one owner per file, and the lint rejects writes outside the agent's paths | — |
| Two agents create the same thing | Duplicate guard in the lint | The second agent links to the existing entity |
| Two files state one fact differently | Continuity | The owner's version stands; the other agent revises |
| A later agent disputes an earlier event | Its `[contradiction]` log line | The event stands for the tick; Continuity rules |
| An agent breaks canon, a decree or `world.yaml` | Lint or Continuity | The agent revises |

---

## 9. Continuity

Continuity rules on what is wrong and who must fix it. It never edits an entity file or a domain technology file.

### 9.1 Audit

Input is the packet, built by the script and delivered as the brief:

- the changes since the pass began, limited to entity folders and technology files, grouped by call, with each call's mode and period;
- per call: mandatory items, events, inquiries, tagged log lines, shared proposals;
- pending inbox items;
- index records for the entities touched, the entities they link to and the tombstones they reference;
- mechanical findings: expired canon lines, canon lines whose entities have all ended, tombstone ids in changed text, requests unanswered for 3 ticks, pinned lines, violations carried over.

Continuity also reads `world.yaml`, `canon/general.md`, `technology/general.yaml`, and the canon and technology files of the domains that changed. It opens an entity file only when a change cannot be judged from the diff.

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

Not violations: a mismatch covered by a pending request, a file with an older `as_of`, an unusual event that no rule forbids.

A late boundary trip is reported, not ruled on.

Writes in an audit:

- canon lines for the timed and permanent decrees and the Inquiry answers among the mandatory items, with the lines they replace deleted;
- accepted canon proposals and foundations;
- deletions of expired and orphaned lines, and pins;
- merges that keep each file within its cap.

Verdict fields: `result`, `violations` (agent, file, rule, version that stands, fix), `mandatory`, `proposals`, `revivals`, `canon_changes`, `inquiries`, `pending`, `notes`.

After the verdict, each violation gets one revision by the named agent, at most 3 per tick. A violation still open is carried to the next tick as an inbox item and pinned in canon at the next audit.

### 9.2 Preflight

Run before any agent sees a decree or an Inquiry answer. It writes nothing.

| Status | When | What follows |
|---|---|---|
| `accepted` | No conflict | The agents receive the text as a mandatory item |
| `declined` | It contradicts `world.yaml` | The decree is refused |
| `needs_confirmation` | It contradicts a canon line in force or the technology files, has an ended entity act, or exceeds the decree cap | The user is asked. On confirmation, the conflicting lines are replaced in the next audit. |

Not conflicts: changing the present state of something, defining what an open boundary leaves undefined, and openly introducing a new entity or technique. Relying on an unlisted technique without introducing it is a conflict.

---

## 10. Processes

### 10.1 One agent call

1. The Chronicler pushes `main` and names a call branch and a base commit in the brief.
2. The sub-agent pulls, creates the branch from the base, edits its files, commits once and pushes the branch. Its reply is the report.
3. The Chronicler fetches the branch and lints the difference from `main`.
4. On a failed lint, the agent gets one revision on the same branch. If the lint fails again, only the passing files are merged and the failure is noted.
5. The script files the report: it stores it in the pass record and merges its requests, answers and schedule entries.
6. The Chronicler squash-merges the branch into `main` as one commit of its own, rebuilds the index, pushes `main` and deletes the branch.

The Chronicler's commit subjects start with the world in brackets: `[valdoria] T37 Y431 Sum | Economy: Grain crisis in Karth.`

### 10.2 Every prompt

1. Run the guard: `main` must be at the latest live `P-` tag, locally and on the remote, with a clean tree and no call branch left over. Otherwise the unfinished work is tagged `abandoned/<hash>` and the repository is reset to the tag. Commits the Chronicler did not make are never discarded; they block the prompt.
2. Read `world.yaml`, `state.yaml`, `canon/general.md`, the last two chronicle entries and the latest era digest.
3. Route:

| Prompt | Skill |
|---|---|
| Time should pass | Step |
| The user states a fact | Intervention |
| A question | Explore |
| "Rewind" | Rewind |
| A new world | Genesis |
| Anything, while `paused` is set | Only an Inquiry answer, Recall or Rewind |

### 10.3 Step

Choose the span: the user's, or short during an important war and long in quiet times, within `time_scale_limits`. Split it into ticks of at most 20 years.

For each tick:

1. **Start.** Open the pass record. Rebuild the index, which archives ended entities and restores approved revivals. Move due schedule entries to the inbox. Push `main`.
2. **Agents 1–7 in order.** For each: build the dossier and the brief, run the call (§10.1), then compare the report with the open boundaries and pause if one is crossed (§10.9).
3. **Follow-up round.** Collect the urgent requests addressed to agents that have already run. Serve at most 3, one per agent, highest importance first, each as a `revision` call. Requests raised in a follow-up are ordinary. Unserved urgent requests wait for the next tick.
4. **Audit.** Build the packet, call Continuity, merge its branch, record the verdict and apply it (§9.1).
5. **End.** Write the tick digest and era capsule, advance `date`, update the texture pool. Commit and push.

After the last tick: write the chronicle entry, check its `facts_used`, write an era digest if the era changed, push, tag `P-NNNN` and return the narrative.

Spawn limits:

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

1. Seeds: entities named in mandatory items, in the agent's pending inbox items, and in its last `needs`.
2. Own entities with a non-empty `ongoing` list.
3. One hop of links from the seeds.
4. Own entities in the affected regions.
5. Entities changed in the last 3 ticks.
6. Entities named in upstream events.
7. Own entities with the oldest `as_of`, to fill the remaining slots. At least 2 slots are reserved for this.

When more qualify than fit, the files left unattended longest go first. Each file comes with its reason; for rule 7 the reason states how long ago the file was current, and the agent applies change for that whole gap.

With E active files in a domain, every file is revisited within E/2 ticks at worst.

### 10.5 Intervention

An Intervention is a Step with one addition: the decree is preflighted, then given to the agents as a mandatory item.

| Kind | Canon | Ends |
|---|---|---|
| Instant | No line | With the first tick. Its effects live in entity files. |
| Timed | Line with `until` | When the date passes |
| Permanent | Line without `until` | When a later decree replaces it |

1. Take a decree id and classify the decree.
2. Run preflight (§9.2). Decline, ask the user to confirm, or continue.
3. With a span, or with none given: run Step with the decree as a mandatory item in the first tick.
4. With an explicit span of zero: run a zero-time pass. Only the owners of the entities in scope are called, then the audit.

A mandatory item lives for one tick. The audit of that tick writes its canon line, and agents meet it in canon from then on.

There is no cancel. A decree stays in force until its date passes or a later decree replaces it. The user can also Rewind the prompt that issued it.

### 10.6 Explore

No time passes. Take the first path that fits.

| Situation | Path |
|---|---|
| A step is paused | Recall only; the answer says so |
| The record answers the question | Recall |
| The question touches an open boundary | Say it is not established and that the user can settle it by stating it |
| The question asks what happened or why, and the record does not say | Say it is not recorded |
| The question asks what will happen | Say that only the passing of time will tell |
| The question asks what something is like now, and the record is silent | Detail |

**Recall** answers from the index, entity files, canon and the chronicle, and from pass records on request. It writes nothing, takes no prompt number and makes no tag. It answers in the world's voice, names any part that is not recorded, and says when a file was last current if its `as_of` is behind the present date.

**Detail:**

1. Open a pass record and name the owner of the kind of fact asked. Take a second agent only if the question plainly needs two. Never more.
2. Call each agent in `explore` mode (§10.1, without the merge).
3. Audit. On a violation, the agent gets one revision and the audit runs once more.
4. On failure, delete the call branches, reset to the last tag and answer by Recall, saying the detail could not be established.
5. On success, merge, push and tag. Answer from the merged files and mark the new details as newly established.

### 10.7 Rewind

Rewind undoes the last state-changing prompt.

1. The target is the highest live `P-` tag.
2. If any commit between the previous tag and the tip is not the Chronicler's, stop and report.
3. Tag the tip `rewound/P-NNNN` and push the tag.
4. Reset `main` to the previous live tag and force-push with lease.
5. Report what was undone, the date the world is back at, and the number of commits.
6. Re-read the state and treat everything said after that prompt as void.

- Repeated Rewind walks back one prompt at a time.
- Rewinding an Inquiry answer returns the step to its paused state.
- Rewinding a prompt that paused a step abandons the step.
- Genesis cannot be rewound.

### 10.8 Genesis [Open]

1. Ask the user for tone, style, magic level and notes, starting technology, map and peoples, special rules and boundaries.
2. Write `world.yaml`, canon (with the open boundaries), technology and `state.yaml`.
3. Call each agent once with no period and the setup facts as mandatory items, to seed its folder. Audit.
4. Build the index, write chronicle entry 0 and tag `P-0001`.

### 10.9 Inquiry

An Inquiry is raised only when the simulation needs a fact that only the user can give: the world leaves it undefined on purpose, and no rule lets an agent decide it. Large events that the rules allow are decided by the agents.

1. **Detection.** An agent lists the question in `inquiries` and leaves the event out. The Chronicler compares every report with the open boundaries. Continuity reports late trips.
2. **Pause.** The Chronicler writes `paused`: prompt, tick, agent reached, remaining tick plan, the question, its lead-up, the raising event, deferred Inquiries and any pending instant decree. It commits, pushes, tags and asks the user.
3. **Answer.**
   - **Define:** the user states what is true.
   - **Veto:** the event does not happen and the boundary stays open.
   - **Delegate:** the raising agent proposes a definition within the rules, which is then treated as a Define.
4. **Resume.** The answer is preflighted and becomes a mandatory item. The raising agent applies it in a `revision` call and the tick continues with the agents after it. The audit records the answer and resolves the boundary.
5. **Late trip.** After the answer, the tick is reset to the raising agent's commit and re-run from there. [Open]

---

## 11. Narration

The Chronicler writes one chronicle entry per step and returns one narrative.

- **Spine:** the events that drive the step, in order, mostly importance 4–5 plus any tied to open threads.
- **Presence:** every tick gets at least a sentence.
- **Margins:** minor events and flavour as background, about a quarter of the text, adjustable in `narration`.
- **Hindsight** is allowed only along a real `caused_by` link.
- **Narrator rule:** wording and order are free. Names, numbers and causes come only from reports and files.
- The narrative never suggests the user's next action.
- World effects do not depend on narration. Agents record consequences whether or not they are told.

---

## 12. Document access

W = writes, R = reads on every call, r = reads when named, o = on demand, — = never.

| Document | Written by | Chronicler | Domain agents | Continuity |
|---|---|---|---|---|
| `world.yaml` | Genesis, once | R | R | R |
| `templates/` prompts | Maintainer | R (every call) | — | — |
| `canon/general.md` | Continuity | R | R | R/W |
| `canon/<domain>.md` | Continuity | o | R (own) | R (changed domains) / W |
| `technology/general.yaml` | Continuity | o | R | R/W |
| `technology/<domain>.yaml` | Owning agent | o | R per §7.4 | R (changed domains) |
| `state.yaml` | Chronicler | R/W | — | — |
| `inbox.yaml` | Chronicler, through the script | R/W | — (items in the brief) | — (items in the packet) |
| `index.yaml` | Script | R | — (slices in the brief) | — (slice in the packet) |
| Own entity files | Owning agent | r | R/W (dossier) | r (when a diff is unclear) |
| Foreign entity files | Their owner | — | r (path in the brief) | r |
| `_archive/` | Script | — | — | o (revival) |
| `ticks/` | Chronicler, through the script | W, o | — | — (extract in the packet) |
| `chronicle/` | Chronicler | R (last 2 and digest) / W | — | — |
| `main`, tags | Chronicler | W | — | — |
| Call branches | The agent called | Reads, merges, deletes | W (own) | W (own) |

---

## 13. Limits and budgets

| Item | Budget |
|---|---|
| Step span | 1 month to 100 years |
| Tick length | At most 20 years, shorter during war |
| Entity body | About 400 words |
| Summary | 200 characters |
| Dossier | 30 own files, 4 foreign paths, 2 slots reserved for the oldest files |
| `upstream_events` | 12 lines |
| Tick digest / era capsule / era digest | About 150 / 80 / 500 words |
| Canon | See §7.3 |
| Technology file | About 20 entries |
| Texture pool | 10 items, 10 ticks each |
| Request left unanswered | 3 ticks, then a violation |
| `recently_ended` | Last 5 ticks |
| `revision` call / `explore` call | 3 files / 5 files |
| Explore Detail | 2 domain agents, 1 revision each, 2 audits |
| Calls per tick | See §10.3 |

---

## 14. Runtime requirements

- Python 3.7 or later. Git commands are available to agents.
- One shared remote. Every clone is a full clone.
- Credentials that work without a prompt.
- The Chronicler may force-push `main`, create tags and delete call branches.
- Sub-agents may push only `call/` branches.
- One Chronicler at a time per repository. Nothing enforces this yet.
- A sub-agent has the whole repository on disk. Reading only the brief's paths is enforced by its prompt, or by a sparse checkout where the platform allows one.

---

## 15. Open decisions

1. **Genesis.** A skill is assumed (§10.8) but was never approved.
2. **Continuity's model.** The audit is the hardest reasoning in the system. Recommended: the Chronicler's model.
3. **Late boundary trips.** Resetting the tick to the raising agent's commit is the one exception to fix-forward (§10.9).
4. **Preflight rulings.** A decree may define what a boundary leaves open, and may introduce a technique outright, without confirmation (§9.2).
5. **Explore rulings.** History questions never trigger Detail; Recall takes no prompt number; stale files are disclosed (§10.6).
6. **Foreign commits.** A commit on `main` that the Chronicler did not make blocks the next prompt (§10.2). The alternative is to let such commits pass.
7. **Single Chronicler.** Whether the platform or a lock in the script guarantees it (§14).
8. **Counters.** Tick, decree and Inquiry numbers are stored in `state.yaml`; the alternative is to derive them from file names.
9. **Numbers.** Every cap and budget in §7.3, §10.3 and §13 is a starting value.