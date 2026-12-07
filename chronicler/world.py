"""The world sheet and `world.yaml` checks of Genesis (§5, §10.8)."""
from __future__ import annotations

from .calendar import Calendar, parse_date, parse_span
from .config import Limits
from .notes import Note, render_notes
from .report import _STR, _STRS, _arr, _obj

MAGIC_LEVELS = ("none", "low", "medium", "high")

SHEET_SCHEMA: dict = _obj(
    name=_STR,
    tone=_STR,
    magic={"type": "string", "enum": list(MAGIC_LEVELS)},
    magic_notes=_STR,
    prolog=_STR,
    world_notes=_STRS,
    calendar=_obj(
        months=_arr(_obj(name=_STR, days={"type": "integer"})),
        seasons=_arr(_obj(name=_STR, months=_STRS)),
        start_date=_STR,
    ),
)

_WORLD_FIELDS = ("name", "tone", "style", "magic", "magic_notes", "start_date", "calendar",
                 "time_scale_limits", "prolog")


def _calendar_errors(calendar, label: str) -> tuple[Calendar | None, list[str]]:
    errors: list[str] = []
    try:
        months = calendar["months"]
        if not months:
            return None, [f"{label}: the calendar needs at least one month"]
        names = [m["name"] for m in months]
        for m in months:
            if not isinstance(m["days"], int) or isinstance(m["days"], bool) or m["days"] < 1:
                errors.append(f"{label}: month {m['name']!r} needs a positive whole number of days")
        if len(set(names)) != len(names):
            errors.append(f"{label}: month names must be unique")
        hard = len(errors)
        for s in calendar.get("seasons") or []:
            for month in s["months"]:
                if month not in names:
                    errors.append(f"{label}: season {s['name']!r} names the month {month!r}, "
                                  "which is not in the calendar")
        if hard:
            return None, errors
        if errors:    # a season is wrong; the months still serve the date checks
            return Calendar([(m["name"], m["days"]) for m in months], []), errors
        return Calendar.from_world({"calendar": calendar}), []
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        return None, [f"{label}: the calendar is malformed ({type(e).__name__}: {e})"]


def check_sheet(sheet: dict, name: str, limits: Limits) -> list[str]:
    errors: list[str] = []
    if sheet.get("name") != name:
        errors.append(f"name: must be {name!r}, not {sheet.get('name')!r}")
    cal, cal_errors = _calendar_errors(sheet.get("calendar"), "calendar")
    errors += cal_errors
    if cal is not None:
        try:
            if not cal.valid(parse_date(sheet["calendar"].get("start_date"))):
                errors.append(f"calendar.start_date: {sheet['calendar'].get('start_date')!r} "
                              "is not a date of this calendar")
        except ValueError:
            errors.append(f"calendar.start_date: {sheet['calendar'].get('start_date')!r} is not a Y-MM-DD date")
    notes = sheet.get("world_notes") or []
    if len(notes) > limits.notes_max:
        errors.append(f"world_notes: {len(notes)} notes, cap is {limits.notes_max}")
    for i, text in enumerate(notes):
        if len(text) > limits.note_chars:
            errors.append(f"world_notes[{i}]: {len(text)} characters, cap is {limits.note_chars}")
        if not text.strip() or "\n" in text:
            errors.append(f"world_notes[{i}]: must be one non-empty line")
    if not str(sheet.get("prolog") or "").strip():
        errors.append("prolog: must not be empty")
    return errors


def _span_days(cal: Calendar | None, start, value, label: str, errors: list[str]) -> int | None:
    parsed = parse_span(value) if isinstance(value, str) else None
    if parsed is None or parsed[1]:
        errors.append(f"time_scale_limits.{label}: {value!r} is not a span such as 1d, 3m or 100y")
        return None
    span = parsed[0]
    if cal is None:
        return 0 if span.is_zero else 1
    return cal.days_between(start, cal.add(start, span))


def validate_world_yaml(data: dict, sheet: dict) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["world.yaml: must be a mapping"]
    for key in _WORLD_FIELDS:
        if key not in data:
            errors.append(f"world.yaml: missing field '{key}'")
    for key in ("name", "tone", "magic", "magic_notes", "prolog"):
        if key in data and data[key] != sheet.get(key):
            errors.append(f"world.yaml: {key} must equal the confirmed sheet's")
    start = (sheet.get("calendar") or {}).get("start_date")
    if "start_date" in data and data["start_date"] != start:
        errors.append("world.yaml: start_date must equal the confirmed sheet's")
    if "calendar" in data:
        want = {k: v for k, v in (sheet.get("calendar") or {}).items() if k != "start_date"}
        got = data["calendar"]
        got = {k: v for k, v in got.items() if k != "start_date"} if isinstance(got, dict) else got
        if got != want:
            errors.append("world.yaml: calendar must equal the confirmed sheet's")
    limits = data.get("time_scale_limits")
    if "time_scale_limits" in data:
        if not isinstance(limits, dict) or "min" not in limits or "max" not in limits:
            errors.append("world.yaml: time_scale_limits needs 'min' and 'max'")
        else:
            cal, _ = _calendar_errors(sheet.get("calendar"), "calendar")
            try:
                base = parse_date(start)
                base = base if cal is not None and cal.valid(base) else parse_date("0-01-01")
            except ValueError:
                base = parse_date("0-01-01")
            low = _span_days(cal, base, limits["min"], "min", errors)
            high = _span_days(cal, base, limits["max"], "max", errors)
            if low == 0:
                errors.append("world.yaml: time_scale_limits.min must not be zero")
            elif low is not None and high is not None and low > high:
                errors.append("world.yaml: time_scale_limits.min must not exceed max")
    return errors


def notes_lines(world_notes: list[str]) -> str:
    return render_notes([Note(f"n-{i:02d}", text, "P-0001") for i, text in enumerate(world_notes, 1)])
