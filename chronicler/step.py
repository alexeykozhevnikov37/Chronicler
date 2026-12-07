"""A prompt's step: one tick over the whole span, with failure handling (§10.3, §10.10)."""
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from .calendar import Calendar, Period, Span, WorldDate, parse_date, parse_span, within_limits
from .call import TickFailed
from .canon import parse_canon
from .decree import Answer, Decree, canon_ids, mandatory_item, preflight_call, validate_decree
from .notes import NoteChange
from .record import PassRecord
from .roles import DISPLAY
from .runner import CallFailed, Stopped
from .state import load_state, save_state
from .textio import read_text, write_text
from .tick import App, Paused, TickState, _world_yaml, apply_answer, continue_tick, cut_before, make_ctx, run_tick


class StepError(Exception):
    pass


@dataclass
class StepResult:
    prompt: int
    tick: PassRecord | None
    date: str
    paused: dict | None = None


def _zero_span() -> dict:
    return {"years": 0, "months": 0, "days": 0}


@dataclass
class StepState:
    prompts: list[int]
    end: str
    inquiries: int = 0
    span: dict = field(default_factory=_zero_span)   # {"years", "months", "days"}
    tick: int | None = None   # set when the step's tick finishes
    events: list[dict] = field(default_factory=list)   # that tick's events


def _span_dict(span: Span) -> dict:
    return {"years": span.years, "months": span.months, "days": span.days}


@contextmanager
def _abandon_on_failure(app: App, before: str) -> Iterator[None]:
    """A failed or stopped tick leaves nothing: `master` goes back to `before` (§10.10)."""
    try:
        yield
    except TickFailed as e:
        app.repo.reset_main(before)
        raise StepError(f"{DISPLAY.get(e.role, 'Continuity')} failed ({e.reason}); "
                        f"the step was not simulated.") from e
    except CallFailed as e:   # a Chronicler call of a hook
        app.repo.reset_main(before)
        raise StepError(f"Chronicler failed ({e.reason}); the step was not simulated.") from e
    except Stopped:
        app.repo.reset_main(before)
        raise


def _run_tick(app: App, cal: Calendar, step: StepState, mandatory: list[dict]) -> PassRecord | Paused:
    """Run the step's one tick over `Period(today, end)`."""
    today = parse_date(load_state(app.main_world).date)
    return run_tick(app, cal, Period(today, parse_date(step.end)), mandatory, step)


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


def _write_note(app: App, note: NoteChange | None, prompt: int, date: str) -> None:
    """The note is committed inside the prompt, so Undo takes it away with the step (§10.11)."""
    if note is None:
        return
    write_text(app.main_world / "world_notes.md", note.content)
    app.repo.commit_main(f"[{app.cfg.world}] P{prompt} {date} | note")


def _finish(app: App, step: StepState, prompt: int, before: str) -> None:
    """The end of a step that did not pause: last span, the hook, the commit, the tag and the push.
    A failure of the hook abandons the prompt; the tag and the push come after it."""
    world = app.main_world
    with _abandon_on_failure(app, before):
        state = load_state(world)
        state.last_span = dict(step.span)
        save_state(world, state)
        if app.end_of_step is not None:
            app.end_of_step(step)
        app.repo.commit_main(f"[{app.cfg.world}] P{prompt} {state.date} | end of step")
    app.repo.tag_prompt(prompt)
    app.repo.push_prompt(prompt)


def _result(app: App, prompt: int, step: StepState, record: PassRecord | Paused,
            before: str) -> StepResult:
    if isinstance(record, Paused):
        return StepResult(prompt, None, load_state(app.main_world).date, paused=record.info)
    _finish(app, step, prompt, before)
    return StepResult(prompt, record, load_state(app.main_world).date)


def run_step(app: App, span: Span, *, note: NoteChange | None = None) -> StepResult:
    repo, world = app.repo, app.main_world
    with repo.lock():
        g = repo.guard()
        if not g.ok:
            raise StepError(g.blocked)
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
        step = StepState([prompt], str(end), span=_span_dict(span))
        with _abandon_on_failure(app, before):
            _write_note(app, note, prompt, state.date)
            record = _run_tick(app, cal, step, [])
        return _result(app, prompt, step, record, before)


@dataclass
class Refused:
    reason: str
    notes: str = ""


