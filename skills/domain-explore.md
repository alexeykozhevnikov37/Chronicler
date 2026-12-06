---
name: explore
description: Use when your brief has `mode: explore`, before you read or write any file. A question about the world must be answered by adding detail to your own domain files, with no time passing.
---

# Explore

## What this call is

The user asked a question about the world, and the record does not answer it yet. The brief's `question` holds the question and `date` holds the present date. No time passes.

The Chronicler answers the user only from the repository. So your work is to put the missing detail into your own domain's files. It is not to answer the question yourself.

This skill replaces the order of actions in your system prompt for this call. Everything else in your system prompt still holds: your domain, your paths, your file-keeping rules and your tools.

## What you produce

1. **At most 5 files changed or created, all in your own domain folder.** The auditor reads every changed file in one pass, so the change set has to stay small.
2. **Sentences that describe how something is on `date`.** History enters the world only through ticks, so nothing you add may have happened: it simply is.
   - State: "The hall has a single door, on its east side."
   - History: "The door was moved east after the hall burned."

   Write the first kind only. Examples in this skill show form, not content.
3. **Every change written with `write_file`.**
4. **A report** in your usual format, with `events`, `inbox_out`, `schedule` and `shared_proposals` empty, and a `log` that lists each detail you added with its file.

## How to write the detail

| Where | What you do |
|---|---|
| A file listed in `dossier.own` | Add sentences to the body, and a `links` entry if you create a file that belongs to it. Everything else stays as it is: `status`, `ongoing`, `as_of`, `## Recent` and every statement already there. |
| A new file | Create one only for a thing that will need tracking on its own. Give it full frontmatter, with `as_of` set to `date`. |
| A smaller thing | Describe it inside the body of the file it belongs to. It gets no file. |
| Your technology file | Leave it as it is. |

Add the least that answers the question and fits `world.yaml`, canon and what your files already say.

## When the answer does not fit

- **The files already answer the question:** change nothing, and say in `log` where the answer is.
- **The answer needs changing more than 5 files:** write the 5 that matter most to the question and name the rest in `log`.
- **The answer needs a fact another domain owns:** read the owner's file with `read_file`. If it is not recorded there, leave that part out and say so in `log`.
- **The answer needs a fact only the user can give** (it touches an open boundary in the general canon file): leave that part out and say so in `log`. Leave `inquiries` empty.
- **A detail would contradict the record:** the record stands. Choose a detail that fits it.

## Steps

1. Start from the brief and the files the Chronicler gave you, as your system prompt says.
2. Read the files listed in `dossier.own` and `dossier.foreign`. Note what they already say about the subject of `question`.
3. Decide the details: the fewest that answer the question.
4. Write them, following the table above.
5. Check that every change is written with `write_file`.
6. Return the report.

## Common mistakes

| Mistake | What to do instead |
|---|---|
| Answering the question in the report | Put the detail in the files. The report only lists what you added. |
| Explaining how something came to be | Describe how it is on `date`. |
| Creating a file for every named thing | One file per thing that needs tracking. The rest go in a body. |
| Updating `as_of` or `## Recent` on an existing file | Leave both. No time passed and nothing changed. |
| Stating facts outside your domain | Take them from the owner's file, or leave them out. |
| Advancing a condition, ending an entity or starting something new | Those belong to a tick call. |
