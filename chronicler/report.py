"""Report of a domain agent: parsing and validation (spec 8.3)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import yaml

from .calendar import Calendar, Period, WorldDate, parse_date
from .roles import CODE, DOMAIN_ROLES
from .textio import load_yaml

_FENCE_RE = re.compile(r"```(?:yaml)?[ \t]*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_ALIASES = {"culture & religion": "culture", "culture and religion": "culture",
            "conflicts": "conflict"}
_KEYS = ("events", "inbox_done", "inbox_out", "schedule", "shared_proposals", "inquiries", "log")


class ReportError(ValueError):
    pass


def parse_report(text: str) -> dict:
    fences = _FENCE_RE.findall(text)
    body = fences[-1] if fences else text
    try:
        data = load_yaml(body)
    except yaml.YAMLError as e:
        raise ReportError(f"invalid YAML: {e}") from e
    if not isinstance(data, dict):
        raise ReportError("the report must be a YAML mapping")
    return data


def normalize_role(name: str) -> str | None:
    key = name.casefold().strip() if isinstance(name, str) else ""
    key = _ALIASES.get(key, key)
    return key if key in DOMAIN_ROLES else None


@dataclass
class Report:
    events: list[dict] = field(default_factory=list)
    inbox_done: list[dict] = field(default_factory=list)
    inbox_out: list[dict] = field(default_factory=list)
    schedule: list[dict] = field(default_factory=list)
    shared_proposals: list[dict] = field(default_factory=list)
    inquiries: list[dict] = field(default_factory=list)
    log: str = ""


def _text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _strs(v) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def validate_report(data: dict, *, role: str, tick: int, mode: str, period: Period | None,
                    cal: Calendar, ran_before: list[str],
                    pending_ids: set[str]) -> tuple[Report | None, list[str]]:
    errors: list[str] = []

    for key in data:
        if key not in _KEYS:
            errors.append(f"{key}: unknown top-level key")

    def items(key: str) -> list:
        v = data.get(key)
        if v is None:
            return []
        if not isinstance(v, list):
            errors.append(f"{key}: must be a list")
            return []
        return v

    def entries(key: str):
        for i, it in enumerate(items(key)):
            if isinstance(it, dict):
                yield i, it, f"{key}[{i}]"
            else:
                errors.append(f"{key}[{i}]: must be a mapping")

    def date_of(it: dict, name: str, path: str) -> WorldDate | None:
        try:
            d = parse_date(it.get(name))
        except ValueError:
            errors.append(f"{path}.{name}: not a Y-MM-DD date: {it.get(name)!r}")
            return None
        if not cal.valid(d):
            errors.append(f"{path}.{name}: {d} is not a date of this calendar")
            return None
        return d

    def need_text(it: dict, name: str, path: str) -> None:
        if not _text(it.get(name)):
            errors.append(f"{path}.{name}: must be a non-empty string")

    def need_list(it: dict, name: str, path: str) -> None:
        if it.get(name) is not None and not _strs(it[name]):
            errors.append(f"{path}.{name}: must be a list of strings")

    # events
    event_ids: set[str] = set()
    if mode == "explore":
        if items("events"):
            errors.append("events: must be empty in explore mode")
    else:
        pattern = re.compile(rf"evt-T{tick}-{CODE[role]}-\d+")
        for i, ev, p in entries("events"):
            eid = ev.get("id")
            if not isinstance(eid, str) or not pattern.fullmatch(eid):
                errors.append(f"{p}.id: must match evt-T{tick}-{CODE[role]}-<n>")
            elif eid in event_ids:
                errors.append(f"{p}.id: duplicate id {eid}")
            else:
                event_ids.add(eid)
            d = date_of(ev, "date", p)
            if d is not None and period is not None and not period.contains(d):
                errors.append(f"{p}.date: {d} is outside the period "
                              f"({period.start} exclusive to {period.end} inclusive)")
            need_text(ev, "summary", p)
            need_list(ev, "caused_by", p)
            need_list(ev, "affects", p)
            imp = ev.get("importance")
            if isinstance(imp, bool) or not isinstance(imp, int) or not 1 <= imp <= 5:
                errors.append(f"{p}.importance: must be an integer from 1 to 5")

    for i, it, p in entries("inbox_done"):
        if not (isinstance(it.get("id"), str) and it["id"] in pending_ids):
            errors.append(f"{p}.id: {it.get('id')!r} is not a pending request")
        if it.get("result") not in ("done", "rejected"):
            errors.append(f"{p}.result: must be done or rejected")
        elif it["result"] == "rejected" and not _text(it.get("note")):
            errors.append(f"{p}.note: a rejection needs a non-empty note")

    out: list[dict] = []
    for i, it, p in entries("inbox_out"):
        to = normalize_role(it.get("to"))
        if to is None or to not in ran_before:
            errors.append(f"{p}.to: {it.get('to')!r} must be a role that already ran in this tick "
                          f"({', '.join(ran_before)})")
        if it.get("kind") != "effect":
            errors.append(f"{p}.kind: must be effect")
        if not _strs(it.get("about")):
            errors.append(f"{p}.about: must be a list of strings")
        date_of(it, "when", p)
        if not isinstance(it.get("urgent"), bool):
            errors.append(f"{p}.urgent: must be true or false")
        need_text(it, "text", p)
        src = it.get("source")
        if src is not None and not (isinstance(src, str) and src in event_ids):
            errors.append(f"{p}.source: {src!r} is not an event of this report")
        out.append({**it, "to": to})

    for i, it, p in entries("schedule"):
        d = date_of(it, "date", p)
        if d is not None and period is not None and d <= period.end:
            errors.append(f"{p}.date: {d} must be later than the period end {period.end}")
        if not _strs(it.get("about")):
            errors.append(f"{p}.about: must be a list of strings")
        need_text(it, "what", p)

    for i, it, p in entries("shared_proposals"):
        if it.get("target") not in ("canon", "technology"):
            errors.append(f"{p}.target: must be canon or technology")
        need_text(it, "text", p)
        need_text(it, "reason", p)

    for i, it, p in entries("inquiries"):
        need_text(it, "question", p)
        if not isinstance(it.get("boundary"), str):
            errors.append(f"{p}.boundary: must be a string")

    log = data.get("log")
    if log is None:
        log = ""
    elif isinstance(log, list) and all(isinstance(x, str) for x in log):
        log = "\n".join(log)
    elif not isinstance(log, str):
        errors.append("log: must be a string or a list of strings")
        log = ""

    if errors:
        return None, errors
    events = [{**e, "caused_by": e.get("caused_by") or [], "affects": e.get("affects") or []}
              for e in items("events")]
    return Report(events=events, inbox_done=items("inbox_done"), inbox_out=out,
                  schedule=items("schedule"), shared_proposals=items("shared_proposals"),
                  inquiries=items("inquiries"), log=log), []
