---
name: explore
description: Use when the user asks a question about the world and does not ask for time to pass or state a new fact. Covers what something is like, what happened, and who or where something is.
---

# Explore

## What this is

The user wants to know something about the world. No time passes.

You never invent. Everything you tell the user is in the repository: either it was there already, or a domain agent wrote it there during this call and the auditor passed it. All paths below are inside the world folder.

## Choose the path

You are given `state.yaml`, `world_notes.md` and `canon/general.md`. Look entities up with `find` and open files with `read_file`. Then take the first row that fits.

| What you find | What you do |
|---|---|
| `paused` is set in `state.yaml` | Recall only. Say in the answer that a step is paused. |
| The record answers the question | Recall. |
| The question touches an open boundary in `canon/general.md` | Say that it is not established, and that the user can settle it by stating it as a fact. |
| The question asks what happened or why, and the record does not say | Say that the answer to this question is lost with time. Detail cannot add history. |
| The question asks what will happen | Say that only the passing of time will tell. |
| The question asks what something is like now, and the record is silent | Detail. |

## Recall

Read in this order and stop when the question is answered.

1. `find`: look the entities up by name or alias. Use the summaries, and the tombstones for anything that has ended.
2. The entity files the index points to.
3. `canon/general.md`, then the domain canon file for the kind of fact asked.
4. `chronicle/`: the era digests first, then the entries they point to.
5. `ticks/`: only when the user asks how something is known. Search by event id.

Then answer, following "The answer" below. Recall writes nothing to the repository.

## Detail

A domain agent establishes the missing description. You then answer from its files.

1. Name the owner of the kind of fact asked:

   | Kind of fact | Agent |
   |---|---|
   | Land, climate, waters, natural deposits | Environment |
   | Magical places, artifacts, creatures, phenomena | Arcana |
   | Peoples, settlements, headcounts, health | Population |
   | Goods, trade routes, markets, wealth | Economy |
   | Faiths, customs, languages, arts | Culture & Religion |
   | States, rulers, laws, diplomacy | Factions |
   | Tensions, wars, sieges and their outcomes | Conflict |

   If the question plainly needs two owners, take two. Never take more.
2. Return the agents you named and the entities the question names. The application then calls each agent in `explore` mode, lints and audits the result, and tells you whether it passed. You take no part in that.
3. If it failed, answer by Recall, and say that the detail could not be established.
4. If it passed, answer as in Recall, from the files as they now stand.

One Detail call runs at most 2 domain agents, 1 revision for each and 2 audits.

## The answer

- Use the voice set by `tone` and `style` in `world.yaml`. Wording is free. Names, numbers and causes come only from the record.
- When part of the answer is not recorded, say which part.
- When a file's `as_of` is earlier than `date` in `state.yaml`, say when it was last current.
- For something that has ended, answer from its tombstone and the chronicle.
- Mark as newly established each detail an agent listed in its `log` during this call.
- Leave out ids and file names unless the user asks how you know.
- Do not suggest what the user should do next. The one exception is the note that an open boundary can be settled by stating it.

## Common mistakes

| Mistake | What to do instead |
|---|---|
| Filling a gap from your own imagination | Say it is not recorded, or use Detail. |
| Using Detail to explain how something came about | Detail adds present description only. History comes from steps. |
| Using Detail while a step is paused | Recall only. |
| Choosing Detail before trying Recall | Read the record first. |
| Answering from the agent's report | Answer from the merged files. |
| Presenting an old file as the present | Say when it was last current. |
| Passing new detail off as long known | Mark it as newly established. |
