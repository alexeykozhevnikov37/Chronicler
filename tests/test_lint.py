import shutil
from chronicler.lint import *
from chronicler.index import build_index
from chronicler.entity import load_entity, dump_entity
from chronicler.calendar import Period, WorldDate
from chronicler.config import Limits
from chronicler.textio import write_text, read_text

P = Period(WorldDate(100, 1, 1), WorldDate(110, 1, 1))

def setup(world, tmp_path):
    after = tmp_path / "after"; shutil.copytree(world, after); return after

def edit(after, path, **kw):
    e = load_entity(after / path, path)
    for k, v in kw.items(): setattr(e, k, v)
    write_text(after / path, dump_entity(e))

def run(world, after, changed, role="factions", mode="tick", own=()):
    return lint_call(role, mode, world, after, changed, build_index(world), Limits(), period=P, dossier_own=list(own))

def rules(errs): return {e.rule for e in errs}

def test_clean_call(world, tmp_path):
    after = setup(world, tmp_path)
    edit(after, "factions/karth.md", as_of="110-01-01", summary="Still a grain kingdom.")
    assert run(world, after, ["factions/karth.md"], own=["factions/karth.md"]) == []

def test_stale_dossier_file_and_future_date(world, tmp_path):
    after = setup(world, tmp_path)
    edit(after, "factions/karth.md", as_of="111-01-01")
    errs = run(world, after, ["factions/karth.md"], own=["factions/karth.md", "factions/velm.md"])
    assert {(e.path, e.rule) for e in errs} >= {("factions/velm.md", "as_of"), ("factions/karth.md", "date")}

def test_path_and_world_yaml(world, tmp_path):
    after = setup(world, tmp_path)
    write_text(after / "world.yaml", "name: Hacked\n"); write_text(after / "population" / "x.md", "x")
    assert rules(run(world, after, ["world.yaml", "population/x.md"])) == {"path"}

def test_broken_and_duplicate_and_link(world, tmp_path):
    after = setup(world, tmp_path)
    write_text(after / "factions" / "bad.md", "---\nid: [x\n---\n")
    shutil.copy(after / "factions" / "velm.md", after / "factions" / "karthia.md")
    edit(after, "factions/karthia.md", id="karthia", name="the grain kingdom", as_of="110-01-01",
         links=[{"to": "ghost", "rel": "ally", "since": "105-01-01"}])
    errs = run(world, after, ["factions/bad.md", "factions/karthia.md"])
    assert rules(errs) == {"parse", "duplicate", "link"}
    assert passing_files(["factions/bad.md", "factions/karthia.md", "factions/ok.md"], errs) == ["factions/ok.md"]

def test_deletion_and_mode_limit(world, tmp_path):
    after = setup(world, tmp_path); (after / "factions" / "velm.md").unlink()
    assert "deleted" in rules(run(world, after, ["factions/velm.md"]))
    after2 = setup(world, tmp_path / "2")
    names = [f"factions/n{i}.md" for i in range(4)]
    for i, n in enumerate(names):
        shutil.copy(after2 / "factions" / "velm.md", after2 / n); edit(after2, n, id=f"n{i}", name=f"N{i}", aliases=[])
    assert "mode_limit" in rules(run(world, after2, names, mode="revision"))

def test_explore_adds_description_only(world, tmp_path):
    after = setup(world, tmp_path)
    e = load_entity(after / "factions" / "karth.md", "factions/karth.md"); e.body += "\nThe court meets in a salt hall.\n"
    write_text(after / "factions" / "karth.md", dump_entity(e))
    assert run(world, after, ["factions/karth.md"], mode="explore") == []
    edit(after, "factions/karth.md", status="ended", fate="Gone.")
    assert "explore" in rules(run(world, after, ["factions/karth.md"], mode="explore"))

def test_continuity_canon_caps(world, tmp_path):
    after = setup(world, tmp_path)
    write_text(after / "canon" / "factions.md", "".join(f"- [f-{i}] (about: ) x (source: s)\n" for i in range(41)))
    assert rules(run(world, after, ["canon/factions.md"], role="continuity", mode="audit")) == {"canon_caps"}
    write_text(after / "factions" / "karth.md", read_text(after / "factions" / "karth.md") + "x")
    assert "path" in rules(run(world, after, ["factions/karth.md"], role="continuity", mode="audit"))

def test_tech_dropped_entry_and_absorb(world, tmp_path):
    after = setup(world, tmp_path)
    write_text(after / "technology" / "factions.yaml", "- {id: t-new, name: N, status: common, since: 1-01-01}\n")
    errs = run(world, after, ["technology/factions.yaml"])
    assert {(e.path, e.rule) for e in errs} == {("technology/factions.yaml", "tech")}
    write_text(after / "technology" / "factions.yaml",
               "- {id: t-new, name: N, status: common, since: 1-01-01, absorbs: [t-council]}\n")
    assert run(world, after, ["technology/factions.yaml"]) == []

