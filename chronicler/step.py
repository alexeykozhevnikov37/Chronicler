"""A prompt's step: a run of ticks, with failure handling (§10.10)."""
from collections.abc import Callable
from dataclasses import dataclass

from .calendar import Calendar, Span, WorldDate, parse_date, parse_span, split_until, within_limits
from .call import TickFailed
from .canon import CanonLine
from .decree import Decree, canon_ids, decree_cap_lines, mandatory_item, preflight, validate_decree
from .index import build_index
from .record import PassRecord
from .roles import DISPLAY
from .runner import CallFailed
from .state import load_state, save_state
from .textio import read_text
from .tick import (App, _world_yaml, make_ctx, run_tick, run_zero_pass, war_active,
                   zero_pass_state)
from .verdict import Verdict


class StepError(Exception):
    pass


@dataclass
class StepResult:
    prompt: int
    ticks: list[PassRecord]
    date: str
    failure: str | None = None
    paused: dict | None = None


@dataclass
class StepState:
    prompts: list[int]
    end: str
    inquiries: int = 0


def _run_ticks(app: App, cal: Calendar, step: StepState,
               first_mandatory: list[dict]) -> tuple[list[PassRecord], str | None]:
    repo, world, limits = app.repo, app.main_world, app.cfg.limits
    end = parse_date(step.end)
    cur = parse_date(load_state(world).date)
    records: list[PassRecord] = []
    mandatory = list(first_mandatory)
    while cur < end:
        years = limits.war_tick_years if war_active(build_index(world)) else limits.tick_years
        period = split_until(cal, cur, end, years)[0]
        base = repo.head()
        try:
            records.append(run_tick(app, cal, period, mandatory))
        except TickFailed as e:
            repo.reset_main(base)
            return records, (f"{DISPLAY.get(e.role, 'Continuity')} failed ({e.reason}); "
                             f"{cur} to {step.end} was not simulated.")
        mandatory = []
        cur = period.end
    return records, None


def _checked_end(wy: dict, cal: Calendar, today: str, span: Span) -> WorldDate:
    """The end date of a non-zero span, which must lie within the world's time scale limits."""
    start = parse_date(today)
    end = cal.add(start, span)
    tsl = wy.get("time_scale_limits") or {}
    missing = [k for k in ("min", "max") if k not in tsl]
    if missing:
        raise StepError("world.yaml has no time_scale_limits." + " or time_scale_limits.".join(missing))
    lo, hi = (parse_span(str(tsl[k]))[0] for k in ("min", "max"))
    if span.is_zero or not within_limits(cal, start, span, lo, hi):
        raise StepError(f"the span is zero or outside the time scale limits "
                        f"({tsl.get('min')} to {tsl.get('max')})")
    return end


def run_step(app: App, span: Span) -> StepResult:
    repo, world = app.repo, app.main_world
    with repo.lock():
        g = repo.guard()
        if not g.ok:
            raise StepError(g.reason)
        before = repo.head()
        state = load_state(world)
        if state.paused:
            raise StepError("a step is paused waiting on an Inquiry")
        wy = _world_yaml(world)
        cal = Calendar.from_world(wy)
        end = _checked_end(wy, cal, state.date, span)
        prompt = repo.next_prompt()
        records, failure = _run_ticks(app, cal, StepState([prompt], str(end)), [])
        if not records and failure:
            repo.reset_main(before)
            raise StepError(failure)
        repo.tag_prompt(prompt)
        repo.push_prompt(prompt)
        return StepResult(prompt, records, load_state(world).date if failure else str(end), failure)


@dataclass
class Refused:
    reason: str
    notes: str = ""


def run_intervention(app: App, span: Span, decree: Decree, *, confirm: Callable[[Verdict], bool],
                     pick_replacement: Callable[[list[CanonLine]], str | None]) -> StepResult | Refused:
    repo, world, cfg = app.repo, app.main_world, app.cfg
    with repo.lock():
        g = repo.guard()
        if not g.ok:
            raise StepError(g.reason)
        before = repo.head()
        state = load_state(world)
        if state.paused:
            raise StepError("a step is paused waiting on an Inquiry")
        wy = _world_yaml(world)
        cal = Calendar.from_world(wy)
        errors = validate_decree(decree, cal, parse_date(state.date), str(wy.get("magic")) == "none",
                                 span.is_zero)
        if errors:
            raise StepError("; ".join(errors))
        end = None if span.is_zero else _checked_end(wy, cal, state.date, span)
        prompt = repo.next_prompt()
        id = f"D-{state.take('decree')}"
        world_notes = read_text(world / "world_notes.md") if (world / "world_notes.md").exists() else ""
        ctx = make_ctx(app, cal, zero_pass_state(app, cal, prompt, [], []))
        try:
            verdict = preflight(ctx, text=decree.text, kind=decree.kind, about=decree.about,
                                world_notes=world_notes)
        except CallFailed as e:
            raise StepError(f"Continuity failed ({e.reason}); the decree was not applied.") from e
        status = verdict.preflight["status"]
        if status == "declined":
            return Refused("declined", verdict.notes)
        if status == "needs_confirmation" and not confirm(verdict):
            return Refused("not confirmed", verdict.notes)
        known = canon_ids(world)
        replaces = [c for c in verdict.preflight["conflicts"] if c in known]
        if decree.kind != "instant":
            lines = decree_cap_lines(world, cfg.limits)
            if lines:
                pick = pick_replacement(lines)
                if pick is None:
                    return Refused("no decree chosen to replace")
                if pick not in replaces:
                    replaces.append(pick)
        item = mandatory_item(id, decree.kind, decree.text, decree.about, until=decree.until,
                              replaces=replaces)
        save_state(world, state)
        repo.commit_main(f"[{cfg.world}] P{prompt} {state.date} | decree {id}")
        if end is not None:
            records, failure = _run_ticks(app, cal, StepState([prompt], str(end)), [item])
            if not records and failure:
                repo.reset_main(before)
                raise StepError(failure)
            date = load_state(world).date if failure else str(end)
        else:
            try:
                records, failure = [run_zero_pass(app, cal, prompt, "decree", [item], decree.owners)], None
            except TickFailed as e:
                repo.reset_main(before)
                raise StepError(f"{DISPLAY.get(e.role, 'Continuity')} failed ({e.reason}); "
                                f"the decree was not applied.") from e
            date = state.date
        repo.tag_prompt(prompt)
        repo.push_prompt(prompt)
        return StepResult(prompt, records, date, failure)
