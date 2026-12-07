"""A prompt's step: a run of ticks, with failure handling (§10.10)."""
from dataclasses import dataclass

from .calendar import Calendar, Span, parse_date, parse_span, split_until, within_limits
from .call import TickFailed
from .index import build_index
from .record import PassRecord
from .roles import DISPLAY
from .state import load_state
from .tick import App, _world_yaml, run_tick, war_active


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
        start = parse_date(state.date)
        end = cal.add(start, span)
        tsl = wy.get("time_scale_limits") or {}
        missing = [k for k in ("min", "max") if k not in tsl]
        if missing:
            raise StepError("world.yaml has no time_scale_limits." + " or time_scale_limits.".join(missing))
        lo, hi = (parse_span(str(tsl[k]))[0] for k in ("min", "max"))
        if span.is_zero or not within_limits(cal, start, span, lo, hi):
            raise StepError(f"the span is zero or outside the time scale limits "
                            f"({tsl.get('min')} to {tsl.get('max')})")
        prompt = repo.next_prompt()
        records, failure = _run_ticks(app, cal, StepState([prompt], str(end)), [])
        if not records and failure:
            repo.reset_main(before)
            raise StepError(failure)
        repo.tag_prompt(prompt)
        repo.push_prompt(prompt)
        return StepResult(prompt, records, load_state(world).date if failure else str(end), failure)
