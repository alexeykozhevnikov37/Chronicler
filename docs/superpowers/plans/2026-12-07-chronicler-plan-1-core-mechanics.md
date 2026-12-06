# Chronicler Plan 1: Core Mechanics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build every part of the Chronicler that needs no model call: calendar, world documents, index, git layer, file tools with their policy, dossier building and the lint.

**Architecture:** A Python package `chronicler/` in this repository. Each module owns one document or one mechanism from the spec and exposes plain functions and dataclasses. Nothing in this plan calls the Anthropic API; later plans add the agent runner and the driver on top of these interfaces.

**Tech Stack:** Python 3.11+, PyYAML, pytest, git (called through `subprocess`).

**Spec:** `docs/specs/chronicler-v9.md`. Section numbers (§) below refer to it.

## Roadmap

| Plan | Delivers | Needs the API |
|---|---|---|
| **1. Core mechanics** (this plan) | A tested library for all deterministic work | No |
| 2. Agent runner and one tick | SDK tool loop, report validation, briefs, pass records, a Step of domain agents without audit | Yes |
| 3. Continuity and control flow | Packet, audit, preflight, revisions, follow-ups, Intervention, Inquiry, failure handling (§10.10) | Yes |
| 4. Chronicler calls and the CLI | Intake, digests, narrative, Explore, Note, Rewind command, Genesis, the interactive program | Yes |
| 5. Prompts | The eight system prompts and the Chronicler prompts revised for v9 (§16 item 11) | No |

Plans 2 to 5 are written when the one before is done, against the interfaces actually built.

## Global Constraints

- Python 3.11 or later (`tomllib`). Runtime dependency: `pyyaml` only. Dev dependency: `pytest`.
- No module in this plan imports `anthropic`.
- Every number comes from `chronicler.config.Limits`; no literal caps in other modules.
- Dates are `Y-MM-DD` (§5): regex `^(\d+)-(\d{2})-(\d{2})$`.
- All repository paths handled by the code are POSIX-style strings relative to the world folder (`factions/karth.md`), on every platform.
- Files are read and written as UTF-8 with `\n` newlines (`newline="\n"`); a leading BOM and `\r\n` are accepted on read.
- Only `chronicler/gitops.py` runs git. Every commit it makes uses committer `Chronicler <chronicler@local>`.
- The ledger branch is `master` by default and configurable.
- Roles, in pipeline order: `environment`, `arcana`, `population`, `economy`, `culture`, `factions`, `conflict`, `continuity`.
- Run tests with `python -m pytest`.

## Review Focus

1. A tool path that tries to leave the world folder (`../x`, `C:\x`, `/etc/x`, `factions\..\..\x`) is refused with `ToolError`, never read or written. → Task 9.
2. An entity file with broken YAML frontmatter does not crash the index build or the lint; it is reported as an error naming the file. → Tasks 3, 7 and 11.
3. A file saved on Windows with a BOM and `\r\n` line endings parses the same as its `\n` form. → Task 3.
4. A leftover call branch or dirty agent folder from a crashed run is cleaned by `start_call`, and the guard tags and resets unfinished work on `master`. → Task 8.
5. Month-end arithmetic: adding `1m` to day 31 of a 31-day month before a 30-day month clamps to day 30; a span of zero (`0d`) parses and is distinguishable from "no span". → Task 2.

## File Structure

```
pyproject.toml
chronicler/
  __init__.py
  config.py        Limits, AppConfig, load_config
  calendar.py      WorldDate, Span, Calendar, Period, parse_span, split_ticks
  roles.py         role names, folders, codes, technology read matrix
  textio.py        read_text / write_text with the encoding rules
  entity.py        Entity, parse and dump of entity files
  canon.py         CanonLine, CanonFile, caps, expiry
  technology.py    TechEntry, TechFile
  notes.py         Note, parse and validate world_notes.md
  state.py         State, counters, schedule, texture pool
  inbox.py         InboxItem, Inbox
  index.py         Index, build, archive sweep, restore
  gitops.py        Repo: lock, guard, call branches, merge, tags, rewind
  policy.py        normalize_path, can_read, can_write, classify
  tools.py         ToolBox: the three tools, read log, write limits
  dossier.py       build_dossier, select_upstream_events
  lint.py          lint_call
tests/
  conftest.py      world and git fixtures
  test_<module>.py one per module
```

---

### Task 1: Project skeleton, config and the test world

**Files:**
- Create: `pyproject.toml`, `chronicler/__init__.py`, `chronicler/config.py`, `chronicler/roles.py`, `chronicler/textio.py`, `tests/conftest.py`, `tests/test_config.py`

**Interfaces:**
- Produces:
  - `Limits` (frozen dataclass) with these fields and defaults: `tick_years=20`, `war_tick_years=5`, `dossier_candidates=30`, `dossier_own=12`, `dossier_reserved_oldest=2`, `dossier_foreign_paths=4`, `upstream_events=12`, `summary_chars=200`, `body_words=450`, `canon_world=40`, `canon_boundaries=15`, `canon_decrees=20`, `canon_domain=40`, `canon_line_chars=200`, `tech_entries=20`, `notes_max=30`, `note_chars=200`, `texture_pool=10`, `texture_ticks=10`, `request_ticks=3`, `recently_ended_ticks=5`, `revision_files=3`, `explore_files=5`, `max_turns=50`, `recent_change_ticks=3`.
  - `AppConfig(repo: Path, agent: Path, world: str, branch: str = "master", remote: str = "origin", models: dict[str, str], limits: Limits)` with property `world_rel -> str` returning `f"worlds/{world}"`.
  - `load_config(path: Path) -> AppConfig` reading TOML with tables `[app]` (`repo`, `agent`, `world`, `branch`, `remote`), `[models]`, `[limits]`. Unknown keys in `[limits]` raise `ValueError` naming the key.
  - `roles.ROLES: tuple[str, ...]` (the eight, in order), `roles.DOMAIN_ROLES` (first seven), `roles.FOLDER: dict[str, str]` (`conflict -> "conflicts"`, others identity, none for continuity), `roles.CODE: dict[str, str]` (`env arc pop eco cul fac con`), `roles.TECH_FILE: dict[str, str | None]` (`environment -> None`, `continuity -> "general"`, `conflict -> "conflicts"`), `roles.TECH_READ: dict[str, tuple[str, ...]]` exactly as the §7.4 matrix (file stems), `roles.owner_of(path: str) -> str | None` mapping an entity path to its role.
  - `textio.read_text(path: Path) -> str` (strips BOM, converts `\r\n` to `\n`), `textio.write_text(path: Path, text: str) -> None` (creates parent folders).
  - Fixture `world(tmp_path) -> Path`: writes `worlds/testia/` and returns that folder. Contents: `world.yaml` (name `Testia`, magic `low`, `start_date: 100-01-01`, calendar of 12 months of 30 days named `M01`..`M12`, four seasons of three months, `time_scale_limits: {min: 1d, max: 100y}`); empty `world_notes.md`; `state.yaml` (`date: 100-01-01`, counters all 1, empty lists); empty `inbox.yaml` (`[]`); `canon/general.md` with headings `## World`, `## Boundaries`, `## Decrees` and one line under each; `canon/factions.md` with one line; `technology/general.yaml` and `technology/factions.yaml` with one entry each; entities `factions/karth.md` (links to `population/karth-city`), `factions/velm.md`, `population/karth-city.md`, `conflicts/border-feud.md` (non-empty `ongoing`), each `as_of: 100-01-01`.

- [ ] **Step 1: Write the failing tests**

