from chronicler.dossier import *
from chronicler.index import build_index
from chronicler.calendar import Calendar, WorldDate
from chronicler.config import Limits
from chronicler.textio import write_text

CAL = Calendar([(f"M{i:02d}", 30) for i in range(1, 13)], [])

def many(world, n):
    for i in range(n):
        write_text(world / "factions" / f"f{i:02d}.md",
                   f"---\nid: f{i:02d}\nname: F{i}\ntype: state\nstatus: active\nregion: north\n"
                   f"summary: s\nlinks: []\nrefs: []\nongoing: []\nas_of: {50 + i}-01-01\n---\nb\n")

def build(world, role="factions", **kw):
    args = dict(seeds=[], regions=[], recently_changed=[], upstream=[], last_reads=[]); args.update(kw)
    return build_dossier(role, build_index(world), CAL, WorldDate(100, 1, 1), Limits(), **args)

def test_small_domain_gets_everything(world):
    d = build(world)
    assert {i.id for i in d.own} == {"karth", "velm"}

def test_order_cap_and_reserved_slots(world):
    many(world, 40)
    d = build(world, seeds=["karth"], regions=["north"])
    ids = [i.id for i in d.own]
    assert len(ids) == 25 and ids[0] == "karth" and d.own[0].reason == "seed"
    assert ids[1:21] == [f"f{i:02d}" for i in range(20)]            # region rule, oldest first
    assert [i.id for i in d.own[21:]] == ["f20", "f21", "f22", "f23"]  # four reserved slots, oldest not yet chosen
    assert d.own[21].reason.startswith("oldest: last current")

def test_dossier_fills_25_with_4_reserved_oldest(world):
    many(world, 40)
    for i in range(40):
        p = world / "factions" / f"f{i:02d}.md"
        p.write_text(p.read_text(encoding="utf-8").replace("ongoing: []", "ongoing: [{what: x, since: 50-01-01}]"), encoding="utf-8")
    d = build(world)
    assert len(d.own) == 25
    assert all(i.reason == "ongoing" for i in d.own[:21])
    assert all(i.reason.startswith("oldest:") for i in d.own[21:])

def test_ongoing_and_links(world):
    d = build(world, role="conflict")
    assert d.own[0].id == "border-feud" and d.own[0].reason == "ongoing"
    d = build(world, role="population", seeds=["karth"])
    assert d.own[0].reason == "linked to karth"

def test_foreign(world):
    d = build(world, seeds=["karth-city"], last_reads=["conflicts/border-feud.md", "factions/velm.md"])
    assert d.foreign_paths == ["conflicts/border-feud.md", "population/karth-city.md"]
    assert {s["id"] for s in d.foreign_summaries} == {"karth-city"}
    assert d.own[0].id == "velm" and d.own[0].reason == "read last call"

def test_upstream_selection():
    ev = [{"id": f"e{i}", "importance": imp, "affects": aff} for i, (imp, aff) in enumerate(
        [(2, ["x"]), (5, ["y"]), (1, ["karth"]), (3, ["velm"]), (2, ["z"])])]
    out = select_upstream_events(ev, seeds=["karth"], dossier_ids=["velm"], limits=Limits())
    assert [e["id"] for e in out] == ["e1", "e2", "e3"]
    big = [{"id": f"b{i}", "importance": 5, "affects": []} for i in range(20)]
    assert len(select_upstream_events(big, [], [], Limits())) == 12