def test_deleted_canon_and_unparseable_tech_and_explore_tech(world, tmp_path):
    after = setup(world, tmp_path)
    (after / "canon" / "factions.md").unlink()
    write_text(after / "technology" / "general.yaml", "- [oops\n")
    errs = run(world, after, ["canon/factions.md", "technology/general.yaml"], role="continuity", mode="audit")
    assert {(e.path, e.rule) for e in errs} == {("canon/factions.md", "parse"), ("technology/general.yaml", "parse")}
    after2 = setup(world, tmp_path / "2")
    write_text(after2 / "technology" / "factions.yaml", read_text(after2 / "technology" / "factions.yaml"))
    assert "explore" in rules(run(world, after2, ["technology/factions.yaml"], mode="explore"))


def test_malformed_structures_do_not_crash(world, tmp_path):
    after = setup(world, tmp_path)
    base = "---\nid: {i}\nname: {i}\ntype: t\nstatus: active\nregion: r\nsummary: s\nas_of: 110-01-01\n{extra}---\n"
    probes = {"p1": "links: 5\n", "p2": "ongoing: 5\n", "p3": "aliases: 5\n",
              "p4": "links: [{to: [a], rel: x, since: 100-01-01}]\n"}
    for i, extra in probes.items():
        write_text(after / "factions" / f"{i}.md", base.format(i=i, extra=extra))
    paths = [f"factions/{i}.md" for i in probes]
    errs = run(world, after, paths)
    assert {e.path for e in errs} == set(paths)
    assert rules(errs) <= {"parse", "link", "entity"}

def test_non_string_link_target_is_a_link_error(world, tmp_path):
    after = setup(world, tmp_path)
    edit(after, "factions/karth.md", links=[{"to": ["a"], "rel": "x", "since": "100-01-01"}], as_of="110-01-01")
    errs = run(world, after, ["factions/karth.md"])
    assert [e.rule for e in errs] == ["link"]

def test_unparseable_dossier_file_is_an_as_of_error(world, tmp_path):
    after = setup(world, tmp_path)
    write_text(after / "factions" / "velm.md", "garbage")
    errs = run(world, after, [], own=["factions/velm.md"])
    assert [(e.path, e.rule) for e in errs] == [("factions/velm.md", "as_of")]


def test_lint_world_clean_world_has_no_errors(world):
    assert lint_world(world, Limits()) == []


def test_lint_world_every_file_and_the_layout(world, tmp_path):
    w = tmp_path / "w"
    shutil.copytree(world, w)
    write_text(w / "notes" / "x.txt", "x")
    write_text(w / "factions" / "bad.md", "---\nid: [x\n---\n")
    shutil.copy(w / "factions" / "velm.md", w / "factions" / "karthia.md")
    edit(w, "factions/karthia.md", id="karthia", name="the grain kingdom",
         links=[{"to": "ghost", "rel": "ally", "since": "105-01-01"}])
    write_text(w / "canon" / "economy.md", "".join(f"- [e-{i}] (about: ) x (source: s)\n" for i in range(41)))
    write_text(w / "technology" / "economy.yaml", "- {id: t-x, name: X, status: odd, since: 1-01-01}\n")
    write_text(w / "population" / "bad-date.md", read_text(w / "factions" / "velm.md").replace("id: velm", "id: bad-date").replace("name: Velm", "name: Bad").replace(
        "as_of: 100-01-01", "as_of: tomorrow"))
    errs = lint_world(w, Limits())
    assert {(e.path, e.rule) for e in errs} >= {
        ("notes/x.txt", "path"), ("factions/bad.md", "parse"), ("factions/karthia.md", "duplicate"),
        ("factions/karthia.md", "link"), ("canon/economy.md", "canon_caps"),
        ("technology/economy.yaml", "tech"), ("population/bad-date.md", "entity")}
    assert not any(e.path in ("factions/velm.md", "conflicts/border-feud.md") for e in errs)


def test_lint_world_ignores_the_git_folder_of_a_root_world(world):
    write_text(world / ".git" / "config", "[core]\n")
    assert lint_world(world, Limits()) == []


def test_trait_errors_are_lint_errors(world, tmp_path):
    after = setup(world, tmp_path)
    edit(after, "factions/karth.md", as_of="110-01-01",
         traits=[{"what": "A custom.", "since": "90-01-01"}])
    errs = run(world, after, ["factions/karth.md"], own=["factions/karth.md"])
    assert any("trait 0 is missing 'because'" in e.message for e in errs)
