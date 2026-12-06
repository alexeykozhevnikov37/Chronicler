import pytest
from chronicler.config import Limits
from chronicler.entity import *

GOOD = """---
id: karth
name: Karth
aliases: [The Grain Kingdom]
type: state
status: active
region: lowlands
summary: A grain kingdom.
links:
  - {to: karth-city, rel: capital, since: 90-01-01}
refs: []
ongoing: []
as_of: 100-01-01
---
Body text.

## Recent
- Founded. evt-T1-fac-1
"""

def test_roundtrip():
    e = parse_entity(GOOD, "factions/karth.md")
    assert e.id == "karth" and e.links[0]["to"] == "karth-city" and "## Recent" in e.body
    assert parse_entity(dump_entity(e), "factions/karth.md") == e
    assert validate_entity(e, "factions/karth.md", Limits()) == []

def test_bom_and_crlf(tmp_path):
    f = tmp_path / "karth.md"
    f.write_bytes(b"\xef\xbb\xbf" + GOOD.replace("\n", "\r\n").encode())
    assert load_entity(f, "factions/karth.md") == parse_entity(GOOD, "factions/karth.md")

def test_broken_frontmatter_is_an_error_not_a_crash():
    with pytest.raises(EntityError) as x:
        parse_entity("---\nid: [unclosed\n---\nbody", "factions/bad.md")
    assert x.value.path == "factions/bad.md"
    with pytest.raises(EntityError):
        parse_entity("no frontmatter", "factions/bad.md")

def test_validation_messages():
    e = parse_entity(GOOD, "factions/karth.md")
    e.summary = "x" * 201; e.as_of = "Y100, Summer"; e.status = "ended"; e.ongoing = [{"what": "war", "since": "99-01-01"}]
    msgs = " | ".join(validate_entity(e, "factions/other.md", Limits()))
    for part in ("summary", "as_of", "id", "ongoing", "fate"):
        assert part in msgs

def test_extra_and_fate_roundtrip_and_key_order():
    text = GOOD.replace("as_of: 100-01-01\n", "as_of: 100-01-01\nfate: Fell.\nmood: grim\n")
    e = parse_entity(text, "factions/karth.md")
    assert e.fate == "Fell." and e.extra == {"mood": "grim"}
    out = dump_entity(e)
    assert out.index("as_of:") < out.index("fate:") < out.index("mood:")
    assert parse_entity(out, "factions/karth.md") == e
    assert "fate" not in dump_entity(parse_entity(GOOD, "factions/karth.md"))

def test_non_mapping_frontmatter_is_an_error():
    with pytest.raises(EntityError):
        parse_entity("---\n- a\n- b\n---\nbody", "factions/bad.md")

def test_missing_fields_status_links_and_body_words():
    e = parse_entity(GOOD, "factions/karth.md")
    e.status = "dead"; e.region = ""; e.links = [{"to": "x"}]; e.body = "w " * 451
    msgs = " | ".join(validate_entity(e, "factions/karth.md", Limits()))
    for part in ("status", "region", "link", "body"):
        assert part in msgs


@pytest.mark.parametrize("field", ["aliases", "links", "refs", "ongoing"])
def test_non_list_collection_field_is_an_error(field):
    with pytest.raises(EntityError, match=field):
        parse_entity(f"---\nid: a\nname: A\n{field}: 5\n---\n", "factions/a.md")
