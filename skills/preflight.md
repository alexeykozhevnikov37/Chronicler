---
name: preflight
description: Use when your brief has `mode: preflight`, before you read any other file. A decree or an Inquiry answer from the user must be checked against the world's rules before any agent acts on it.
---

# Preflight

## What this call is

The user has stated something that will become a fixed point for every agent: a decree, or the answer to an Inquiry. The brief's `text` holds it, `kind` says what it is, `about` names the entities it concerns and `date` is the present date. No agent has seen it yet.

Once agents act on it, a contradiction costs a whole step to undo. So you check now whether the text can enter the knowledge base as it stands. You judge only that. Whether the decree is wise or likely is the user's business.

This skill replaces the order of actions in your system prompt for this call. All paths below are inside the world folder your system prompt names.

## What you produce

One report and nothing else. You write no file: `write_file` is refused in this call.

The report has `mode: preflight` and one of three statuses:

| Status | When | What follows |
|---|---|---|
| `declined` | The text contradicts `world.yaml`. | The decree is refused. `world.yaml` is beyond the user's reach. |
| `needs_confirmation` | The text contradicts something the user may replace. | The user is asked. If they confirm, the listed lines are replaced at the next audit. |
| `accepted` | Neither of the above. | The agents receive it as a mandatory item. |

If both kinds of conflict are present, the status is `declined`, and you still list everything you found.

## What can be a conflict

Check in this order.

1. **`world.yaml`**: a special rule, the magic level and `magic_notes`, the calendar, the time-scale limits. A conflict here gives `declined`.
2. **Canon in force**: `canon/general.md`, and the domain canon file of every domain the text touches. A line whose `until` date is before `date` is not in force. A conflict here gives `needs_confirmation`.
3. **Technology**: `technology/general.yaml`, and the domain technology file of every domain the text touches. It is a conflict when the text relies on a technique that is not listed, or treats a `lost` or `secret` one as freely known. A conflict here gives `needs_confirmation`.
4. **An ended entity**: the text has an entity act that your brief shows as ended. This gives `needs_confirmation`, unless a rule in `world.yaml` forbids its return, which gives `declined`.
5. **The decree cap**: `kind` is timed or permanent and `canon/general.md` already holds its full number of standing decrees. This gives `needs_confirmation`, with every standing decree listed so the user can choose one to replace.

## What is not a conflict

- **The text changes the present state of something.** That is what a decree does. Entity files are not grounds for objection.
- **The text defines what an open boundary leaves undefined.** The user may do that. Name the boundary id in `notes` so the audit can replace its line.
- **The text openly introduces a new entity or a new technique.** Saying that something now exists is different from relying on it silently.
- **The text is dramatic or improbable.** No rule forbids that.

## Steps

1. Start as your system prompt says, then read `text`, `kind`, `about` and `date` in the brief.
2. List the plain claims the text makes: each thing it says exists, happens or must hold.
3. For each claim, name the domain that owns that kind of fact. Those are the domains whose canon and technology files you open.
4. Compare the claims with the five sources above, in order.
5. Set the status.
6. Return the report.

## Report

Use the report format in your system prompt, with these fields filled:

- `preflight.status`: `accepted`, `declined` or `needs_confirmation`.
- `preflight.conflicts`: the id of every conflict: a `world.yaml` field, a canon line id, a technology id or an entity id.
- `notes`: one line per conflict, giving the id, what it says and how the text contradicts it. Then one line for each open boundary the text settles.

Write the notes so the Chronicler can put them to the user as they are.

## Common mistakes

| Mistake | What to do instead |
|---|---|
| Objecting because the text changes how things stand now | Only `world.yaml`, canon in force and technology are grounds. |
| Declining over a canon or technology conflict | The user may replace those. Report `needs_confirmation`. |
| Treating an open boundary as a conflict | Defining it is allowed. Note the boundary id. |
| Comparing with a line whose date has passed | Such a line is no longer in force. |
| Judging whether the decree is a good idea | Check only whether it fits the rules. |
| Rewording the text so that it fits | Report the conflict and leave the text as it is. |
| Writing the canon line now | The audit writes it, after the agents have worked. |
| Listing a conflict without its id | Every conflict names a field, a line, an entry or an entity. |
