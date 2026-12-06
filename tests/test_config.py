import pytest


def test_limits_defaults():
    from chronicler.config import Limits
    l = Limits()
    assert (l.tick_years, l.war_tick_years, l.dossier_own, l.max_turns) == (20, 5, 12, 50)


def test_load_config_overrides_and_rejects_unknown(tmp_path):
    from chronicler.config import load_config
    p = tmp_path / "c.toml"
    p.write_text('[app]\nrepo="r"\nagent="a"\nworld="testia"\n[limits]\ntick_years=10\n')
    c = load_config(p)
    assert c.limits.tick_years == 10 and c.branch == "master" and c.world_rel == "worlds/testia"
    p.write_text('[app]\nrepo="r"\nagent="a"\nworld="t"\n[limits]\nbogus=1\n')
    with pytest.raises(ValueError, match="bogus"):
        load_config(p)


def test_roles_tables():
    from chronicler import roles
    assert roles.ROLES[0] == "environment" and roles.ROLES[-1] == "continuity"
    assert roles.FOLDER["conflict"] == "conflicts" and roles.TECH_FILE["environment"] is None
    assert roles.TECH_READ["arcana"] == ("general", "arcana")
    assert roles.owner_of("conflicts/border-feud.md") == "conflict"
    assert roles.owner_of("canon/general.md") is None


def test_textio_yaml_keeps_dates_as_strings():
    from chronicler.textio import dump_yaml, load_yaml
    assert load_yaml("d: 1000-01-01\n") == {"d": "1000-01-01"}
    assert load_yaml(dump_yaml({"b": 1, "a": "é"})) == {"b": 1, "a": "é"}


def test_world_fixture(world):
    assert (world / "factions" / "karth.md").exists()
