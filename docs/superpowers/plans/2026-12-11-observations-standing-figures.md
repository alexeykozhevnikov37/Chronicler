# Observations as standing figures: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every observations file holds standing figures (means, totals, extents, shares, rates, trends, rankings), never the weather or a passing state of one day; Economy observations hold no exact prices.

**Architecture:** One shared rule, worded the same in the spec and in the 14 domain prompts, plus one sentence per domain on what "standing" means there. Two bad examples are replaced. Economy loses exact prices, and the sentences that call Economy the source of prices are corrected. Markdown only: no code, no Serena.

**Tech Stack:** Markdown prompts and spec, edited with the Edit tool (CLAUDE.md: markdown is read with Read and edited with Edit).

**Spec:** `docs/superpowers/specs/2026-12-11-observations-standing-figures-design.md`. Also read `docs/specs/chronicler-v10.md` §7.10.

## Global Constraints

- A change of behavior edits the spec section it touches in the same commit (CLAUDE.md). The spec task and the prompt tasks go into one commit.
- No code changes, no new lint, no numeric limit (`Limits`) changes.
- Text files are UTF-8, use `\n` and end with a newline. Dates `Y-MM-DD`.
- Do not edit `docs/superpowers/plans/2026-12-10-*` or `docs/superpowers/specs/2026-12-10-*`; they are history.
- The 7 domains, with the prompt files of each (`prompts/`):

| Domain | System prompt | Genesis prompt |
|---|---|---|
| Environment | `Environment-system-prompt.md` | `Chronicler-genesis-environment-prompt.md` |
| Economy | `Economy-system-prompt.md` | `Chronicler-genesis-economy-prompt.md` |
| Population | `Population-system-prompt.md` | `Chronicler-genesis-population-prompt.md` |
| Conflict | `Conflict-system-prompt.md` | `Chronicler-genesis-conflict-prompt.md` |
| Arcana | `Arcana-system-prompt.md` | `Chronicler-genesis-arcana-prompt.md` |
| Culture | `Culture-system-prompt.md` | `Chronicler-genesis-culture-prompt.md` |
| Factions | `Factions-system-prompt.md` | `Chronicler-genesis-factions-prompt.md` |

### The shared rule (verbatim; call it RULE)

```
- **A standing figure, not a snapshot.** An observation holds for the whole period and on any day of the year. Test: move the header date to any other day of the year, or to any other year of the period; the line must stay true. If it does not, it is weather or a passing state: leave it out. A condition that runs for a while goes to `ongoing`, a notable one to your report. A quantity that swings with the seasons is given as its mean over the year, or as its usual value for a named season, never as its value on the day. Do not write "still", "now", "currently", "this spring" or the name of a month.
```

In the **genesis** prompts, RULE gets one more sentence at its end: `The start date is no reason to write the weather of that day.` In the genesis prompts "your report" reads "the first tick's report"; simplest: in genesis, replace `a notable one to your report` with `a notable one to a later report`. Call this GENESIS-RULE.

### The domain sentences (verbatim; each is appended to the RULE bullet, after the last sentence, in that domain's prompts)

- **Environment:** `Standing forms are a climate mean, an annual total, an extent, a share, a stock, a rate of slow change and a ranking; snow depth, frost, meltwater or a river's level on one day are not. A fixed measure that no tick changes, such as the height of a mountain, belongs to canon, not here.`
- **Economy:** `Give no exact prices. Describe the overall state of trade, trends (what rises, falls or holds), shares, rankings, and volumes in words or round figures per year. A price appears only as a level in words relative to the usual one ("salt is dearer than usual") or as a trend, and only when it lasts for the whole period; a shortage or a glut with a start and an end goes to `ongoing` and to the report.`
- **Population:** `A headcount counts residents, not a fair-day crowd or a winter camp; a rate is an average over the period.`
- **Conflict:** `A force is given as its standing strength; say so when a figure is the strength mustered for one campaign.`
- **Arcana:** `A strength that rises and falls with a cycle (a season, a moon, a tide of power) is given as its usual level over the cycle, with the cycle named.`
- **Culture:** `A share is the share over the whole year, not the share on a festival day.`
- **Factions:** `A rate, a count of seats and a size of lands hold for the whole period; a levy raised for one emergency goes to `ongoing`.`