```python
def test_limits_defaults():
    from chronicler.config import Limits
    l = Limits()
    assert (l.tick_years, l.war_tick_years, l.dossier_own, l.max_turns) == (20, 5, 12, 50)

def test_load_config_overrides_and_rejects_unknown(tmp_path):
    from chronicler.config import load_config
    p = tmp_path / "c.toml"
    p.write_text('[app]\nrepo="r"\nagent="a"\nworld="testia"\n[limits]\ntick_years=10\n')
    c = load_config(p)
    assert c.limits.tick_years == 10 and c.branch == "master" and c.world_rel == "worlds/testia"
    p.write_text('[app]\nrepo="r"\nagent="a"\nworld="t"\n[limits]\nbogus=1\n')
    import pytest
    with pytest.raises(ValueError, match="bogus"):
        load_config(p)

def test_roles_tables():
    from chronicler import roles
    assert roles.ROLES[0] == "environment" and roles.ROLES[-1] == "continuity"
    assert roles.FOLDER["conflict"] == "conflicts" and roles.TECH_FILE["environment"] is None
    assert roles.TECH_READ["arcana"] == ("general", "arcana")
    assert roles.owner_of("conflicts/border-feud.md") == "conflict"
    assert roles.owner_of("canon/general.md") is None

def test_world_fixture(world):
    assert (world / "factions" / "karth.md").exists()
```

- [ ] **Step 2: Run** `python -m pytest tests/test_config.py -v`. Expected: FAIL, `ModuleNotFoundError: chronicler`.
- [ ] **Step 3: Implement** `pyproject.toml` (package `chronicler`, `requires-python = ">=3.11"`, dependency `pyyaml`, optional group `dev = ["pytest"]`), the three modules and the fixture. Install with `pip install -e .[dev]`.
- [ ] **Step 4: Run** `python -m pytest tests/test_config.py -v`. Expected: 4 passed.
- [ ] **Step 5: Commit** `feat: project skeleton, config, roles and test world`.

---

### Task 2: Calendar, dates and spans

**Files:**
- Create: `chronicler/calendar.py`, `tests/test_calendar.py`

**Interfaces:**
- Produces:
  - `WorldDate(year: int, month: int, day: int)`: frozen, ordered dataclass; `__str__` gives `Y-MM-DD`.
  - `parse_date(text: str) -> WorldDate` raising `ValueError` on any other form.
  - `Span(years: int = 0, months: int = 0, days: int = 0)` with `is_zero -> bool`.
  - `parse_span(text: str) -> tuple[Span, str] | None`: if `text` starts with a span token (grammar `(\d+y)?(\d+m)?(\d+d)?`, at least one part, case-insensitive, followed by end or whitespace) returns the span and the stripped rest; otherwise `None`.
  - `Calendar(months: list[tuple[str, int]], seasons: list[tuple[str, list[int]]])`; `Calendar.from_world(world_yaml: dict) -> Calendar`; `valid(d: WorldDate) -> bool`; `year_days -> int`; `add(d: WorldDate, s: Span) -> WorldDate`; `add_days(d, n) -> WorldDate`; `days_between(a, b) -> int`; `season_of(d) -> str`.
  - `Period(start: WorldDate, end: WorldDate)`: `start` exclusive, `end` inclusive; `contains(d) -> bool`.
  - `split_ticks(cal: Calendar, start: WorldDate, span: Span, max_years: int) -> list[Period]`.
  - `within_limits(cal: Calendar, start: WorldDate, span: Span, min_span: Span, max_span: Span) -> bool`, compared in days from `start`.

