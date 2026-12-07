"""The Observe and Intervene actions: intake, span choice, notes and the decree loops (§10.2, §10.5, §10.11)."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from . import chron
from .blocks import Choice, ChoiceBlock, cap_block, choice_error, confirm_block, match_decree
from .calendar import Calendar, Span, WorldDate, parse_date, parse_span, within_limits
from .decree import Decree, canon_ids, decree_cap_lines, preflight_call, validate_decree
from .index import build_index
from .notes import Note, NoteChange, parse_notes, render_notes, validate_notes
from .state import load_state
from .step import StepError, StepResult, run_intervention, run_step
from .textio import read_text
from .tools import RollTool
from .tick import App, _world_yaml, make_ctx, zero_pass_state
from .verdict import Verdict

_STR = {"type": "string"}
_NULL = {"type": "null"}

_DECREE_OBJ = {
    "type": "object", "required": ["text", "kind", "until", "about"], "additionalProperties": False,
    "properties": {"text": _STR, "kind": {"type": "string", "enum": ["instant", "timed", "permanent"]},
                   "until": {"anyOf": [_STR, _NULL]}, "about": {"type": "array", "items": _STR}}}
_NOTE_OBJ = {
    "type": "object", "required": ["text", "replaces"], "additionalProperties": False,
    "properties": {"text": _STR, "replaces": {"anyOf": [_STR, _NULL]}}}
_INTAKE_SCHEMA = {
    "type": "object", "required": ["decrees", "notes"], "additionalProperties": False,
    "properties": {
        "decrees": {"type": "array", "items": _DECREE_OBJ},
        "notes": {"type": "array", "items": _NOTE_OBJ}}}

_INT = {"type": "integer", "minimum": 0}
_SPAN_SCHEMA = {
    "type": "object", "required": ["years", "months", "days", "reason"], "additionalProperties": False,
    "properties": {"years": _INT, "months": _INT, "days": _INT, "reason": _STR}}

_NOTES_SCHEMA = {
    "type": "object", "required": ["notes", "summary"], "additionalProperties": False,
    "properties": {"notes": {"type": "array", "items": {
        "type": "object", "required": ["id", "text"], "additionalProperties": False,
        "properties": {"id": _STR, "text": _STR}}}, "summary": _STR}}


class InputRejected(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class Declined(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


@dataclass
class IntakeNote:
    text: str
    replaces: str | None


@dataclass
class Intake:
    decrees: list[Decree]
    notes: list[IntakeNote]


@dataclass
class Outcome:
    result: StepResult
    note_summary: str | None
    withdrawn: bool


def _world_notes(app: App) -> str:
    path = app.main_world / "world_notes.md"
    return read_text(path) if path.is_file() else ""


def intake(app: App, text: str, *, decree_only: bool = False) -> Intake:
    world = app.main_world
    cal = Calendar.from_world(_world_yaml(world))
    today = parse_date(load_state(world).date)
    active = {i for i, r in build_index(world).active.items() if r.status == "active"}
    note_ids = {n.id for n in parse_notes(_world_notes(app))[0]}

    def check(data: dict) -> list[str]:
        decrees, notes = data["decrees"], data["notes"]
        errors: list[str] = []
        if not decrees and (decree_only or not notes):
            errors.append("the answer needs at least one decree" if decree_only
                          else "the text must contain at least one decree or one note")
        if decree_only and notes:
            errors.append("notes must be empty when decree_only is true")
        for i, d in enumerate(decrees):
            pfx = f"decrees[{i}]: " if len(decrees) > 1 else ""
            errors += [pfx + e for e in validate_decree(
                Decree(d["text"], d["kind"], d["until"], list(d["about"])), cal, today)]
            errors += [f"{pfx}about id {a!r} is not an active entity"
                       for a in d["about"] if a not in active]
        for i, n in enumerate(notes):
            pfx = f"notes[{i}]: " if len(notes) > 1 else ""
            if not n["text"].strip():
                errors.append(f"{pfx}the note text is empty")
            if n["replaces"] is not None and n["replaces"] not in note_ids:
                errors.append(f"{pfx}replaces {n['replaces']!r} is not an existing note id")
        return errors

    data = chron.ask(app.env, "intake", {"context": chron.context(world), "text": text,
                                         "decree_only": decree_only}, _INTAKE_SCHEMA, check=check)
    decrees = [Decree(d["text"], d["kind"], d["until"], list(d["about"])) for d in data["decrees"]]
    notes = [IntakeNote(n["text"], n["replaces"]) for n in data["notes"]]
    return Intake(decrees, notes)


def span_words(span: Span) -> str:
    parts = [f"{n} {unit}{'' if n == 1 else 's'}"
             for n, unit in ((span.years, "year"), (span.months, "month"), (span.days, "day")) if n]
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _scale(app: App) -> tuple[Calendar, WorldDate, Span, Span]:
    wy = _world_yaml(app.main_world)
    tsl = wy.get("time_scale_limits") or {}
    lo, hi = (parse_span(str(tsl[k]))[0] for k in ("min", "max"))
    return Calendar.from_world(wy), parse_date(load_state(app.main_world).date), lo, hi


def check_span(app: App, span: Span) -> str | None:
    if span.is_zero:
        return "Choose a span longer than zero."
    cal, start, lo, hi = _scale(app)
    if not within_limits(cal, start, span, lo, hi):
        return f"Choose a span between {span_words(lo)} and {span_words(hi)}."
    return None


def _emit_span(app: App, span: Span) -> None:
    app.progress({"kind": "span", "years": span.years, "months": span.months, "days": span.days})


def choose_span(app: App, decree_texts: list[str]) -> Span:
    world = app.main_world

    def check(data: dict) -> list[str]:
        return ["the span is zero; choose a span longer than zero"] \
            if not (data["years"] or data["months"] or data["days"]) else []

    wy = _world_yaml(world)
    data = chron.ask(app.env, "span", {"context": chron.context(world), "decrees": decree_texts,
                                       "limits": wy.get("time_scale_limits")}, _SPAN_SCHEMA, check=check,
                    roll=RollTool())
    span = Span(data["years"], data["months"], data["days"])
    cal, start, lo, hi = _scale(app)

    def days(s: Span) -> int:
        return cal.days_between(start, cal.add(start, s))

    if days(span) < days(lo):
        span = lo
    elif days(span) > days(hi):
        span = hi
    _emit_span(app, span)
    return span


def write_note(app: App, text: str, replaces: str | None, prompt: int) -> NoteChange:
    limits = app.cfg.limits
    old = {n.id: n.source for n in parse_notes(_world_notes(app))[0]}

    def build(data: dict) -> list[Note]:
        return [Note(n["id"], n["text"].strip(), old.get(n["id"], f"P-{prompt:04d}")) for n in data["notes"]]

    def check(data: dict) -> list[str]:
        return validate_notes(build(data), limits)

    data = chron.ask(app.env, "notes", {"world_notes": _world_notes(app), "note": text,
                                        "replaces": replaces, "cap": limits.notes_max},
                     _NOTES_SCHEMA, check=check)
    return NoteChange(render_notes(build(data)), data["summary"])


def _preflight(app: App, cal: Calendar, prompt: int, decree: Decree) -> Verdict:
    ts = zero_pass_state(app, cal, prompt, [], [])
    return preflight_call(make_ctx(app, cal, ts), text=decree.text, kind=decree.kind,
                          about=decree.about, world_notes=_world_notes(app))[0]


def _checked(app: App, span: Span | None) -> None:
    error = check_span(app, span) if span is not None else None
    if error:
        raise StepError(error)


def run_observe(app: App, span: Span | None) -> Outcome:
    with app.repo.lock():
        _checked(app, span)
        if span is None:
            span = choose_span(app, [])
        else:
            _emit_span(app, span)
        return Outcome(run_step(app, span), None, False)


def _confirm(app: App, cal: Calendar, prompt: int, decree: Decree, verdict: Verdict,
             ask: Callable[[ChoiceBlock], Choice]) -> tuple[Decree | None, Verdict]:
    block = confirm_block(app, decree, verdict)
    while True:
        choice = ask(block)
        if choice.option == 4:
            return None, verdict
        if error := choice_error(choice):
            block.error = error
            continue
        decree = intake(app, choice.text, decree_only=True).decrees[0]
        for _ in range(app.cfg.limits.confirm_preflights):
            verdict = _preflight(app, cal, prompt, decree)
            if verdict.preflight["status"] != "needs_confirmation":
                break
        status = verdict.preflight["status"]
        if status == "declined":
            raise Declined(verdict.notes)
        if status in ("unclear", "needs_confirmation"):
            block.error = verdict.notes
            continue
        return decree, verdict


def _cap(decree: Decree, lines, limits, ask: Callable[[ChoiceBlock], Choice]) -> str:
    block = cap_block(decree, lines, limits)
    while True:
        choice = ask(block)
        if choice.option != 1:
            if 0 <= choice.option - 2 < len(block.ids):
                return block.ids[choice.option - 2]
            block.error = "Pick one of the listed decrees, or name one."
            continue
        if error := choice_error(choice):
            block.error = error
            continue
        match = match_decree(choice.text, lines)
        if match is not None:
            return match
        block.error = "No standing decree matches that text."


def _preflight_decree(app: App, cal: Calendar, prompt: int, decree: Decree,
                      ask: Callable[[ChoiceBlock], Choice],
                      ) -> tuple[Decree | None, list[str], bool]:
    """Run preflight, confirmation and cap for one decree. Returns (decree, replaces, withdrawn)."""
    limits = app.cfg.limits
    world = app.main_world
    verdict = _preflight(app, cal, prompt, decree)
    status = verdict.preflight["status"]
    if status == "declined":
        raise Declined(verdict.notes)
    if status == "unclear":
        raise InputRejected(verdict.notes)
    if status == "needs_confirmation":
        decree, verdict = _confirm(app, cal, prompt, decree, verdict, ask)
        if decree is None:
            return None, [], True
    known = canon_ids(world)
    replaces = [c for c in verdict.preflight["conflicts"] if c in known]
    lines = decree_cap_lines(world, limits) if decree.kind != "instant" else []
    if lines:
        picked = _cap(decree, lines, limits, ask)
        if picked not in replaces:
            replaces.append(picked)
    return decree, replaces, False


def run_intervene(app: App, text: str, span: Span | None,
                  ask: Callable[[ChoiceBlock], Choice]) -> Outcome:
    repo, world, limits = app.repo, app.main_world, app.cfg.limits
    with repo.lock():
        g = repo.guard()
        if not g.ok:
            raise StepError(g.blocked)
        if load_state(world).paused:
            raise StepError("a step is paused waiting on an Inquiry")
        _checked(app, span)
        prompt = repo.next_prompt()
        taken = intake(app, text)
        decree_pairs: list[tuple[Decree, list[str]]] = []
        withdrawn = False
        if taken.decrees:
            cal = Calendar.from_world(_world_yaml(world))
            for decree in taken.decrees:
                d, replaces, w = _preflight_decree(app, cal, prompt, decree, ask)
                if d is None:
                    withdrawn = True
                else:
                    decree_pairs.append((d, replaces))
        if span is None:
            span = choose_span(app, [d.text for d, _ in decree_pairs])
        else:
            _emit_span(app, span)
        note_change = None
        for n in taken.notes:
            note_change = write_note(app, n.text, n.replaces, prompt)
        summary = note_change.summary if note_change else None
        if not decree_pairs:
            return Outcome(run_step(app, span, note=note_change), summary, withdrawn)
        return Outcome(run_intervention(app, span, decree_pairs, note=note_change), summary, False)