def run_intervention(app: App, span: Span,
                     decrees: list[tuple[Decree, list[str]]], *,
                     note: NoteChange | None = None) -> StepResult:
    """A step with decrees as mandatory items of its tick. Each entry is (decree, replaces)."""
    repo, world, cfg = app.repo, app.main_world, app.cfg
    with repo.lock():
        g = repo.guard()
        if not g.ok:
            raise StepError(g.blocked)
        before = repo.head()
        state = load_state(world)
        if state.paused:
            raise StepError("a step is paused waiting on an Inquiry")
        if app.stop.is_set():
            raise Stopped()
        wy = _world_yaml(world)
        cal = Calendar.from_world(wy)
        for decree, _ in decrees:
            errors = validate_decree(decree, cal, parse_date(state.date))
            if errors:
                raise StepError("; ".join(errors))
        end = _checked_end(wy, cal, state.date, span)
        prompt = repo.next_prompt()
        step = StepState([prompt], str(end), span=_span_dict(span))
        with _abandon_on_failure(app, before):
            _write_note(app, note, prompt, state.date)
            state = load_state(world)
            items = []
            ids = []
            for decree, replaces in decrees:
                id = f"D-{state.take('decree')}"
                ids.append(id)
                items.append(mandatory_item(id, decree.kind, decree.text, decree.about,
                                            until=decree.until, replaces=list(replaces)))
            save_state(world, state)
            repo.commit_main(f"[{cfg.world}] P{prompt} {state.date} | decrees {', '.join(ids)}")
            record = _run_tick(app, cal, step, items)
        return _result(app, prompt, step, record, before)


def _boundary_about(world, boundary: str) -> list[str]:
    path = world / "canon" / "general.md"
    if not path.is_file():
        return []
    for line in parse_canon(read_text(path), general=True).all_lines():
        if line.id == boundary:
            return list(line.about)
    return []


def answer_inquiry(app: App, answer: Answer) -> StepResult | Refused:
    repo, world, cfg = app.repo, app.main_world, app.cfg
    with repo.lock():
        g = repo.guard()
        if not g.ok:
            raise StepError(g.blocked)
        before = repo.head()   # the pause tag: every failure returns to it
        state = load_state(world)
        paused = state.paused
        if not paused:
            raise StepError("no step is paused")
        if answer.kind not in ("define", "veto") or not answer.text.strip():
            raise StepError("an answer is a definition or a veto, and it needs text")
        app.progress({"kind": "phase", "phase": "fate"})
        prompt = repo.next_prompt()
        ts = TickState.from_dict(paused["tick"])
        sp = paused["step"]
        step = StepState([*sp["prompts"], prompt], str(sp["end"]), int(sp["inquiries"]),
                         dict(sp.get("span") or _zero_span()), sp.get("tick"),
                         list(sp.get("events") or []))
        inq = paused["inquiry"]
        id, role, boundary = inq["id"], inq["agent"], inq["boundary"]
        late = bool(paused["late"])
        about = _boundary_about(world, boundary)
        wy = _world_yaml(world)
        cal = Calendar.from_world(wy)
        ctx = make_ctx(app, cal, ts)
        if answer.kind == "define":
            world_notes = read_text(world / "world_notes.md") if (world / "world_notes.md").exists() else ""
            try:
                verdict, pre_rec = preflight_call(ctx, text=answer.text, kind="answer", about=about,
                                                  world_notes=world_notes, question=inq["question"])
            except CallFailed as e:
                repo.reset_main(before)
                raise StepError(f"Continuity failed ({e.reason}); the answer was not applied.") from e
            except Stopped:
                repo.reset_main(before)
                raise
            # Later calls must not reuse a call number; the record keeps the preflight call.
            ts.call_no, ts.spent = ctx.call_no, ctx.spent
            ts.calls.append(pre_rec)
            status = verdict.preflight["status"]
            if status in ("unclear", "declined", "needs_confirmation"):
                repo.reset_main(before)
                return Refused(status, verdict.notes)
            known = canon_ids(world)
            replaces = [c for c in verdict.preflight["conflicts"] if c in known]
            if boundary not in replaces:
                replaces.append(boundary)
            item = mandatory_item(id, "answer", answer.text, about, boundary=boundary, replaces=replaces)
        else:
            item = mandatory_item(id, "veto", answer.text, about, boundary=boundary)
            app.progress({"kind": "phase", "phase": "normal"})
        date = str(ts.period.end)
        state = load_state(world)
        state.paused = None
        save_state(world, state)
        with _abandon_on_failure(app, before):
            repo.commit_main(f"[{cfg.world}] {ts.pass_id} {date} | answer {id}")
            ts.mandatory.append(item)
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
            if answer.kind == "define":
                app.progress({"kind": "phase", "phase": "normal"})
            record = continue_tick(app, cal, ts, step)
        return _result(app, prompt, step, record, before)
