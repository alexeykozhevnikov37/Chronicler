import shutil
from pathlib import Path

import pytest

from chronicler.config import Settings
from chronicler.gitops import Repo
from chronicler.worlds import GENESIS_MARKER, WorldEntry, clean_unfinished, list_worlds, world_id


@pytest.mark.parametrize("name,id", [("Valdoria", "valdoria"), ("The Grey  Isles!", "the-grey-isles"),
                                     ("Ведьмак 3", "ведьмак-3")])
def test_world_id(name, id):
    assert world_id(name) == id


def test_world_id_needs_letters():
    with pytest.raises(ValueError, match="needs a letter or digit"):
        world_id("???")


def test_list_and_clean(tmp_path, world, git_env):
    s = Settings(worlds_home=tmp_path)
    done = Repo.init(tmp_path / "testia", tmp_path / ".agents/testia")
    shutil.copytree(world, done.main, dirs_exist_ok=True)
    done.commit_main("genesis"); done.tag_prompt(1)
    half = Repo.init(tmp_path / "half", tmp_path / ".agents/half")
    (half.local_dir / GENESIS_MARKER).write_text("", encoding="utf-8")
    (tmp_path / "notes").mkdir()
    (tmp_path / ".agents/half").mkdir(parents=True, exist_ok=True)
    got = list_worlds(s)
    assert [(w.id, w.name, w.date) for w in got] == [("testia", "Testia", "100-01-01")]
    assert isinstance(got[0], WorldEntry) and len(got[0].changed) == 10
    assert clean_unfinished(s) == ["half"] and not (tmp_path / "half").exists()
    assert not (tmp_path / ".agents/half").exists()
    assert (tmp_path / "notes").exists() and (tmp_path / "testia").exists()


def test_list_worlds_missing_home(tmp_path):
    assert list_worlds(Settings(worlds_home=tmp_path / "none")) == []
    assert clean_unfinished(Settings(worlds_home=tmp_path / "none")) == []
