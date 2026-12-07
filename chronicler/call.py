"""One agent call from a git call branch to master (spec §10.1)."""
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .brief import render_brief
from .calendar import Calendar, Period
from .config import AppConfig
from .gitops import Repo
from .inbox import Inbox, save_inbox
from .index import Index, build_index, write_index
from .lint import lint_call, passing_files
from .record import CallRecord
from .report import REPORT_SCHEMA, ReportError, parse_report, validate_report
from .runner import AgentSession, CallFailed
from .state import State, save_state
from .tools import ToolBox, minimal_set

DISPLAY: dict[str, str] = {
    "environment": "Environment", "arcana": "Arcana", "population": "Population",
    "economy": "Economy", "culture": "Culture & Religion", "factions": "Factions",
    "conflict": "Conflict",
}

NOTE_PARTIAL = "lint failed after revision; merged only passing files"
NOTE_REVISION_INVALID = "the report after the lint revision was invalid; kept the earlier report"


@dataclass
class CallContext:
    cfg: AppConfig
    repo: Repo
    client: object
    cal: Calendar
    tick: int
    period: Period
    index: Index
    inbox: Inbox
    state: State
    ran: list[str] = field(default_factory=list)
    call_no: int = 0


def commit_subject(world: str, tick: int, end: str, role: str, events: list[dict]) -> str:
    best = None
    for e in events:
        if best is None or e["importance"] > best["importance"]:
            best = e
    summary = best["summary"] if best else "quiet period."
    return f"[{world}] T{tick} {end} | {DISPLAY.get(role, role.capitalize())}: {summary}"


def load_system_prompt(prompts_dir: Path, role: str) -> str:
    return (Path(prompts_dir) / f"{role.capitalize()}-system-prompt.md").read_text(encoding="utf-8")


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items)


def run_agent_call(ctx: CallContext, role: str, brief: dict, dossier_own: list[str],
                   dossier_foreign: list[str], mode: str = "tick") -> CallRecord:
    cfg, repo, limits = ctx.cfg, ctx.repo, ctx.cfg.limits
    main_w, agent_w = cfg.repo / cfg.world_rel, cfg.agent / cfg.world_rel
    end = str(ctx.period.end)

    ctx.call_no += 1
    name = f"T{ctx.tick}-{ctx.call_no}-{role}"
    repo.commit_main(f"[{cfg.world}] T{ctx.tick} {end} | app")
    repo.start_call(name)
    try:
        minimal = minimal_set(role, dossier_own, dossier_foreign)
        box = ToolBox(role, agent_w, minimal, mode, limits)
        session = AgentSession(ctx.client, cfg.models[role], load_system_prompt(cfg.prompts_dir, role),
                               box, limits, cfg.effort.get(role), output_schema=REPORT_SCHEMA)
        notes: list[str] = []
        pending = {i.id for i in ctx.inbox.pending_for(role)}

        def check(text: str):
            try:
                data = parse_report(text)
            except ReportError as e:
                return None, [str(e)]
            return validate_report(data, role=role, tick=ctx.tick, mode=mode, period=ctx.period,
                                   cal=ctx.cal, ran_before=ctx.ran, pending_ids=pending)

        report, errors = check(session.start(render_brief(brief)))
        for _ in range(limits.report_corrections):
            if not errors:
                break
            report, errors = check(session.reply(
                "Your report is invalid. Fix these errors and return the whole JSON report:\n"
                + _bullets(errors)))
        if errors:
            raise CallFailed("invalid_report", "; ".join(errors))

        def lint():
            repo.commit_call(f"[{cfg.world}] {name}")
            changed = repo.changed_files(name, under=cfg.world_rel)
            errs = lint_call(role, mode, main_w, agent_w, changed, ctx.index, limits,
                             period=ctx.period, dossier_own=dossier_own)
            return changed, errs

        changed, lint_errors = lint()
        for _ in range(limits.lint_revisions):
            if not lint_errors:
                break
            box.begin_revision()
            text = session.reply(
                f"The lint found these errors. Fix only these, in at most {limits.revision_files} "
                "files, then return the whole JSON report again:\n"
                + _bullets([f"{e.path}: {e.rule}: {e.message}" for e in lint_errors]))
            new, new_errors = check(text)
            if new_errors:
                notes.append(NOTE_REVISION_INVALID)
            else:
                report = new
            changed, lint_errors = lint()
        partial = bool(lint_errors)
        merged = passing_files(changed, lint_errors) if partial else changed
        if partial:
            notes.append(NOTE_PARTIAL)

        subject = commit_subject(cfg.world, ctx.tick, end, role, report.events)
        repo.merge_call(name, subject, only=merged if partial else None, under=cfg.world_rel)
        repo.finish_call(name)
    except Exception:
        repo.discard_call(name)
        raise

    for it in report.inbox_done:
        ctx.inbox.answer(it["id"], it["result"], it.get("note") or "")
    for it in report.inbox_out:
        ctx.inbox.add(ctx.tick, role, it["to"], "effect", it["about"], it["when"],
                      it.get("source") or name, it["urgent"], it["text"])
    ctx.state.add_schedule(report.schedule, by=role)
    save_inbox(main_w, ctx.inbox)
    save_state(main_w, ctx.state)
    ctx.index = build_index(main_w)
    write_index(main_w, ctx.index)
    ctx.ran.append(role)

    return CallRecord(name=name, role=role, mode=mode, brief=brief, minimal=minimal,
                      reads=list(box.read_log), written=list(box.written), report=asdict(report),
                      merged=merged, usage=session.usage, turns=session.turns, notes=notes)
