"""A prompt's step: a run of ticks, with failure handling (§10.10)."""
from collections.abc import Callable
from dataclasses import dataclass

from .calendar import Calendar, Span, WorldDate, parse_date, parse_span, split_until, within_limits
from .call import TickFailed
from .canon import CanonLine, parse_canon
from .decree import (Answer, Decree, canon_ids, decree_cap_lines, mandatory_item, preflight,
                     preflight_call, validate_decree)
from .index import build_index
from .record import PassRecord
from .roles import DISPLAY
from .runner import CallFailed, Stopped
from .state import load_state, save_state
from .textio import read_text, write_text
from .tick import (App, Paused, TickState, _world_yaml, apply_answer, continue_tick, cut_before,
                   delegate_proposal, make_ctx, run_tick, run_zero_pass, war_active, zero_pass_state)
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
               first_mandatory: list[dict]) -> tuple[list[PassRecord], str | None, dict | None]:
    """Run ticks up to `step.end`. Returns (finished ticks, failure, the paused info if it paused)."""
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
            result = run_tick(app, cal, period, mandatory, step)
        except TickFailed as e:
            repo.reset_main(base)
            return records, (f"{DISPLAY.get(e.role, 'Continuity')} failed ({e.reason}); "
                             f"{cur} to {step.end} was not simulated."), None
        if isinstance(result, Paused):
            return records, None, result.info
        records.append(result)
        mandatory = []
        cur = period.end
    return records, None, None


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
        if app.stop.is_set():
            raise Stopped()
        wy = _world_yaml(world)
        cal = Calendar.from_world(wy)
        end = _checked_end(wy, cal, state.date, span)
        prompt = repo.next_prompt()
        records, failure, paused = _run_ticks(app, cal, StepState([prompt], str(end)), [])
        if paused:
            return StepResult(prompt, records, load_state(world).date, paused=paused)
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
                if pick not in {l.id for l in lines}:
                    return Refused("no decree chosen to replace")
                if pick not in replaces:
                    replaces.append(pick)
        item = mandatory_item(id, decree.kind, decree.text, decree.about, until=decree.until,
                              replaces=replaces)
        save_state(world, state)
        repo.commit_main(f"[{cfg.world}] P{prompt} {state.date} | decree {id}")
        if end is not None:
            records, failure, paused = _run_ticks(app, cal, StepState([prompt], str(end)), [item])
            if paused:
                return StepResult(prompt, records, load_state(world).date, paused=paused)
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


def _boundary_about(world, boundary: str) -> list[str]:
    path = world / "canon" / "general.md"
    if not path.is_file():
        return []
    for line in parse_canon(read_text(path), general=True).all_lines():
        if line.id == boundary:
            return list(line.about)
    return []


def answer_inquiry(app: App, answer: Answer, *,
                   confirm: Callable[[Verdict], bool]) -> StepResult | Refused:
    repo, world, cfg = app.repo, app.main_world, app.cfg
    with repo.lock():
        g = repo.guard()
        if not g.ok:
            raise StepError(g.reason)
        before = repo.head()
        state = load_state(world)
        paused = state.paused
        if not paused:
            raise StepError("no step is paused")
        prompt = repo.next_prompt()
        ts = TickState.from_dict(paused["tick"])
        sp = paused["step"]
        step = StepState([*sp["prompts"], prompt], str(sp["end"]), int(sp["inquiries"]))
        inq = paused["inquiry"]
        id, role, question, boundary = inq["id"], inq["agent"], inq["question"], inq["boundary"]
        late = bool(paused["late"])
        about = _boundary_about(world, boundary)
        wy = _world_yaml(world)
        cal = Calendar.from_world(wy)
        ctx = make_ctx(app, cal, ts)
        text = answer.text
        if answer.kind == "delegate":
            try:
                rec = delegate_proposal(app, cal, ts, ctx, role, about, question, boundary)
            except CallFailed as e:
                repo.reset_main(before)
                return Refused("delegate failed", e.reason)
            proposals = [p for p in rec.report["shared_proposals"] if p["target"] == "canon"]
            if len(proposals) != 1:
                repo.reset_main(before)
                return Refused("delegate failed", f"expected one canon proposal, got {len(proposals)}")
            text = proposals[0]["text"]
        if answer.kind in ("define", "delegate"):
            world_notes = read_text(world / "world_notes.md") if (world / "world_notes.md").exists() else ""
            try:
                verdict, pre_rec = preflight_call(ctx, text=text, kind="answer", about=about,
                                                  world_notes=world_notes)
            except CallFailed as e:
                repo.reset_main(before)
                raise StepError(f"Continuity failed ({e.reason}); the answer was not applied.") from e
            # Later calls must not reuse a call number; the record keeps the preflight call.
            ts.call_no, ts.spent = ctx.call_no, ctx.spent
            ts.calls.append(pre_rec)
            status = verdict.preflight["status"]
            if status == "declined":
                repo.reset_main(before)
                return Refused("declined", verdict.notes)
            if status == "needs_confirmation" and not confirm(verdict):
                repo.reset_main(before)
                return Refused("not confirmed", verdict.notes)
            known = canon_ids(world)
            replaces = [c for c in verdict.preflight["conflicts"] if c in known]
            if boundary not in replaces:
                replaces.append(boundary)
            item = mandatory_item(id, "answer", text, about, boundary=boundary, replaces=replaces)
        else:
            item = mandatory_item(
                id, "veto", f"What {question!r} asked about does not happen; the boundary stays open.",
                about, boundary=boundary)
        date = str(ts.period.end)
        state = load_state(world)
        state.paused = None
        save_state(world, state)
        repo.commit_main(f"[{cfg.world}] {ts.pass_id} {date} | answer {id}")
        ts.mandatory.append(item)
        try:
            if late:
                counters = load_state(world).counters
                record_file = world / (rec_path := f"ticks/{ts.tick:04d}.md")
                partial = read_text(record_file) if record_file.is_file() else None
                repo.restore_tree(paused["raise_base"], cfg.world_rel,
                                  f"[{cfg.world}] {ts.pass_id} {date} | reset tick to before {DISPLAY[role]}")
                state = load_state(world)
                state.counters = {k: max(counters.get(k, 0), state.counters.get(k, 0))
                                  for k in {*counters, *state.counters}}
                state.paused = None
                save_state(world, state)
                if partial is not None:   # every call that happened stays in the record (§7.7)
                    write_text(world / rec_path, partial)
                repo.commit_main(f"[{cfg.world}] {ts.pass_id} {date} | counters kept after reset")
                cut_before(ts, role)
                ts.notes.append(f"tick reset to before {DISPLAY[role]} for {id}; "
                                f"calls after this re-run")
            elif item["kind"] == "answer":
                apply_answer(app, cal, ts, make_ctx(app, cal, ts), role, id)
            result = continue_tick(app, cal, ts, step)
        except TickFailed as e:
            repo.reset_main(before)
            raise StepError(f"{DISPLAY.get(e.role, 'Continuity')} failed ({e.reason}); "
                            f"the answer was not applied.") from e
        if isinstance(result, Paused):
            return StepResult(prompt, [], load_state(world).date, paused=result.info)
        records, failure, paused_again = _run_ticks(app, cal, step, [])
        records.insert(0, result)
        if paused_again:
            return StepResult(prompt, records, load_state(world).date, paused=paused_again)
        repo.tag_prompt(prompt)
        repo.push_prompt(prompt)
        return StepResult(prompt, records, load_state(world).date if failure else step.end, failure)