### The mistakes line

Append as the last bullet of `## Mistakes to avoid` in every domain prompt that has that section: `- A snapshot in the observations file: the weather, a level or a price of one day or one season instead of a standing figure.` In the Economy prompts use instead: `- An exact price, or the price of one day or one season, in the observations file.`

## Review Focus

- A model that reads RULE may drop seasonal norms entirely; the "usual value for a named season" clause must stay, with one example, so a mean summer temperature remains a valid line. (Checked in Task 2.)
- Economy prompts still tell the agent to give prices in the report and in observations (principle 2, step 11, mistakes list); a half-edited Economy prompt would contradict itself. (Checked in Task 3 by a grep for `price` in the Economy files.)
- Other domains' prompts say prices are "copied from that domain's observations file"; after Task 3 that is false. (Task 3.)
- Genesis prompts say "dated the start date" and "the statistics of the start date"; they must not be read as "the weather of the start date". (GENESIS-RULE in Tasks 2 to 5.)
- Explore may rewrite one observations line when a user asks about the present state; it must not write a snapshot. (Task 6.)

---

### Task 1: Spec §7.10 and the moving-figures sentence

**Files:**
- Modify: `docs/specs/chronicler-v10.md` (§7.10 around line 413-422; line 64)

**Interfaces:**
- Produces: the spec wording of RULE that every prompt copies.

- [ ] **Step 1: Write the failing check.** Run `grep -c "standing figure" docs/specs/chronicler-v10.md`. Expected: `0`.
- [ ] **Step 2: Add a bullet `- **Standing figure:**` to §7.10, after the `Content` bullet.** Its text is RULE without the leading `- **A standing figure, not a snapshot.**` label, adapted to spec voice ("An observation holds for the whole period..."), followed by one sentence naming the exception rule: a figure that no tick changes belongs to canon.
- [ ] **Step 3: Add to the `Content` bullet** the sentence: `Economy observations hold no exact prices: they hold the overall state of trade, trends, shares, rankings and volumes, and a price only as a level in words or a trend.`
- [ ] **Step 4: Edit line 64.** Replace `(headcounts, prices, output, rates, shares, the sizes of forces)` with `(headcounts, output, price trends, rates, shares, the sizes of forces)`.
- [ ] **Step 5: Run the check again.** `grep -c "standing figure" docs/specs/chronicler-v10.md`. Expected: `1` or more. Lines 56, 217 and 622 stay: entity files still hold no price.

### Task 2: Environment prompts

**Files:**
- Modify: `prompts/Environment-system-prompt.md` (Observations section, line ~99-115; Mistakes section)
- Modify: `prompts/Chronicler-genesis-environment-prompt.md` (observations section, line ~119-135; Mistakes section)

**Interfaces:**
- Consumes: RULE, GENESIS-RULE, the Environment domain sentence, the mistakes line (Global Constraints).

- [ ] **Step 1: Failing check.** `grep -L "standing figure" prompts/Environment-system-prompt.md prompts/Chronicler-genesis-environment-prompt.md`. Expected: both files listed.
- [ ] **Step 2: System prompt.** Insert RULE plus the Environment sentence as a bullet before the bullet that starts `- An observation never establishes`. Replace the example line `- River levels at midsummer: Karth 2 m, Velm 1 m, Sorn 3 m.` with `- In a usual thaw the Karth rises about 2 m above its summer level.` In the intro sentence, replace `river levels and flows` with `the usual rise and flow of rivers`. Append the mistakes line.
- [ ] **Step 3: Genesis prompt.** Insert GENESIS-RULE plus the Environment sentence before the bullet that starts `- An observation never establishes`. In the bullet that starts `- For a known world, the statistics of the start date go here`, append `They are standing figures, not the weather of the start date.` Append the mistakes line.
- [ ] **Step 4: Run the check from Step 1.** Expected: no files listed.