`add` applies years, then months (keeping the day, clamped to the target month's length), then days. `split_ticks`: `total = days_between(start, add(start, span))`; `n = ceil(total / (max_years * year_days))`, at least 1; boundary `i` is `add_days(start, round(i * total / n))`. A zero span returns `[]`.

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from chronicler.calendar import *

CAL = Calendar([(f"M{i:02d}", 30) for i in range(1, 13)], [])
UNEVEN = Calendar([("A", 31), ("B", 30), ("C", 29)], [])

def test_parse_date():
    assert parse_date("431-06-12") == WorldDate(431, 6, 12)
    assert str(WorldDate(7, 1, 3)) == "7-01-03"
    for bad in ("Y431, Summer", "431-6-12", "431-06", ""):
        with pytest.raises(ValueError):
            parse_date(bad)

def test_parse_span():
    assert parse_span("24y") == (Span(years=24), "")
    assert parse_span("2Y6m") == (Span(years=2, months=6), "")
    assert parse_span("1d the king dies") == (Span(days=1), "the king dies")
    assert parse_span("0d a decree")[0].is_zero
    for not_span in ("6m2y", "y", "24 years", "24yx", "what happened"):
        assert parse_span(not_span) is None

def test_add_and_clamp():
    assert CAL.add(WorldDate(100, 1, 1), Span(years=24)) == WorldDate(124, 1, 1)
    assert CAL.add(WorldDate(100, 11, 15), Span(months=3)) == WorldDate(101, 2, 15)
    assert CAL.add(WorldDate(100, 12, 30), Span(days=1)) == WorldDate(101, 1, 1)
    assert UNEVEN.add(WorldDate(1, 1, 31), Span(months=1)) == WorldDate(1, 2, 30)
    assert UNEVEN.year_days == 90

def test_split_ticks():
    s = WorldDate(100, 1, 1)
    t = split_ticks(CAL, s, Span(years=24), 20)
    assert [str(p.end) for p in t] == ["112-01-01", "124-01-01"]
    assert t[0].start == s and t[1].start == t[0].end
    assert len(split_ticks(CAL, s, Span(years=24), 5)) == 5
    assert len(split_ticks(CAL, s, Span(days=1), 20)) == 1
    assert split_ticks(CAL, s, Span(), 20) == []

def test_limits_and_period():
    s = WorldDate(100, 1, 1)
    assert within_limits(CAL, s, Span(days=1), Span(days=1), Span(years=100))
    assert not within_limits(CAL, s, Span(years=101), Span(days=1), Span(years=100))
    p = Period(s, WorldDate(100, 2, 1))
    assert not p.contains(s) and p.contains(WorldDate(100, 2, 1))
```

- [ ] **Step 2: Run** `python -m pytest tests/test_calendar.py -v`. Expected: FAIL on import.
- [ ] **Step 3: Implement** `chronicler/calendar.py` to the interfaces above.
- [ ] **Step 4: Run** the tests. Expected: 5 passed.
- [ ] **Step 5: Commit** `feat: calendar, dates, spans and tick splitting`.

---

### Task 3: Entity files

**Files:**
- Create: `chronicler/entity.py`, `tests/test_entity.py`

**Interfaces:**
- Consumes: `textio.read_text`, `calendar.parse_date`, `config.Limits`.
- Produces:
  - `Entity` dataclass: `id, name, aliases: list[str], type, status, region, summary, links: list[dict], refs: list[dict], ongoing: list[dict], as_of: str, fate: str | None, body: str, extra: dict` (unknown frontmatter keys are kept in `extra` and written back).
  - `EntityError(Exception)` with `.path` and `.message`.
  - `parse_entity(text: str, path: str) -> Entity`: splits `---` frontmatter from the body; raises `EntityError` when the frontmatter is missing or not valid YAML.
  - `dump_entity(e: Entity) -> str`: frontmatter keys in the §7.1 order.
  - `load_entity(file: Path, path: str) -> Entity`.
  - `validate_entity(e: Entity, path: str, limits: Limits) -> list[str]`: messages for: a missing required field (`id name type status region summary as_of`); `status` not `active`/`ended`; `id` different from the file stem; summary longer than `summary_chars`; a body over `body_words` words; `as_of`, or a `since` in `links`/`ongoing`, not in date form; a link without `to`/`rel`/`since`; `status: ended` with non-empty `ongoing` or without `fate`.

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from chronicler.config import Limits
from chronicler.entity import *

GOOD = """---
id: karth
name: Karth
aliases: [The Grain Kingdom]
type: state
status: active
region: lowlands
summary: A grain kingdom.
links:
  - {to: karth-city, rel: capital, since: 90-01-01}
refs: []
ongoing: []
as_of: 100-01-01
---
Body text.

## Recent
- Founded. evt-T1-fac-1
"""

def test_roundtrip():
    e = parse_entity(GOOD, "factions/karth.md")
    assert e.id == "karth" and e.links[0]["to"] == "karth-city" and "## Recent" in e.body
    assert parse_entity(dump_entity(e), "factions/karth.md") == e
    assert validate_entity(e, "factions/karth.md", Limits()) == []

def test_bom_and_crlf(tmp_path):
    f = tmp_path / "karth.md"
    f.write_bytes(b"\xef\xbb\xbf" + GOOD.replace("\n", "\r\n").encode())
    assert load_entity(f, "factions/karth.md") == parse_entity(GOOD, "factions/karth.md")

def test_broken_frontmatter_is_an_error_not_a_crash():
    with pytest.raises(EntityError) as x:
        parse_entity("---\nid: [unclosed\n---\nbody", "factions/bad.md")
    assert x.value.path == "factions/bad.md"
    with pytest.raises(EntityError):
        parse_entity("no frontmatter", "factions/bad.md")

def test_validation_messages():
    e = parse_entity(GOOD, "factions/karth.md")
    e.summary = "x" * 201; e.as_of = "Y100, Summer"; e.status = "ended"; e.ongoing = [{"what": "war", "since": "99-01-01"}]
    msgs = " | ".join(validate_entity(e, "factions/other.md", Limits()))
    for part in ("summary", "as_of", "id", "ongoing", "fate"):
        assert part in msgs
```

- [ ] **Step 2: Run** `python -m pytest tests/test_entity.py -v`. Expected: FAIL on import.
- [ ] **Step 3: Implement** `chronicler/entity.py`.
- [ ] **Step 4: Run** the tests. Expected: 4 passed.
- [ ] **Step 5: Commit** `feat: entity file parsing and validation`.

---

### Task 4: Canon, technology and world notes

**Files:**
- Create: `chronicler/canon.py`, `chronicler/technology.py`, `chronicler/notes.py`, `tests/test_canon.py`, `tests/test_technology.py`, `tests/test_notes.py`

**Interfaces:**
- Produces:
  - `canon.CanonLine(id: str, about: list[str], text: str, source: str, until: str | None, tripwire: str | None)`.
  - `canon.parse_canon(text: str, general: bool) -> CanonFile`. `CanonFile.sections: dict[str, list[CanonLine]]`; for `general=True` the keys are `world`, `boundaries`, `decrees` (headings `## World`, `## Boundaries`, `## Decrees`); for a domain file the single key is `lines`. `CanonFile.errors: list[str]` holds every line that starts with `- ` but does not match the format. `CanonFile.all_lines() -> list[CanonLine]`.
  - Line format (§7.3): `- [id] (about: a, b) text (source: src) [until: date]`; the `until` part is optional; in a boundary line the text contains `TRIPWIRE:` and what follows it is `tripwire`.
  - `canon.check_caps(f: CanonFile, general: bool, limits: Limits) -> list[str]`.
  - `canon.expired(f: CanonFile, today: WorldDate) -> list[str]` (ids whose `until` is before `today`).
  - `canon.orphaned(f: CanonFile, active_ids: set[str]) -> list[str]` (ids whose `about` is non-empty and wholly outside `active_ids`).
  - `canon.duplicate_ids(files: dict[str, CanonFile]) -> list[str]`.
  - `technology.TechEntry(id, name, status, known_by: list[str], since, requires: list[str], notes, absorbs: list[str])`; `technology.parse_tech(text: str) -> list[TechEntry]` (the file is a YAML list); `technology.validate_tech(entries, limits) -> list[str]` (status in `common limited secret lost`, unique ids, at most `tech_entries`, `since` in date form); `technology.resolve(all_entries: list[TechEntry], id: str) -> TechEntry | None` following `absorbs`.
  - `notes.Note(id: str, text: str, source: str)`; `notes.parse_notes(text: str) -> tuple[list[Note], list[str]]` for lines `- [n-NN] text (source: P-NNNN)`; an empty file gives `([], [])`; `notes.validate_notes(notes, limits) -> list[str]` (count, length, unique ids).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_canon.py
from chronicler.canon import *
from chronicler.calendar import WorldDate
from chronicler.config import Limits

G = """## World
- [c-1] (about: karth) Karth holds the lowlands. (source: genesis)
## Boundaries
- [b-1] (about: ) What lies past the sea is undefined. TRIPWIRE: any voyage beyond the Grey Sea (source: genesis)
## Decrees
- [d-1] (about: karth, velm) No war between Karth and Velm. (source: D-0001) [until: 120-01-01]
- this line is malformed
"""

def test_parse_general():
    f = parse_canon(G, general=True)
    assert [l.id for l in f.sections["world"]] == ["c-1"]
    assert f.sections["boundaries"][0].tripwire == "any voyage beyond the Grey Sea"
    d = f.sections["decrees"][0]
    assert d.about == ["karth", "velm"] and d.until == "120-01-01" and d.source == "D-0001"
    assert len(f.errors) == 1

def test_expiry_orphans_caps():
    f = parse_canon(G, general=True)
    assert expired(f, WorldDate(121, 1, 1)) == ["d-1"] and expired(f, WorldDate(119, 1, 1)) == []
    assert orphaned(f, {"velm"}) == ["c-1"]
    many = "## World\n" + "".join(f"- [c-{i}] (about: ) x (source: s)\n" for i in range(41))
    assert any("40" in m for m in check_caps(parse_canon(many, True), True, Limits()))
    long = "- [c-1] (about: ) " + "x" * 200 + " (source: s)\n"
    assert check_caps(parse_canon(long, False), False, Limits())
```

```python
# tests/test_technology.py
from chronicler.technology import *
from chronicler.config import Limits

def test_tech():
    es = parse_tech("- {id: iron, name: Iron, status: common, known_by: [karth], since: 50-01-01, requires: [], notes: ''}\n"
                    "- {id: steel, name: Steel, status: bogus, known_by: [], since: x, requires: [iron], notes: '', absorbs: [bloomery]}\n")
    assert es[0].absorbs == [] and resolve(es, "bloomery").id == "steel" and resolve(es, "nope") is None
    msgs = " ".join(validate_tech(es, Limits()))
    assert "status" in msgs and "since" in msgs
```

```python
# tests/test_notes.py
from chronicler.notes import *
from chronicler.config import Limits

def test_notes():
    assert parse_notes("") == ([], [])
    ns, errs = parse_notes("- [n-01] Name towns in the old tongue. (source: P-0003)\n- broken\n")
    assert ns == [Note("n-01", "Name towns in the old tongue.", "P-0003")] and len(errs) == 1
    assert validate_notes([Note(f"n-{i:02d}", "x", "P-0001") for i in range(31)], Limits())
```

- [ ] **Step 2: Run** `python -m pytest tests/test_canon.py tests/test_technology.py tests/test_notes.py -v`. Expected: FAIL on import.
- [ ] **Step 3: Implement** the three modules.
- [ ] **Step 4: Run** the tests. Expected: 4 passed.
- [ ] **Step 5: Commit** `feat: canon, technology and world notes documents`.

---

### Task 5: State

**Files:**
- Create: `chronicler/state.py`, `tests/test_state.py`

**Interfaces:**
- Consumes: `calendar.Period`, `calendar.parse_date`.
- Produces:
  - `State` dataclass mirroring §7.5: `date: str, era_capsule: str, last_tick_digest: str, narration: str, texture_pool: list[dict], schedule: list[dict], paused: dict | None, counters: dict[str, int]`. Texture items: `{event, text, added_tick}`. Schedule entries: `{date, about, what, by}` where `by` is the role that scheduled it. Counter names: `tick`, `decree`, `inquiry`.
  - `load_state(world: Path) -> State`, `save_state(world: Path, s: State) -> None`.
  - `State.take(counter: str) -> int`: returns the current value and increments it.
  - `State.add_schedule(entries: list[dict], by: str) -> None`.
  - `State.pop_due(period: Period) -> list[dict]`: removes and returns entries whose date is inside the period, in date order.
  - `State.age_texture(tick: int, limits: Limits) -> None`: drops items older than `texture_ticks` ticks, then keeps the newest `texture_pool`.
  - `State.use_texture(event_ids: list[str]) -> None`.

- [ ] **Step 1: Write the failing tests**

```python
from chronicler.state import *
from chronicler.calendar import Period, WorldDate
from chronicler.config import Limits

def test_counters_and_roundtrip(world):
    s = load_state(world)
    assert s.date == "100-01-01" and s.take("tick") == 1 and s.take("tick") == 2
    save_state(world, s)
    assert load_state(world).counters["tick"] == 3

def test_schedule_due(world):
    s = load_state(world)
    s.add_schedule([{"date": "105-03-01", "about": ["karth"], "what": "comet"},
                    {"date": "130-01-01", "about": [], "what": "later"}], by="environment")
    due = s.pop_due(Period(WorldDate(100, 1, 1), WorldDate(110, 1, 1)))
    assert [d["what"] for d in due] == ["comet"] and due[0]["by"] == "environment"
    assert [e["what"] for e in s.schedule] == ["later"]

def test_texture(world):
    s = load_state(world)
    s.texture_pool = [{"event": f"e{i}", "text": "t", "added_tick": i} for i in range(1, 15)]
    s.age_texture(tick=14, limits=Limits())
    assert len(s.texture_pool) == 10 and s.texture_pool[0]["added_tick"] == 5
    s.use_texture(["e14"])
    assert all(t["event"] != "e14" for t in s.texture_pool)
```

- [ ] **Step 2: Run** `python -m pytest tests/test_state.py -v`. Expected: FAIL on import.
- [ ] **Step 3: Implement** `chronicler/state.py`.
- [ ] **Step 4: Run** the tests. Expected: 3 passed.
- [ ] **Step 5: Commit** `feat: state.yaml with counters, schedule and texture pool`.

---

### Task 6: Inbox

**Files:**
- Create: `chronicler/inbox.py`, `tests/test_inbox.py`

**Interfaces:**
- Consumes: `roles.ROLES`.
- Produces:
  - `InboxItem` dataclass with the §7.6 fields plus `status: str` (`pending`, `done`, `rejected`) and `note: str`. `kind` is `effect`, `due` or `unlink`. `from_` is the Python name for the YAML key `from`.
  - `Inbox(items: list[InboxItem])`; `load_inbox(world: Path) -> Inbox`; `save_inbox(world, inbox)`. Answered items are removed on save.
  - `Inbox.add(tick: int, from_: str, to: str, kind: str, about: list[str], when: str, source: str, urgent: bool, text: str) -> InboxItem`: id is `req-T<tick>-<n>` with `n` counting from 1 within the tick. Raises `ValueError` when `kind == "effect"` and `to` does not run before `from_` in `ROLES`, or `to` is `continuity`. `from_` may be `schedule` or `archive` for the other kinds.
  - `Inbox.pending_for(role: str) -> list[InboxItem]`.
  - `Inbox.answer(id: str, result: str, note: str) -> None`; unknown id raises `KeyError`.
  - `Inbox.urgent_for_followup(already_ran: list[str], importance: dict[str, int], max_calls: int = 3) -> list[InboxItem]`: pending urgent items addressed to roles in `already_ran`. `importance` maps an item id to the importance of its source event. Result: the most important item of each role, roles ordered by that importance, highest first, cut at `max_calls`.
  - `Inbox.overdue(tick: int, limits: Limits) -> list[InboxItem]`: pending items with `tick - created_tick >= request_ticks`.

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from chronicler.inbox import *
from chronicler.config import Limits

def add(ib, tick, frm, to, urgent=False):
    return ib.add(tick, frm, to, "effect", ["karth"], "101-01-01", "evt-T1-con-1", urgent, "do it")

def test_ids_routing_answers(world):
    ib = load_inbox(world)
    a = add(ib, 1, "conflict", "factions"); b = add(ib, 1, "conflict", "population")
    assert (a.id, b.id) == ("req-T1-1", "req-T1-2")
    with pytest.raises(ValueError):
        add(ib, 1, "population", "factions")       # later agent
    with pytest.raises(ValueError):
        add(ib, 1, "conflict", "continuity")
    ib.add(1, "schedule", "environment", "due", [], "101-01-01", "sched", False, "comet")
    assert [i.id for i in ib.pending_for("factions")] == ["req-T1-1"]
    ib.answer("req-T1-1", "done", "applied"); save_inbox(world, ib)
    assert [i.id for i in load_inbox(world).items] == ["req-T1-2", "req-T1-3"]

def test_followup_and_overdue(world):
    ib = load_inbox(world)
    u1 = add(ib, 4, "conflict", "factions", True); u2 = add(ib, 4, "conflict", "factions", True)
    u3 = add(ib, 4, "conflict", "economy", True); add(ib, 4, "conflict", "population", False)
    picked = ib.urgent_for_followup(["factions", "economy", "population"], {u1.id: 2, u2.id: 5, u3.id: 3})
    assert [p.id for p in picked] == [u2.id, u3.id]
    assert ib.overdue(tick=6, limits=Limits()) == [] and len(ib.overdue(tick=7, limits=Limits())) == 4
```

- [ ] **Step 2: Run** `python -m pytest tests/test_inbox.py -v`. Expected: FAIL on import.
- [ ] **Step 3: Implement** `chronicler/inbox.py`.
- [ ] **Step 4: Run** the tests. Expected: 2 passed.
- [ ] **Step 5: Commit** `feat: inbox with routing, follow-up selection and ageing`.

---

### Task 7: Index, archive sweep and revival

**Files:**
- Create: `chronicler/index.py`, `tests/test_index.py`

**Interfaces:**
- Consumes: `entity.load_entity`, `entity.EntityError`, `roles.owner_of`, `roles.FOLDER`.
- Produces:
  - `Record` dataclass: `id, name, aliases, type, owner, status, region, summary, links, ongoing, as_of, path`.
  - `Tombstone` dataclass: `id, name, aliases, type, owner, region, fate, epitaph, ended, path` (`epitaph` is the last summary, `ended` the file's `as_of`).
  - `Index(active: dict[str, Record], tombstones: dict[str, Tombstone], errors: list[str])` with `find(name: str) -> list[Record | Tombstone]` (case-insensitive match on id, name or alias) and `owned_by(role: str) -> list[Record]`.
  - `build_index(world: Path) -> Index`: reads every `*.md` in the seven domain folders and in `_archive/<folder>/`. A file that raises `EntityError` is skipped and reported in `errors`. Entities with `status: ended` still in a domain folder are listed in `active` with their status.
  - `write_index(world: Path, index: Index) -> None` writing `index.yaml`; `read_index(world) -> Index`.
  - `archive_sweep(world: Path, index: Index) -> tuple[list[str], list[tuple[str, str, str]]]`: for each ended entity in a domain folder, if no active entity has a link `to` it, move the file to `_archive/<folder>/` and list its id in the first result; otherwise add `(owner_of_linker, linker_id, ended_id)` to the second, one per linking entity. Moves use `Path.rename`; the caller commits.
  - `restore(world: Path, index: Index, entity_id: str) -> str`: moves the archived file back to its domain folder, sets `status: active`, clears `fate`, and returns its path. Raises `KeyError` if there is no such tombstone.

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from chronicler.index import *
from chronicler.entity import load_entity, dump_entity
from chronicler.textio import write_text

def end(world, path):
    e = load_entity(world / path, path); e.status = "ended"; e.fate = "Fell."; e.ongoing = []
    write_text(world / path, dump_entity(e))

def test_build_and_find(world):
    ix = build_index(world)
    assert ix.active["karth"].owner == "factions" and ix.active["karth"].path == "factions/karth.md"
    assert ix.find("the grain kingdom")[0].id == "karth"
    assert {r.id for r in ix.owned_by("factions")} == {"karth", "velm"}
    write_index(world, ix)
    assert read_index(world).active.keys() == ix.active.keys()

def test_broken_file_is_reported(world):
    write_text(world / "factions" / "bad.md", "---\nid: [x\n---\n")
    ix = build_index(world)
    assert "bad" not in ix.active and any("factions/bad.md" in e for e in ix.errors)

def test_sweep_blocked_then_archived_then_restored(world):
    end(world, "population/karth-city.md")
    moved, unlinks = archive_sweep(world, build_index(world))
    assert moved == [] and unlinks == [("factions", "karth", "karth-city")]
    end(world, "factions/velm.md")
    moved, _ = archive_sweep(world, build_index(world))
    assert moved == ["velm"] and (world / "_archive" / "factions" / "velm.md").exists()
    ix = build_index(world)
    assert "velm" not in ix.active and ix.tombstones["velm"].fate == "Fell."
    assert ix.find("velm")[0].id == "velm"
    assert restore(world, ix, "velm") == "factions/velm.md"
    assert build_index(world).active["velm"].status == "active"
    with pytest.raises(KeyError):
        restore(world, ix, "nobody")
```

- [ ] **Step 2: Run** `python -m pytest tests/test_index.py -v`. Expected: FAIL on import.
- [ ] **Step 3: Implement** `chronicler/index.py`.
- [ ] **Step 4: Run** the tests. Expected: 3 passed.
- [ ] **Step 5: Commit** `feat: index, tombstones, archive sweep and revival`.

---

### Task 8: Git layer

**Files:**
- Create: `chronicler/gitops.py`, `tests/test_gitops.py`
- Modify: `tests/conftest.py` (add the `repo` fixture)

**Interfaces:**
- Consumes: `config.AppConfig`.
- Produces:
  - `GitError(Exception)`, `LockError(Exception)`.
  - `Repo(main: Path, agent: Path, branch: str = "master", remote: str = "origin")`.
  - `Repo.setup_agent_folder() -> None`: `git worktree add --detach <agent> <branch>` if the folder is not yet a worktree.
  - `Repo.lock()`: context manager creating `<main>/.git/chronicler.lock` exclusively; raises `LockError` if it exists; removes it on exit.
  - `Repo.head(ref: str | None = None) -> str`.
  - `Repo.commit_main(subject: str) -> str | None`: stages everything in the main folder and commits; `None` when there is nothing to commit.
  - `Repo.start_call(name: str) -> str`: in the agent folder: discard any changes and untracked files, check out a new branch `call/<name>` at the main branch tip (replacing a leftover branch of that name), return the base commit.
  - `Repo.commit_call(message: str) -> str | None`: one commit of everything in the agent folder on the call branch.
  - `Repo.changed_files(name: str) -> list[str]`: paths that differ between the main branch and `call/<name>`, repository-relative, POSIX-style.
  - `Repo.merge_call(name: str, subject: str, only: list[str] | None = None) -> str | None`: brings the call branch's files into the main folder as one commit (all changed files, or just `only`); deletions on the branch are deletions in the merge. Raises `GitError` if the main branch moved since `start_call`.
  - `Repo.finish_call(name: str) -> None`: detach the agent folder at the main branch tip and delete `call/<name>`.
  - `Repo.discard_call(name: str) -> None`: the same without merging.
  - `Repo.call_branches() -> list[str]`.
  - `Repo.reset_main(ref: str) -> None` (hard reset, also cleans untracked files).
  - `Repo.live_prompts() -> list[int]` (from `P-NNNN` tags), `Repo.next_prompt() -> int` (one more than the highest among `P-` and `rewound/P-`; 1 when none).
  - `Repo.tag_prompt(n: int) -> None`, `Repo.push_prompt(n: int) -> None` (pushes the branch and the tag).
  - `Repo.fetch() -> None`.
  - `GuardResult(ok: bool, abandoned: str | None, blocked: str | None)`; `Repo.guard() -> GuardResult`: fetches first; leftover call branches are deleted and the agent folder cleaned; if the main folder is dirty or the main branch is not at the latest live `P-` tag, then: if any commit after that tag has a committer email other than `chronicler@local`, return `blocked` with the commit ids and change nothing; otherwise commit any dirt, tag the tip `abandoned/<short hash>`, hard-reset to the tag and return `abandoned`. If the local branch differs from the remote branch after that, return `blocked`.
  - `RewindResult(number: int, back_to: str, commits: int)`; `Repo.rewind() -> RewindResult`: §10.7 steps 1 to 4: tag the tip `rewound/P-NNNN`, delete the `P-NNNN` tag locally and on the remote, push the new tag, reset to the previous live tag and force-push. Raises `GitError` when there is only one live prompt (Genesis) or a foreign commit is in range.
  - Fixture `repo(tmp_path, world) -> Repo`: a bare remote, a main clone holding the `world` fixture under `worlds/testia`, one Chronicler commit tagged `P-0001` and pushed, and the agent folder set up. Git identity for non-Chronicler test commits comes from environment variables set by the fixture.

- [ ] **Step 1: Write the failing tests**

```python
import subprocess, pytest
from chronicler.gitops import *
from chronicler.textio import write_text

W = "worlds/testia"

def test_call_cycle(repo):
    base = repo.start_call("T1-1-factions")
    assert base == repo.head()
    write_text(repo.agent / W / "factions" / "new.md", "x")
    (repo.agent / W / "factions" / "velm.md").unlink()
    assert repo.commit_call("factions call")
    assert sorted(repo.changed_files("T1-1-factions")) == [f"{W}/factions/new.md", f"{W}/factions/velm.md"]
    assert not (repo.main / W / "factions" / "new.md").exists()      # master untouched until merge
    sha = repo.merge_call("T1-1-factions", "[testia] T1 | Factions: x")
    repo.finish_call("T1-1-factions")
    assert sha == repo.head() and (repo.main / W / "factions" / "new.md").exists()
    assert not (repo.main / W / "factions" / "velm.md").exists() and repo.call_branches() == []

def test_partial_merge_and_moved_master(repo):
    repo.start_call("T1-2-economy")
    write_text(repo.agent / W / "economy" / "a.md", "a"); write_text(repo.agent / W / "economy" / "b.md", "b")
    repo.commit_call("eco")
    repo.merge_call("T1-2-economy", "s", only=[f"{W}/economy/a.md"])
    assert (repo.main / W / "economy" / "a.md").exists() and not (repo.main / W / "economy" / "b.md").exists()
    repo.finish_call("T1-2-economy")
    repo.start_call("T1-3-culture"); write_text(repo.agent / W / "culture" / "c.md", "c"); repo.commit_call("c")
    write_text(repo.main / W / "state.yaml", "date: 101-01-01\n"); repo.commit_main("moved")
    with pytest.raises(GitError):
        repo.merge_call("T1-3-culture", "s")

def test_start_call_cleans_leftovers(repo):
    repo.start_call("T1-1-factions"); write_text(repo.agent / W / "factions" / "junk.md", "x")
    repo.start_call("T1-1-factions")
    assert not (repo.agent / W / "factions" / "junk.md").exists()

def test_lock(repo):
    with repo.lock():
        with pytest.raises(LockError):
            with repo.lock(): pass
    with repo.lock(): pass

def test_guard_abandons_unfinished_work(repo):
    assert repo.guard() == GuardResult(True, None, None)
    repo.start_call("T2-1-factions")
    write_text(repo.main / W / "state.yaml", "date: 105-01-01\n"); repo.commit_main("tick")
    write_text(repo.main / W / "inbox.yaml", "[]\n# dirty\n")
    g = repo.guard()
    assert g.ok and g.abandoned.startswith("abandoned/") and repo.call_branches() == []
    assert repo.head() == repo.head("P-0001")

def test_guard_blocks_on_foreign_commit(repo):
    write_text(repo.main / "note.txt", "hi")
    subprocess.run(["git", "add", "-A"], cwd=repo.main, check=True)
    subprocess.run(["git", "commit", "-m", "by hand"], cwd=repo.main, check=True)
    g = repo.guard()
    assert not g.ok and g.blocked and (repo.main / "note.txt").exists()

def test_prompts_and_rewind(repo):
    assert repo.live_prompts() == [1] and repo.next_prompt() == 2
    with pytest.raises(GitError):
        repo.rewind()                                   # Genesis cannot be rewound
    write_text(repo.main / W / "state.yaml", "date: 110-01-01\n"); repo.commit_main("tick")
    repo.tag_prompt(2); repo.push_prompt(2)
    r = repo.rewind()
    assert (r.number, r.back_to, r.commits) == (2, "P-0001", 1)
    assert repo.live_prompts() == [1] and repo.next_prompt() == 3 and repo.head() == repo.head("P-0001")
    assert repo.guard().ok                              # remote was force-pushed too
```

- [ ] **Step 2: Run** `python -m pytest tests/test_gitops.py -v`. Expected: FAIL on import.
- [ ] **Step 3: Implement** `chronicler/gitops.py` and the `repo` fixture. Every commit passes `-c user.name=Chronicler -c user.email=chronicler@local`. `merge_call` checks files out of the branch into the main folder (`git checkout call/<name> -- <paths>`, `git rm` for deleted paths) and commits; it does not use `git merge`. The force-push in `rewind` uses `--force-with-lease`.
- [ ] **Step 4: Run** the tests. Expected: 7 passed.
- [ ] **Step 5: Commit** `feat: git layer with call branches, guard, tags and rewind`.

---

### Task 9: Policy and the three file tools

**Files:**
- Create: `chronicler/policy.py`, `chronicler/tools.py`, `tests/test_policy.py`, `tests/test_tools.py`

**Interfaces:**
- Consumes: `roles.*`, `textio`, `config.Limits`.
- Produces:
  - `policy.PathError(Exception)`.
  - `policy.normalize_path(path: str) -> str`: converts `\` to `/`, strips a leading `./`; raises `PathError` for an empty path, an absolute path, a drive letter, any `..` segment, or a trailing `/`.
  - `policy.classify(role: str, path: str) -> str | None`: `"own"`, `"foreign"`, `"canon"`, `"technology"`, `"archive"`, `"world"` (for `world.yaml`), or `None` for anything else. Entity paths are exactly `<folder>/<name>.md`; archive paths `_archive/<folder>/<name>.md`.
  - `policy.can_read(role: str, path: str) -> bool` per §8.4: domain roles read `world.yaml`, `canon/general.md`, their own canon file, the technology files in `TECH_READ[role]`, and any entity path; `continuity` reads `world.yaml`, all of `canon/`, all of `technology/`, any entity path and any archive path. Nothing else.
  - `policy.can_write(role: str, path: str) -> bool`: domain roles write entity paths in their own folder and `technology/<TECH_FILE[role]>.yaml`; `continuity` writes `canon/*.md` and `technology/general.yaml`.
  - `tools.ToolError(Exception)`.
  - `tools.ReadEntry(path: str, cls: str)`.
  - `tools.minimal_set(role: str, dossier_own: list[str], dossier_foreign: list[str], changed_domains: list[str] = ()) -> list[str]`: the §8.4 minimal set as paths, in a stable order; for `continuity` it uses `changed_domains` (role names) and ignores the dossier arguments.
  - `tools.ToolBox(role: str, world: Path, minimal: list[str], mode: str, limits: Limits)`; `mode` is one of `tick`, `revision`, `explore`, `audit`, `preflight`.
    - `read_necessary_files() -> dict[str, str]`: path to text for every minimal path that exists; missing ones map to `""`. Not logged in `read_log`.
    - `read_file(path: str) -> str`: raises `ToolError` when the path is malformed, not allowed, or missing. A path in the minimal set is served without a log entry; any other successful read appends `ReadEntry(path, classify(...))` to `read_log`, once per distinct path.
    - `write_file(path: str, content: str) -> None`: raises `ToolError` when the path is malformed or not allowed, when `mode == "preflight"`, or when the write would make the number of distinct files written exceed `revision_files` (mode `revision`) or `explore_files` (mode `explore`). Rewriting an already written file is always allowed.
    - `read_log: list[ReadEntry]`, `written: list[str]`.
  - `tools.TOOL_SCHEMAS: list[dict]`: three JSON-schema tool definitions (`name`, `description`, `input_schema`) named `read_necessary_files` (no properties), `read_file` (`path`), `write_file` (`path`, `content`), each with `additionalProperties: false`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_policy.py
import pytest
from chronicler.policy import *

def test_normalize():
    assert normalize_path("factions\\karth.md") == "factions/karth.md"
    assert normalize_path("./canon/general.md") == "canon/general.md"
    for bad in ("", "../x", "factions/../../x", "/etc/passwd", "C:\\x", "C:/x", "factions/", "factions\\..\\..\\x"):
        with pytest.raises(PathError):
            normalize_path(bad)

def test_read_policy():
    assert can_read("economy", "factions/karth.md") and can_read("economy", "canon/economy.md")
    assert can_read("economy", "technology/factions.yaml")          # in the matrix
    assert not can_read("economy", "technology/conflicts.yaml")     # not in the matrix
    assert not can_read("economy", "canon/factions.md")
    for hidden in ("state.yaml", "inbox.yaml", "index.yaml", "world_notes.md", "ticks/0001.md",
                   "chronicle/x.md", "genesis/premise.md", "_archive/factions/velm.md", "factions/sub/x.md"):
        assert not can_read("economy", hidden)
    assert can_read("continuity", "_archive/factions/velm.md") and can_read("continuity", "canon/factions.md")
    assert not can_read("continuity", "state.yaml")

def test_write_policy_and_classify():
    assert can_write("conflict", "conflicts/war.md") and can_write("conflict", "technology/conflicts.yaml")
    assert not can_write("conflict", "factions/karth.md") and not can_write("environment", "technology/general.yaml")
    assert not can_write("factions", "world.yaml") and not can_write("factions", "canon/factions.md")
    assert can_write("continuity", "canon/factions.md") and can_write("continuity", "technology/general.yaml")
    assert not can_write("continuity", "factions/karth.md") and not can_write("continuity", "technology/factions.yaml")
    assert classify("factions", "factions/karth.md") == "own" and classify("factions", "population/karth-city.md") == "foreign"
    assert classify("continuity", "_archive/factions/velm.md") == "archive"
```

```python
# tests/test_tools.py
import pytest
from chronicler.tools import *
from chronicler.config import Limits

def box(world, role="factions", mode="tick", own=("factions/karth.md",)):
    return ToolBox(role, world, minimal_set(role, list(own), []), mode, Limits())

def test_minimal_set(world):
    m = minimal_set("factions", ["factions/karth.md"], ["population/karth-city.md"])
    assert m[:3] == ["world.yaml", "canon/general.md", "canon/factions.md"]
    assert "technology/conflicts.yaml" in m and m[-2:] == ["factions/karth.md", "population/karth-city.md"]
    assert minimal_set("continuity", [], [], ["factions"]) == [
        "world.yaml", "canon/general.md", "technology/general.yaml", "canon/factions.md", "technology/factions.yaml"]

def test_reads_are_logged_once_beyond_minimal(world):
    b = box(world)
    files = b.read_necessary_files()
    assert "Karth" in files["factions/karth.md"] and files["technology/culture.yaml"] == ""
    b.read_file("factions/karth.md")
    assert b.read_log == []
    b.read_file("factions/velm.md"); b.read_file("population/karth-city.md"); b.read_file("factions\\velm.md")
    assert b.read_log == [ReadEntry("factions/velm.md", "own"), ReadEntry("population/karth-city.md", "foreign")]

def test_refusals(world):
    b = box(world)
    for bad in ("../../outside.txt", "C:\\Windows\\win.ini", "/etc/passwd", "state.yaml", "factions/missing.md"):
        with pytest.raises(ToolError):
            b.read_file(bad)
    for bad in ("population/karth-city.md", "world.yaml", "../x.md", "canon/factions.md"):
        with pytest.raises(ToolError):
            b.write_file(bad, "x")
    assert b.written == [] and b.read_log == []

def test_agent_sees_its_own_writes(world):
    b = box(world)
    b.write_file("factions/new-state.md", "hello")
    assert b.read_file("factions/new-state.md") == "hello" and b.written == ["factions/new-state.md"]

def test_write_limits(world):
    b = box(world, mode="revision")
    for n in ("a", "b", "c"):
        b.write_file(f"factions/{n}.md", "x")
    b.write_file("factions/a.md", "again")
    with pytest.raises(ToolError, match="3"):
        b.write_file("factions/d.md", "x")
    with pytest.raises(ToolError):
        box(world, role="continuity", mode="preflight").write_file("canon/general.md", "x")

def test_schemas():
    assert [t["name"] for t in TOOL_SCHEMAS] == ["read_necessary_files", "read_file", "write_file"]
    assert TOOL_SCHEMAS[2]["input_schema"]["required"] == ["path", "content"]
```

- [ ] **Step 2: Run** `python -m pytest tests/test_policy.py tests/test_tools.py -v`. Expected: FAIL on import.
- [ ] **Step 3: Implement** both modules. `ToolBox` resolves the final path and checks it is inside `world` after resolution, in addition to `normalize_path`.
- [ ] **Step 4: Run** the tests. Expected: 9 passed.
- [ ] **Step 5: Commit** `feat: read/write policy and the three file tools with a read log`.

---

### Task 10: Dossier and upstream events

**Files:**
- Create: `chronicler/dossier.py`, `tests/test_dossier.py`

**Interfaces:**
- Consumes: `index.Index`, `index.Record`, `calendar.parse_date`, `calendar.Calendar`, `config.Limits`.
- Produces:
  - `DossierItem(id: str, path: str, reason: str)`.
  - `Dossier(own: list[DossierItem], foreign_summaries: list[dict], foreign_paths: list[str])`; each summary is `{id, name, type, owner, summary}`.
  - `build_dossier(role: str, index: Index, cal: Calendar, today: WorldDate, limits: Limits, *, seeds: list[str], regions: list[str], recently_changed: list[str], upstream: list[str], last_reads: list[str]) -> Dossier`.
    - `seeds`, `recently_changed` and `upstream` are entity ids; `last_reads` are paths from the role's last read log.
    - Own candidates in §10.4 order, each id once, up to `dossier_candidates`: (1) seeds owned by the role, and own entities whose path is in `last_reads`; (2) own entities with non-empty `ongoing`; (3) own entities one link away from any seed, in either direction; (4) own entities whose `region` is in `regions`; (5) own entities in `recently_changed`; (6) own entities in `upstream`; (7) all remaining own entities. Inside each rule, oldest `as_of` first, then id.
    - Delivered: the first `dossier_own - dossier_reserved_oldest` candidates from rules 1 to 6, then the oldest-`as_of` own entities not yet chosen until `dossier_own` is reached. Only `status: active` files in a domain folder qualify.
    - Reasons: `"seed"`, `"read last call"`, `"ongoing"`, `"linked to <seed id>"`, `"region <region>"`, `"changed recently"`, `"named in upstream events"`, and for rule 7 `"oldest: last current <N> days ago"`.
    - `foreign_summaries`: every foreign entity that is a seed, is in `upstream`, or is linked from a delivered own entity. `foreign_paths`: foreign entity paths from `last_reads` first, then foreign seeds, capped at `dossier_foreign_paths`.
  - `select_upstream_events(events: list[dict], seeds: list[str], dossier_ids: list[str], limits: Limits) -> list[dict]`: §8.1's two passes. Pass 1: events with `importance >= 4` or whose `affects` intersects `seeds`; pass 2: others whose `affects` intersects `dossier_ids`. Each pass keeps the input order; the result is cut at `upstream_events`.

- [ ] **Step 1: Write the failing tests**

```python
from chronicler.dossier import *
from chronicler.index import build_index
from chronicler.calendar import Calendar, WorldDate
from chronicler.config import Limits
from chronicler.textio import write_text

CAL = Calendar([(f"M{i:02d}", 30) for i in range(1, 13)], [])

def many(world, n):
    for i in range(n):
        write_text(world / "factions" / f"f{i:02d}.md",
                   f"---\nid: f{i:02d}\nname: F{i}\ntype: state\nstatus: active\nregion: north\n"
                   f"summary: s\nlinks: []\nrefs: []\nongoing: []\nas_of: {50 + i}-01-01\n---\nb\n")

def build(world, role="factions", **kw):
    args = dict(seeds=[], regions=[], recently_changed=[], upstream=[], last_reads=[]); args.update(kw)
    return build_dossier(role, build_index(world), CAL, WorldDate(100, 1, 1), Limits(), **args)

def test_small_domain_gets_everything(world):
    d = build(world)
    assert {i.id for i in d.own} == {"karth", "velm"}

def test_order_cap_and_reserved_slots(world):
    many(world, 20)
    d = build(world, seeds=["karth"], regions=["north"])
    ids = [i.id for i in d.own]
    assert len(ids) == 12 and ids[0] == "karth" and d.own[0].reason == "seed"
    assert ids[1:10] == [f"f{i:02d}" for i in range(9)]            # region rule, oldest first
    assert [i.id for i in d.own[10:]] == ["f09", "f10"]             # two reserved slots, oldest not yet chosen
    assert d.own[10].reason == "oldest: last current 14760 days ago" # 59-01-01 to 100-01-01, 360-day years

def test_ongoing_and_links(world):
    d = build(world, role="conflict")
    assert d.own[0].id == "border-feud" and d.own[0].reason == "ongoing"
    d = build(world, role="population", seeds=["karth"])
    assert d.own[0].reason == "linked to karth"

def test_foreign(world):
    d = build(world, seeds=["karth-city"], last_reads=["conflicts/border-feud.md", "factions/velm.md"])
    assert d.foreign_paths == ["conflicts/border-feud.md", "population/karth-city.md"]
    assert {s["id"] for s in d.foreign_summaries} == {"karth-city"}
    assert d.own[0].id == "velm" and d.own[0].reason == "read last call"

def test_upstream_selection():
    ev = [{"id": f"e{i}", "importance": imp, "affects": aff} for i, (imp, aff) in enumerate(
        [(2, ["x"]), (5, ["y"]), (1, ["karth"]), (3, ["velm"]), (2, ["z"])])]
    out = select_upstream_events(ev, seeds=["karth"], dossier_ids=["velm"], limits=Limits())
    assert [e["id"] for e in out] == ["e1", "e2", "e3"]
    big = [{"id": f"b{i}", "importance": 5, "affects": []} for i in range(20)]
    assert len(select_upstream_events(big, [], [], Limits())) == 12
```

- [ ] **Step 2: Run** `python -m pytest tests/test_dossier.py -v`. Expected: FAIL on import.
- [ ] **Step 3: Implement** `chronicler/dossier.py`. A file picked for a reserved slot carries the `oldest` reason even if it also qualified under an earlier rule.
- [ ] **Step 4: Run** the tests. Expected: 5 passed.
- [ ] **Step 5: Commit** `feat: dossier rule and upstream event selection`.

---

### Task 11: Lint

**Files:**
- Create: `chronicler/lint.py`, `tests/test_lint.py`

**Interfaces:**
- Consumes: `policy.can_write`, `entity.*`, `canon.*`, `technology.*`, `index.Index`, `calendar.Period`, `config.Limits`.
- Produces:
  - `LintError(path: str, rule: str, message: str)`.
  - `lint_call(role: str, mode: str, before: Path, after: Path, changed: list[str], index: Index, limits: Limits, *, period: Period | None, dossier_own: list[str]) -> list[LintError]`.
    - `before` is the world folder in the main folder, `after` the world folder in the agent folder; `changed` are world-relative paths (the caller strips the `worlds/<world>/` prefix from `Repo.changed_files`).
    - `index` is the index of `before`.
  - `passing_files(changed: list[str], errors: list[LintError]) -> list[str]`: the changed paths with no error.
  - A path that fails `path` gets no further checks. The `as_of` rule applies to domain roles only.
  - Rules, by `rule` name:

| Rule | Fails when |
|---|---|
| `path` | A changed path is not writable by the role (`can_write`), including any change to `world.yaml` |
| `deleted` | A domain role deleted an entity file (entities end, they are not deleted) |
| `parse` | An entity, canon or technology file does not parse; canon format errors count |
| `entity` | Any message from `validate_entity` |
| `duplicate` | A new entity's id, name or an alias equals (case-insensitive) the id, name or an alias of an active entity or tombstone in `index` |
| `link` | A `links[].to` is neither an active id in `index` nor a file created in this call |
| `as_of` | Mode `tick` with a period: a file in `dossier_own` whose `as_of` is not the period's end; reported on the dossier path even when the file was not changed |
| `date` | A `since` or `as_of` later than the period's end |
| `tech` | Any message from `validate_tech`, or an entry present before the call is missing after it without appearing in some entry's `absorbs` |
| `canon_caps` | Any message from `check_caps`, or a duplicate id across canon files |
| `mode_limit` | More files changed than the mode allows (`revision_files`, `explore_files`) |
| `explore` | Mode `explore`: an entity's `status`, `links`, `ongoing` or `as_of` changed, a technology file changed, or an entity was created |

- [ ] **Step 1: Write the failing tests**

```python
import shutil
from chronicler.lint import *
from chronicler.index import build_index
from chronicler.entity import load_entity, dump_entity
from chronicler.calendar import Period, WorldDate
from chronicler.config import Limits
from chronicler.textio import write_text, read_text

P = Period(WorldDate(100, 1, 1), WorldDate(110, 1, 1))

def setup(world, tmp_path):
    after = tmp_path / "after"; shutil.copytree(world, after); return after

def edit(after, path, **kw):
    e = load_entity(after / path, path)
    for k, v in kw.items(): setattr(e, k, v)
    write_text(after / path, dump_entity(e))

def run(world, after, changed, role="factions", mode="tick", own=()):
    return lint_call(role, mode, world, after, changed, build_index(world), Limits(), period=P, dossier_own=list(own))

def rules(errs): return {e.rule for e in errs}

def test_clean_call(world, tmp_path):
    after = setup(world, tmp_path)
    edit(after, "factions/karth.md", as_of="110-01-01", summary="Still a grain kingdom.")
    assert run(world, after, ["factions/karth.md"], own=["factions/karth.md"]) == []

def test_stale_dossier_file_and_future_date(world, tmp_path):
    after = setup(world, tmp_path)
    edit(after, "factions/karth.md", as_of="111-01-01")
    errs = run(world, after, ["factions/karth.md"], own=["factions/karth.md", "factions/velm.md"])
    assert {(e.path, e.rule) for e in errs} >= {("factions/velm.md", "as_of"), ("factions/karth.md", "date")}

def test_path_and_world_yaml(world, tmp_path):
    after = setup(world, tmp_path)
    write_text(after / "world.yaml", "name: Hacked\n"); write_text(after / "population" / "x.md", "x")
    assert rules(run(world, after, ["world.yaml", "population/x.md"])) == {"path"}

def test_broken_and_duplicate_and_link(world, tmp_path):
    after = setup(world, tmp_path)
    write_text(after / "factions" / "bad.md", "---\nid: [x\n---\n")
    shutil.copy(after / "factions" / "velm.md", after / "factions" / "karthia.md")
    edit(after, "factions/karthia.md", id="karthia", name="the grain kingdom", as_of="110-01-01",
         links=[{"to": "ghost", "rel": "ally", "since": "105-01-01"}])
    errs = run(world, after, ["factions/bad.md", "factions/karthia.md"])
    assert rules(errs) == {"parse", "duplicate", "link"}
    assert passing_files(["factions/bad.md", "factions/karthia.md", "factions/ok.md"], errs) == ["factions/ok.md"]

def test_deletion_and_mode_limit(world, tmp_path):
    after = setup(world, tmp_path); (after / "factions" / "velm.md").unlink()
    assert "deleted" in rules(run(world, after, ["factions/velm.md"]))
    after2 = setup(world, tmp_path / "2")
    names = [f"factions/n{i}.md" for i in range(4)]
    for i, n in enumerate(names):
        shutil.copy(after2 / "factions" / "velm.md", after2 / n); edit(after2, n, id=f"n{i}", name=f"N{i}", aliases=[])
    assert "mode_limit" in rules(run(world, after2, names, mode="revision"))

def test_explore_adds_description_only(world, tmp_path):
    after = setup(world, tmp_path)
    e = load_entity(after / "factions" / "karth.md", "factions/karth.md"); e.body += "\nThe court meets in a salt hall.\n"
    write_text(after / "factions" / "karth.md", dump_entity(e))
    assert run(world, after, ["factions/karth.md"], mode="explore") == []
    edit(after, "factions/karth.md", status="ended", fate="Gone.")
    assert "explore" in rules(run(world, after, ["factions/karth.md"], mode="explore"))

def test_continuity_canon_caps(world, tmp_path):
    after = setup(world, tmp_path)
    write_text(after / "canon" / "factions.md", "".join(f"- [f-{i}] (about: ) x (source: s)\n" for i in range(41)))
    assert rules(run(world, after, ["canon/factions.md"], role="continuity", mode="audit")) == {"canon_caps"}
    write_text(after / "factions" / "karth.md", read_text(after / "factions" / "karth.md") + "x")
    assert "path" in rules(run(world, after, ["factions/karth.md"], role="continuity", mode="audit"))
```

- [ ] **Step 2: Run** `python -m pytest tests/test_lint.py -v`. Expected: FAIL on import.
- [ ] **Step 3: Implement** `chronicler/lint.py`. One private function per rule, each taking the same context object and returning `list[LintError]`; `lint_call` concatenates them.
- [ ] **Step 4: Run** the tests. Expected: 7 passed.
- [ ] **Step 5: Run the whole suite** `python -m pytest -v`. Expected: all tests of Tasks 1 to 11 pass.
- [ ] **Step 6: Commit** `feat: lint for agent calls`.

---

### Task 12: End-to-end check of one hand-driven call

**Files:**
- Create: `tests/test_call_flow.py`

**Interfaces:**
- Consumes: everything above. Produces nothing new; it proves the modules fit together the way §10.1 needs, with a scripted stand-in for the model.

- [ ] **Step 1: Write the test**

```python
from chronicler.calendar import Calendar, Period, WorldDate
from chronicler.config import Limits
from chronicler.dossier import build_dossier
from chronicler.entity import parse_entity, dump_entity
from chronicler.index import build_index, write_index
from chronicler.lint import lint_call, passing_files
from chronicler.tools import ToolBox, minimal_set

W = "worlds/testia"
CAL = Calendar([(f"M{i:02d}", 30) for i in range(1, 13)], [])

def test_one_call_from_branch_to_master(repo):
    L = Limits(); main_w, agent_w = repo.main / W, repo.agent / W
    period = Period(WorldDate(100, 1, 1), WorldDate(110, 1, 1))
    index = build_index(main_w)
    d = build_dossier("factions", index, CAL, period.start, L, seeds=[], regions=[], recently_changed=[], upstream=[], last_reads=[])
    own = [i.path for i in d.own]

    repo.start_call("T1-6-factions")
    box = ToolBox("factions", agent_w, minimal_set("factions", own, d.foreign_paths), "tick", L)
    files = box.read_necessary_files()
    box.read_file("population/karth-city.md")                       # an extra read
    for path in own:                                                # the "agent" brings each file current
        e = parse_entity(files[path], path); e.as_of = str(period.end)
        box.write_file(path, dump_entity(e))
    repo.commit_call("factions call")

    changed = [p.removeprefix(W + "/") for p in repo.changed_files("T1-6-factions")]
    errs = lint_call("factions", "tick", main_w, agent_w, changed, index, L, period=period, dossier_own=own)
    assert errs == [] and sorted(passing_files(changed, errs)) == sorted(own)

    repo.merge_call("T1-6-factions", "[testia] T1 110-01-01 | Factions: quiet decade.")
    repo.finish_call("T1-6-factions")
    ix = build_index(main_w); write_index(main_w, ix); repo.commit_main("[testia] T1 index")
    assert all(ix.active[i.id].as_of == "110-01-01" for i in d.own)
    assert [r.path for r in box.read_log] == ["population/karth-city.md"]
    assert repo.call_branches() == [] and repo.head("master") == repo.head()
```

- [ ] **Step 2: Run** `python -m pytest tests/test_call_flow.py -v`. Expected: PASS. A failure here means two modules disagree on an interface; fix the module, not the test.
- [ ] **Step 3: Commit** `test: end-to-end flow of one agent call without a model`.

---

## Spec coverage of this plan

| Spec | Task |
|---|---|
| §5 calendar and dates, §10.2 span grammar, §10.3 tick splitting | 2 |
| §7.1 entity files | 3 |
| §7.3 canon, §7.4 technology, §7.9 world notes | 4 |
| §7.5 state | 5 |
| §7.6 inbox, §10.3 follow-up selection | 6 |
| §7.2 index, §7.1 lifecycle steps 3 to 5 | 7 |
| §6 folders and refs, §10.1 git steps, §10.2 lock and guard, §10.7 rewind | 8 |
| §8.4 tools, policy, read log, write limits | 9 |
| §10.4 dossier, §8.1 upstream events | 10 |
| §10.1 step 6 lint, §7.3 caps, §8.6 limits | 11 |

Left for later plans: the model turn limit and report validation (Plan 2), pass records and briefs (Plan 2), the packet, audit, preflight, Inquiry and failure handling (Plan 3), every Chronicler model call, Genesis and the command-line program (Plan 4), prompts (Plan 5).
