"""World calendar: dates (Y-MM-DD), spans, date arithmetic and tick splitting."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

_DATE_RE = re.compile(r"([0-9]+)-([0-9]{2})-([0-9]{2})")
_SPAN_RE = re.compile(r"(?:([0-9]+)y)?(?:([0-9]+)m)?(?:([0-9]+)d)?(?=\s|$)", re.IGNORECASE)


@dataclass(frozen=True, order=True)
class WorldDate:
    year: int
    month: int
    day: int

    def __str__(self) -> str:
        return f"{self.year}-{self.month:02d}-{self.day:02d}"


def parse_date(text: str) -> WorldDate:
    m = _DATE_RE.fullmatch(text) if isinstance(text, str) else None
    if not m:
        raise ValueError(f"not a Y-MM-DD date: {text!r}")
    return WorldDate(int(m.group(1)), int(m.group(2)), int(m.group(3)))


@dataclass(frozen=True)
class Span:
    years: int = 0
    months: int = 0
    days: int = 0

    @property
    def is_zero(self) -> bool:
        return not (self.years or self.months or self.days)


def parse_span(text: str) -> tuple[Span, str] | None:
    m = _SPAN_RE.match(text)
    if not m or not any(g is not None for g in m.groups()):
        return None
    y, mo, d = (int(g) if g is not None else 0 for g in m.groups())
    return Span(y, mo, d), text[m.end():].strip()


@dataclass(frozen=True)
class Period:
    """A stretch of time: start exclusive, end inclusive."""
    start: WorldDate
    end: WorldDate

    def contains(self, d: WorldDate) -> bool:
        return self.start < d <= self.end


class Calendar:
    def __init__(self, months: list[tuple[str, int]], seasons: list[tuple[str, list[int]]]):
        self.months = list(months)
        self.seasons = list(seasons)

    @classmethod
    def from_world(cls, world_yaml: dict) -> "Calendar":
        cal = world_yaml["calendar"]
        months = [(m["name"], int(m["days"])) for m in cal["months"]]
        index = {name: i + 1 for i, (name, _) in enumerate(months)}
        seasons = []
        for s in cal.get("seasons") or []:
            idx = [index[x] if isinstance(x, str) else int(x) for x in s["months"]]
            seasons.append((s["name"], idx))
        return cls(months, seasons)

    @property
    def year_days(self) -> int:
        return sum(n for _, n in self.months)

    def valid(self, d: WorldDate) -> bool:
        return (d.year >= 0 and 1 <= d.month <= len(self.months)
                and 1 <= d.day <= self.months[d.month - 1][1])

    def _ordinal(self, d: WorldDate) -> int:
        before = sum(n for _, n in self.months[: d.month - 1])
        return d.year * self.year_days + before + d.day - 1

    def _from_ordinal(self, n: int) -> WorldDate:
        year, rem = divmod(n, self.year_days)
        for i, (_, days) in enumerate(self.months):
            if rem < days:
                return WorldDate(year, i + 1, rem + 1)
            rem -= days
        raise AssertionError("unreachable")

    def add_days(self, d: WorldDate, n: int) -> WorldDate:
        return self._from_ordinal(self._ordinal(d) + n)

    def add(self, d: WorldDate, s: Span) -> WorldDate:
        year = d.year + s.years
        carry, month0 = divmod(d.month - 1 + s.months, len(self.months))
        year += carry
        day = min(d.day, self.months[month0][1])
        return self.add_days(WorldDate(year, month0 + 1, day), s.days)

    def days_between(self, a: WorldDate, b: WorldDate) -> int:
        return self._ordinal(b) - self._ordinal(a)

    def season_of(self, d: WorldDate) -> str:
        for name, months in self.seasons:
            if d.month in months:
                return name
        return ""


def split_ticks(cal: Calendar, start: WorldDate, span: Span, max_years: int) -> list[Period]:
    if span.is_zero:
        return []
    return split_until(cal, start, cal.add(start, span), max_years)


def split_until(cal: Calendar, start: WorldDate, end: WorldDate, max_years: int) -> list[Period]:
    total = cal.days_between(start, end)
    if total <= 0:
        return []
    n = max(1, math.ceil(total / (max_years * cal.year_days)))
    bounds = [start] + [cal.add_days(start, round(i * total / n)) for i in range(1, n + 1)]
    return [Period(bounds[i], bounds[i + 1]) for i in range(n)]


def within_limits(cal: Calendar, start: WorldDate, span: Span,
                  min_span: Span, max_span: Span) -> bool:
    def days(s: Span) -> int:
        return cal.days_between(start, cal.add(start, s))
    return days(min_span) <= days(span) <= days(max_span)