### Task 3: Economy prompts and the "prices are copied" sentences

**Files:**
- Modify: `prompts/Economy-system-prompt.md` (lines 16, 57, 113, 118, 124, 189, 262, 269; Mistakes section)
- Modify: `prompts/Chronicler-genesis-economy-prompt.md` (lines 121, 126, 133, 134, 147-148)
- Modify the "copied from that domain's observations file" bullet in: `Arcana-system-prompt.md:136`, `Conflict-system-prompt.md:140`, `Culture-system-prompt.md:139`, `Environment-system-prompt.md:125`, `Factions-system-prompt.md:143`, `Population-system-prompt.md:132`

**Interfaces:**
- Consumes: RULE, GENESIS-RULE, the Economy domain sentence, the Economy mistakes line.

- [ ] **Step 1: Failing check.** `grep -n "only source of prices" prompts/Economy-system-prompt.md`. Expected: two matches (lines 16 and 124).
- [ ] **Step 2: Economy system prompt.**
  - Line 16: principle 2 becomes `**You are the only source of output, trade and wealth.** You give them in your observations file, and every other agent copies them from there. Keep them current, and work them out again every call. Prices you state only as trends and levels in words.`
  - Line 57: `the prices, output, trade and wealth that move` becomes `the output, trade, wealth and price trends that move`.
  - Line 113: replace `prices, the output of goods` with `the output of goods, the trend of prices`.
  - Line 118 (example): replace with `- Salt is the most traded good of the Velm route, and its trade grows by about a tenth a year.`
  - Line 124: replace the `a price (...)` clause with `a price trend or a level in words ("Velm salt is dearer than usual and the price keeps rising")`; drop `prices,` from the last sentence so it reads `You are the only source of output and wealth, and every other agent copies them from this file.`
  - Line 189: replace `every price, output and volume` with `every trend, output and volume`.
  - Line 262: `a price or volume that differs from your observations file` becomes `a price trend, level or volume that differs from your observations file`.
  - Line 269: `last tick's price or output` becomes `last tick's trend, output or volume`.
  - Insert RULE plus the Economy sentence before the bullet that starts `- An observation never establishes`. Append the Economy mistakes line.
- [ ] **Step 3: Economy genesis prompt.**
  - Line 121: replace `prices, output, trade volumes, wages and wealth rankings` with `output, trade volumes, price trends, wages and wealth rankings`.
  - Line 126 (example): the same replacement line as in Step 2, line 118.
  - Line 133: replace `the established prices, output, trade volumes and wealth of the start date, in the measure of value the technology files list or relative to the normal level` with `the established output, trade volumes, price trends and wealth of the start date, with no exact prices`.
  - Line 134 (`A price is given in the measure of value of the world, or relative to the normal level.`): replace with `A price is given only as a level in words relative to the usual one, or as a trend.`
  - Insert GENESIS-RULE plus the Economy sentence before the bullet that starts `- An observation never establishes`. Append the Economy mistakes line.
- [ ] **Step 4: The six other system prompts.** In each bullet named under Files, remove `prices, ` from the parenthetical (Population: `(prices, output, the size of a force)` becomes `(output, the size of a force)`; Conflict: `(headcounts, prices, output)` becomes `(headcounts, output)`; the others `(headcounts, prices, the size of a force)` become `(headcounts, the size of a force)`).
- [ ] **Step 5: Verify.** `grep -n "only source of prices" prompts/Economy-system-prompt.md` returns nothing. `grep -n -i "price" prompts/Economy-system-prompt.md prompts/Chronicler-genesis-economy-prompt.md` and read each hit: none may tell the agent to give an exact price in observations. Hits about scarcity, report text and past statements stay.

