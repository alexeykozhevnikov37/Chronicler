import pytest

from chronicler.call import CallFailed, TickFailed, call_with_retry, run_agent_call, run_continuity_call
from tests.fakes import (FakeClient, continuity_with, quiet_with, response, scripted_agent, text,
                         tool, verdict_text)
from tests.test_call import ctx  # noqa: F401


def test_audit_merges_canon_and_returns_verdict(ctx):
    line = "- [c-2] (about: karth) Karth mints silver. (source: evt-T1-eco-1)\n"
    general = (ctx.cfg.repo / ctx.cfg.world_rel / "canon/general.md").read_text(encoding="utf-8")
    new = general.replace("## Boundaries", line + "\n## Boundaries")
    ctx.client = FakeClient(scripted_agent({"continuity": continuity_with(writes=[("canon/general.md", new)])}))
    v, rec = run_continuity_call(ctx, {"mode": "audit"}, "audit", changed_domains=["economy"],
                                 roles_in_pass=["economy"], mandatory_ids=set())
    assert v.result == "pass" and rec.merged == ["canon/general.md"] and rec.commit
    assert ctx.repo._m("log", "-1", "--format=%s").strip().endswith("| Continuity: pass")
    assert ctx.ran == [] and ctx.repo.call_branches() == []


def test_preflight_writes_nothing(ctx):
    head = ctx.repo.head()
    ctx.client = FakeClient(scripted_agent({"continuity": lambda f, kw: [
        response(tool("write_files", {"files": [{"path": "canon/general.md", "content": "x\n"}]}, "w"), stop="tool_use"),
        response(text(verdict_text(mode="preflight", preflight={"status": "accepted", "conflicts": []})))]}))
    v, rec = run_continuity_call(ctx, {"mode": "preflight"}, "preflight", changed_domains=[],
                                 roles_in_pass=[], mandatory_ids=set())
    assert v.preflight["status"] == "accepted" and rec.written == []
    assert "preflight" in ctx.client.calls[1]["messages"][-1]["content"][0]["content"]
    assert ctx.repo.head() == head and ctx.repo.call_branches() == []


def test_invalid_verdict_twice_fails(ctx):
    ctx.client = FakeClient(scripted_agent({"continuity": lambda f, kw: [response(text("{}")), response(text("{}"))]}))
    with pytest.raises(CallFailed) as e:
        run_continuity_call(ctx, {"mode": "audit"}, "audit", changed_domains=[], roles_in_pass=[], mandatory_ids=set())
    assert e.value.reason == "invalid_report"


def test_retry_then_success_and_double_failure(ctx):
    attempts = []

    def fn():
        attempts.append(1)
        if len(attempts) == 1:
            raise CallFailed("refusal")
        return "ok"
    notes = []
    assert call_with_retry(ctx, "economy", fn, notes) == "ok" and "retried" in notes[0]
    with pytest.raises(TickFailed) as e:
        call_with_retry(ctx, "economy", lambda: (_ for _ in ()).throw(CallFailed("api", "down")), [])
    assert (e.value.role, e.value.reason) == ("economy", "api")


def test_ordinary_files_requests_not_urgent(ctx):
    ctx.ran[:] = ["population"]
    ctx.client = FakeClient(scripted_agent({"factions": quiet_with(inbox_out=[
        {"to": "population", "kind": "effect", "about": ["karth-city"], "when": "105-01-01", "urgent": True, "text": "Now."}])}))
    run_agent_call(ctx, "factions", {"mode": "tick"}, ["factions/karth.md"], [], ordinary=True)
    assert ctx.inbox.pending_for("population")[0].urgent is False


def test_revision_mode_caps_own_files(ctx):
    ctx.client = FakeClient(scripted_agent({"factions": lambda f, kw: [
        response(tool("write_files", {"files": [{"path": f"factions/f{i}.md", "content": "x\n"}
                                                for i in range(4)]}, "w"), stop="tool_use"),
        response(text("{}")), response(text("{}"))]}))
    with pytest.raises(CallFailed):
        run_agent_call(ctx, "factions", {"mode": "revision"}, [], [], "revision")
    results = ctx.client.calls[1]["messages"][-1]["content"]
    assert [bool(r.get("is_error")) for r in results] == [True]
    assert "at most 3 distinct files" in results[0]["content"] and "Nothing was written" in results[0]["content"]
