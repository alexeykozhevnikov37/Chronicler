import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import shutil  # noqa: E402

import pytest  # noqa: E402

from chronicler.gitops import Repo  # noqa: E402


@pytest.fixture
def many_worlds(settings, world):
    for i in range(7):
        wid = f"world-{i}"
        r = Repo.init(settings.worlds_home / wid, settings.worlds_home / ".agents" / wid)
        shutil.copytree(world, r.main / "worlds" / wid)
        r.commit_main("genesis")
        r.tag_prompt(1)
    return settings