### Task 4: Population and Conflict prompts

**Files:**
- Modify: `prompts/Population-system-prompt.md`, `prompts/Chronicler-genesis-population-prompt.md`
- Modify: `prompts/Conflict-system-prompt.md`, `prompts/Chronicler-genesis-conflict-prompt.md`

**Interfaces:**
- Consumes: RULE, GENESIS-RULE, the Population and Conflict sentences, the mistakes line.

- [ ] **Step 1: Failing check.** `grep -L "standing figure"` over the four files. Expected: all four listed.
- [ ] **Step 2: System prompts.** In each Observations section insert RULE plus the domain sentence before the bullet that starts `- An observation never establishes`. Append the mistakes line to `## Mistakes to avoid`.
- [ ] **Step 3: Genesis prompts.** The same with GENESIS-RULE; add to the known-world bullet the sentence `They are standing figures, not the weather of the start date.` (For Population and Conflict, read it as: not the crowd or the muster of that day.)
- [ ] **Step 4: Run the check from Step 1.** Expected: no files listed.

### Task 5: Arcana, Culture and Factions prompts

**Files:**
- Modify: `prompts/Arcana-system-prompt.md`, `prompts/Chronicler-genesis-arcana-prompt.md`
- Modify: `prompts/Culture-system-prompt.md`, `prompts/Chronicler-genesis-culture-prompt.md`
- Modify: `prompts/Factions-system-prompt.md`, `prompts/Chronicler-genesis-factions-prompt.md`

**Interfaces:**
- Consumes: RULE, GENESIS-RULE, the three domain sentences, the mistakes line.

- [ ] **Step 1: Failing check.** `grep -L "standing figure"` over the six files. Expected: all six listed.
- [ ] **Step 2: Apply as in Task 4** (system prompts: RULE; genesis prompts: GENESIS-RULE plus the known-world sentence; domain sentence from the Global Constraints; mistakes line). If a prompt has no `## Mistakes to avoid` section, skip that line and report which one.
- [ ] **Step 3: Run the check from Step 1.** Expected: no files listed.

### Task 6: Explore prompt, verification, commit

**Files:**
- Modify: `prompts/Domain-explore-prompt.md` (the sentences about one observations line, around lines 7 to 50)
- Read-only check: `prompts/Chronicler-genesis-fix-prompt.md:38`

**Interfaces:**
- Consumes: RULE (short form).

- [ ] **Step 1: Explore prompt.** Where the prompt allows changing one observations line, add: `A line you change is a standing figure: it must stay true on any day of the year and over the whole period (a mean, a total, an extent, a share, a rate, a trend), never the weather or state of the day asked about. If the answer is a passing state, give it in the report and leave the file alone.` Read the prompt first so the sentence sits in the right place.
- [ ] **Step 2: Fix prompt.** Read `Chronicler-genesis-fix-prompt.md:38`. It only states the header and caps; leave it alone unless it tells the fixer to write figures of the day.
- [ ] **Step 3: Coverage check.** `grep -L "standing figure" prompts/*-system-prompt.md prompts/Chronicler-genesis-*-prompt.md prompts/Domain-explore-prompt.md`. Expected: only files that have no observations section (`Chronicler-genesis-world-prompt.md`, `Chronicler-genesis-fix-prompt.md`, `Chronicler-genesis-general-canon-prompt.md`, `Chronicler-genesis-turn-prompt.md`).
- [ ] **Step 4: Run the tests.** `python -m pytest tests -q`. Expected: all pass (prompts are data, but a test may read them).
- [ ] **Step 5: Commit** (spec and prompts together, with the design doc and this plan):

```bash
git add docs prompts
git commit -m "Observations are standing figures; Economy observations hold no exact prices"
```
