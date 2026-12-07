from chronicler.brief import about_status, build_continuity_brief
from chronicler.calendar import WorldDate
from chronicler.call import run_agent_call
from chronicler.config import Limits
from chronicler.inbox import Inbox
from chronicler.index import Tombstone, build_index
from chronicler.packet import build_packet, call_summary, changed_domains, mechanical_findings
from chronicler.textio import dump_yaml, load_yaml
from tests.fakes import FakeClient, quiet_with, scripted_agent
from tests.test_call import ctx  # noqa: F401


def test_findings(world):
    g = world / "canon/general.md"
    g.write_text(g.read_text(encoding="utf-8").replace(
        "## Decrees\n", "## Decrees\n- [d-2] (about: karth) A fair each spring. (source: D-2) [until: 101-01-01]\n"
        "- [d-3] (about: ghost) Ghost law. (source: D-3)\n- [p-1] (about: karth) Pinned. (source: pin-T1)\n"),
        encoding="utf-8")
    ix = build_index(world)
    ix.tombstones["old-king"] = Tombstone("old-king", "Old King", [], "person", "factions", "lowlands",
                                          "died", "a king", "99-01-01", "_archive/factions/old-king.md")
    (world / "factions/karth.md").write_text((world / "factions/karth.md").read_text(encoding="utf-8")
                                             + "Heir of old-king.\n", encoding="utf-8")
    ib = Inbox()
    ib.add(1, "conflict", "factions", "effect", [], "100-01-01", "x", False, "t")
    ib.add(3, "continuity", "economy", "violation", [], "100-01-01", "x", False, "t")
    f = mechanical_findings(world, ix, ib, 4, WorldDate(110, 1, 1), Limits(), ["factions/karth.md"])
    assert f["expired"] == ["d-2"] and f["orphaned"] == ["d-3"] and f["pinned"] == ["p-1"]
    assert f["tombstone_mentions"] == [{"path": "factions/karth.md", "id": "old-king"}]
    assert [o["id"] for o in f["overdue"]] == ["req-T1-1"] and f["carried"] == ["req-T3-1"]


def test_packet_groups_calls(ctx):  # noqa: F811
    ctx.client = FakeClient(scripted_agent({"factions": quiet_with(
        events=[{"id": "evt-T1-fac-1", "date": "105-01-01", "summary": "A new council.", "caused_by": [],
                 "affects": ["karth"], "importance": 3}], log="[contradiction] the river was dry\nfine")}))
    rec = run_agent_call(ctx, "factions", {"mode": "tick", "mandatory": [{"id": "D-1"}]},
                         ["factions/karth.md"], [])
    s = load_yaml(dump_yaml(call_summary(rec)))
    p = build_packet(repo=ctx.repo, cfg=ctx.cfg, world=ctx.cfg.repo / ctx.cfg.world_rel, pass_id="T1",
                     period={"from": "100-01-02", "to": "110-01-01"}, calls=[s], inbox=ctx.inbox,
                     index=ctx.index, tick=1, today=WorldDate(110, 1, 1))
    assert list(p) == ["pass", "period", "calls", "pending", "index", "findings"]
    c = p["calls"][0]
    assert c["mandatory"] == ["D-1"] and c["tagged_log"] == ["[contradiction] the river was dry"]
    assert "factions/karth.md" in c["diff"]
    assert {r["id"] for r in p["index"]["records"]} == {"karth", "karth-city"}
    assert changed_domains([s]) == ["factions"] and s["commit"] == rec.commit


def test_continuity_briefs(world):
    ix = build_index(world)
    b = build_continuity_brief("preflight", world_notes="", text="Velm falls.", kind="instant",
                               about=about_status(ix, ["velm", "nowhere"]), date="110-01-01")
    assert list(b) == ["mode", "text", "kind", "about", "date", "world_notes"]
    assert b["about"] == [{"id": "velm", "status": "active"}, {"id": "nowhere", "status": "unknown"}]
    assert build_continuity_brief("audit", world_notes="n", packet={"pass": "T1"}) == \
        {"mode": "audit", "pass": "T1", "world_notes": "n"}
