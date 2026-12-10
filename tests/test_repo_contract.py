"""The same checks run against FakeRepo and real git, so the fake cannot drift from gitops.Repo."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

import pytest

from chronicler.gitops import GitError, Repo
from chronicler.textio import write_text
from tests.repo_builders import build_genesis_repo


@pytest.fixture(params=["fake", pytest.param("real", marks=pytest.mark.git)])
def any_cls(request, git_env):
    if request.param == "fake":
        from tests.fake_repo import FakeRepo
        return FakeRepo
    return Repo


@pytest.fixture
def any_repo(any_cls, world, tmp_path):
    return build_genesis_repo(any_cls, world, tmp_path)


def test_commit_main_returns_none_when_clean(any_repo):
    assert any_repo.commit_main("again") is None
    assert any_repo.subjects("P-0001..HEAD") == []


def test_tag_prompt_twice_raises_git_error(any_repo):
    with pytest.raises(GitError):
        any_repo.tag_prompt(1)


def test_subjects_of_one_ref_lists_all_ancestors(any_repo):
    write_text(any_repo.main / "a.txt", "a")
    any_repo.commit_main("second")
    assert any_repo.subjects("HEAD") == ["second", "genesis"]
    assert any_repo.subjects() == ["second", "genesis"]
    assert any_repo.commit_count("HEAD") == 2


def test_subjects_and_last_subject(any_repo):
    write_text(any_repo.main / "a.txt", "a")
    sha = any_repo.commit_main("first new")
    write_text(any_repo.main / "b.txt", "b")
    any_repo.commit_main("second new")
    assert any_repo.last_subject() == "second new"
    assert any_repo.subjects()[:2] == ["second new", "first new"]
    assert any_repo.subjects(f"{sha}..HEAD") == ["second new"]
    assert any_repo.subjects("HEAD..HEAD") == []


def test_commit_count(any_repo):
    base = any_repo.head()
    write_text(any_repo.main / "a.txt", "a")
    any_repo.commit_main("one")
    write_text(any_repo.main / "b.txt", "b")
    any_repo.commit_main("two")
    assert any_repo.commit_count(f"{base}..HEAD") == 2
    assert any_repo.commit_count("HEAD..HEAD") == 0


def test_is_clean_main(any_repo):
    assert any_repo.is_clean() and any_repo.is_clean(agent=True)
    assert (any_repo.agent / "world.yaml").exists()
    write_text(any_repo.main / "dirty.txt", "x")
    assert not any_repo.is_clean() and any_repo.is_clean(agent=True)
    any_repo.commit_main("now clean")
    assert any_repo.is_clean()


def test_history_text_contains_subjects_bodies_and_patches(any_repo):
    write_text(any_repo.main / "inbox.yaml", "[]\n# unique-patch-line\n")
    any_repo.commit_main("history subject\n\nbody-text-here")
    text = any_repo.history_text()
    assert "history subject" in text and "body-text-here" in text and "unique-patch-line" in text


def test_reset_main_removes_untracked_and_restores_deleted(any_repo):
    (any_repo.main / "world.yaml").unlink()
    write_text(any_repo.main / "junk" / "x.txt", "x")
    write_text(any_repo.main / "canon" / "extra.md", "e")
    any_repo.reset_main("HEAD")
    assert (any_repo.main / "world.yaml").exists()
    assert not (any_repo.main / "junk").exists()
    assert not (any_repo.main / "canon" / "extra.md").exists()
    assert any_repo.is_clean()


@pytest.mark.parametrize("under", ["canon", "."])
def test_restore_tree_replaces_subtree_and_commits(any_repo, under):
    w = any_repo.main
    base = any_repo.head()
    write_text(w / "canon" / "new.md", "x\n")
    sha = any_repo.commit_main("add new")
    assert "canon/new.md" in any_repo.commit_diff(sha, ["canon"])
    assert any_repo.commit_diff(sha, ["technology"]) == ""
    assert any_repo.commit_diff(sha, []) == ""
    head = any_repo.restore_tree(base, under, "reset")
    assert head is not None and not (w / "canon" / "new.md").exists()
    assert (w / "canon" / "general.md").exists()
    assert any_repo.commit_count(f"{base}..HEAD") == 2
    assert any_repo.is_clean()
    assert any_repo.restore_tree(base, under, "again") is None


def test_commit_diff_of_first_commit_raises_git_error(any_repo):
    with pytest.raises(GitError):
        any_repo.commit_diff(any_repo.head("P-0001"), ["world.yaml"])


def test_restore_tree_missing_path_raises_git_error(any_repo):
    with pytest.raises(GitError):
        any_repo.restore_tree("P-0001", "no-such-folder", "x")


def test_show_and_tag_date(any_repo):
    assert any_repo.show("P-0001", "world.yaml").startswith("name: Testia")
    assert any_repo.show("P-0001", "nope.txt") is None
    assert re.fullmatch(r"\d+-\d\d-\d\d", any_repo.tag_date("P-0001"))


def test_unicode_and_space_paths_commit_and_diff(any_repo):
    path = "Карта мира/Северный берег.md"
    write_text(any_repo.main / path, "берег\n")
    sha = any_repo.commit_main("unicode")
    assert path in any_repo.commit_diff(sha, [path])


def test_second_instance_sees_the_same_history(any_repo):
    other = type(any_repo)(any_repo.main, any_repo.agent)
    assert other.head() == any_repo.head()
    assert other.live_prompts() == any_repo.live_prompts()
    assert other.subjects("P-0001..HEAD") == any_repo.subjects("P-0001..HEAD")


def test_short_sha_prefixes_differ_across_commits(any_repo):
    heads = []
    for i in range(10):
        write_text(any_repo.main / f"f{i}.txt", str(i))
        any_repo.commit_main(f"c{i}")
        heads.append(any_repo.head()[:8])
    assert len(set(heads)) == 10


def test_head_accepts_every_ref_form_the_app_uses(any_repo):
    head = any_repo.head()
    assert len(head) == 40
    assert any_repo.head("HEAD") == head
    assert any_repo.head("master") == head
    assert any_repo.head("P-0001") == head
    assert any_repo.head(head[:8]) == head
    assert any_repo.head("origin/master") == head


def test_unknown_ref_raises_git_error(any_repo):
    with pytest.raises(GitError):
        any_repo.head("no-such-ref")


def test_tag_date_is_local_date_of_commit(any_repo):
    now = datetime.now().astimezone()
    allowed = {now.strftime("%Y-%m-%d"), (now - timedelta(days=1)).strftime("%Y-%m-%d")}
    assert any_repo.tag_date("P-0001") in allowed
