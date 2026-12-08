import os
import pytest
from chronicler.tools import *
from chronicler.config import Limits

def box(world, role="factions", mode="tick", own=("factions/karth.md",)):
    return ToolBox(role, world, minimal_set(role, list(own), []), mode, Limits())

def test_minimal_set(world):
    m = minimal_set("factions", ["factions/karth.md"], ["population/karth-city.md"])
    assert m[:3] == ["world.yaml", "canon/general.md", "canon/factions.md"]
    assert "technology/conflicts.yaml" in m and m[-2:] == ["factions/karth.md", "population/karth-city.md"]
    assert minimal_set("continuity", [], [], ["factions"]) == [
        "world.yaml", "canon/general.md", "technology/general.yaml", "canon/factions.md", "technology/factions.yaml"]

def test_reads_are_logged_once_beyond_minimal(world):
    b = box(world)
    files = b.read_necessary_files()
    assert "Karth" in files["factions/karth.md"] and files["technology/culture.yaml"] == ""
    b.read_file("factions/karth.md")
    assert b.read_log == []
    b.read_file("factions/velm.md"); b.read_file("population/karth-city.md"); b.read_file("factions\\velm.md")
    assert b.read_log == [ReadEntry("factions/velm.md", "own"), ReadEntry("population/karth-city.md", "foreign")]

def test_refusals(world):
    b = box(world)
    for bad in ("../../outside.txt", "C:\\Windows\\win.ini", "/etc/passwd", "state.yaml", "factions/missing.md"):
        with pytest.raises(ToolError):
            b.read_file(bad)
    for bad in ("population/karth-city.md", "world.yaml", "../x.md", "canon/factions.md"):
        with pytest.raises(ToolError):
            b.write_file(bad, "x")
    assert b.written == [] and b.read_log == []

def test_agent_sees_its_own_writes(world):
    b = box(world)
    b.write_file("factions/new-state.md", "hello")
    assert b.read_file("factions/new-state.md") == "hello" and b.written == ["factions/new-state.md"]

def test_write_limits(world):
    b = box(world, mode="revision")
    for n in ("a", "b", "c"):
        b.write_file(f"factions/{n}.md", "x")
    b.write_file("factions/a.md", "again")
    with pytest.raises(ToolError, match="3"):
        b.write_file("factions/d.md", "x")
    with pytest.raises(ToolError):
        box(world, role="continuity", mode="preflight").write_file("canon/general.md", "x")

def test_schemas():
    assert [t["name"] for t in TOOL_SCHEMAS] == ["read_necessary_files", "read_file", "write_file"]
    assert TOOL_SCHEMAS[2]["input_schema"]["required"] == ["path", "content"]
    assert all(t["strict"] is True and t["input_schema"]["additionalProperties"] is False
               for t in TOOL_SCHEMAS)


def test_windows_names_and_nothing_written(world):
    b = box(world, mode="revision")
    for bad in ("factions/CON.md", "factions/NUL.md", "factions/aux.md", "factions/k*.md"):
        with pytest.raises(ToolError):
            b.write_file(bad, "x")
        with pytest.raises(ToolError):
            b.read_file(bad)
    assert b.written == [] and "CON.md" not in os.listdir(world / "factions")
    before = (world / "population" / "karth-city.md").read_bytes()
    with pytest.raises(ToolError):
        b.write_file("population/karth-city.md", "x")
    assert b.written == [] and (world / "population" / "karth-city.md").read_bytes() == before
    with pytest.raises(ToolError):
        b.write_file("population/brand-new.md", "x")
    assert not (world / "population" / "brand-new.md").exists()


def test_os_errors_wrapped(world):
    b = box(world, mode="revision")
    (world / "factions" / "dir.md").mkdir()
    (world / "factions" / "bad.md").write_bytes(b"\xff\xfe\x00\xff")
    for path in ("factions/dir.md", "factions/bad.md"):
        with pytest.raises(ToolError):
            b.read_file(path)
    with pytest.raises(ToolError):
        b.write_file("factions/dir.md", "x")
    assert b.written == []


def test_read_necessary_skips_bad_minimal_paths(world):
    b = ToolBox("factions", world, ["../x", "factions/CON.md", "factions/karth.md"], "tick", Limits())
    files = b.read_necessary_files()
    assert files["../x"] == "" and files["factions/CON.md"] == "" and "Karth" in files["factions/karth.md"]


def test_begin_revision_resets_cap_only(world):
    b = ToolBox("factions", world, [], "tick", Limits())
    for n in range(4):
        b.write_file(f"factions/x{n}.md", "x\n")
    b.begin_revision()
    for n in range(3):
        b.write_file(f"factions/y{n}.md", "y\n")
    with pytest.raises(ToolError):
        b.write_file("factions/y3.md", "y\n")
    assert len(b.written) == 7


def test_render_minimal():
    assert render_minimal({"a.md": "x", "b.md": ""}) == "=== a.md ===\nx\n=== b.md ===\n(empty)\n"


def test_agent_session_offers_read_necessary_files_and_the_chronicler_does_not():
    from chronicler.config import Limits
    from chronicler.runner import AgentSession, ChronSession
    from chronicler.tools import RecallTools
    agent = AgentSession(None, "m", "S", None, Limits())
    assert "read_necessary_files" in [t["name"] for t in agent._tool_schemas()]
    chron = ChronSession(None, "m", "S", Limits(), tools=RecallTools.__new__(RecallTools))
    assert "read_necessary_files" not in [t["name"] for t in chron._tool_schemas()]
