import shutil, subprocess, pytest
from chronicler.gitops import *
from chronicler.textio import write_text

W = ""

def test_call_cycle(repo):
    base = repo.start_call("T1-1-factions")
    assert base == repo.head()
    write_text(repo.agent / W / "factions" / "new.md", "x")
    (repo.agent / W / "factions" / "velm.md").unlink()
    assert repo.commit_call("factions call")
    assert sorted(repo.changed_files("T1-1-factions")) == [f"factions/new.md", f"factions/velm.md"]
    assert not (repo.main / W / "factions" / "new.md").exists()      # master untouched until merge
    sha = repo.merge_call("T1-1-factions", "[testia] T1 | Factions: x")
    repo.finish_call("T1-1-factions")
    assert sha == repo.head() and (repo.main / W / "factions" / "new.md").exists()
    assert not (repo.main / W / "factions" / "velm.md").exists() and repo.call_branches() == []

def test_partial_merge_and_moved_master(repo):
    repo.start_call("T1-2-economy")
    write_text(repo.agent / W / "economy" / "a.md", "a"); write_text(repo.agent / W / "economy" / "b.md", "b")
    repo.commit_call("eco")
    repo.merge_call("T1-2-economy", "s", only=[f"economy/a.md"])
    assert (repo.main / W / "economy" / "a.md").exists() and not (repo.main / W / "economy" / "b.md").exists()
    repo.finish_call("T1-2-economy")
    repo.start_call("T1-3-culture"); write_text(repo.agent / W / "culture" / "c.md", "c"); repo.commit_call("c")
    write_text(repo.main / W / "state.yaml", "date: 101-01-01\n"); repo.commit_main("moved")
    with pytest.raises(GitError):
        repo.merge_call("T1-3-culture", "s")

def test_start_call_cleans_leftovers(repo):
    repo.start_call("T1-1-factions"); write_text(repo.agent / W / "factions" / "junk.md", "x")
    repo.start_call("T1-1-factions")
    assert not (repo.agent / W / "factions" / "junk.md").exists()

def test_lock_reentrant(repo):
    other = Repo(repo.main, repo.agent)
    with repo.lock():
        with repo.lock():
            pass
        assert (repo.local_dir / "lock").exists()
        with pytest.raises(LockError):
            with other.lock():
                pass
    assert not (repo.local_dir / "lock").exists()
    with repo.lock(): pass

def test_no_remote_guard_and_push(tmp_path, world, git_env):
    r = Repo.init(tmp_path / "w", tmp_path / ".agents/w")
    shutil.copytree(world, r.main, dirs_exist_ok=True)
    r.commit_main("genesis"); r.tag_prompt(1); r.push_prompt(1); r.setup_agent_folder()
    assert not r.has_remote() and r.guard().ok
    r.fetch()
    assert r.show("P-0001", "world.yaml").startswith("name: Testia")
    assert r.show("P-0001", "nope.txt") is None
    assert r.tag_date("P-0001") == r.tag_date("P-0001")[:10] and len(r.tag_date("P-0001")) == 10
    r.tag_prompt(2)
    r.rewind()
    assert r.live_prompts() == [1]

def test_has_remote(repo):
    assert repo.has_remote()

def test_guard_abandons_unfinished_work(repo):
    assert repo.guard() == GuardResult(True, None, None)
    repo.start_call("T2-1-factions")
    write_text(repo.main / W / "state.yaml", "date: 105-01-01\n"); repo.commit_main("tick")
    write_text(repo.main / W / "inbox.yaml", "[]\n# dirty\n")
    g = repo.guard()
    assert g.ok and g.abandoned.startswith("abandoned/") and repo.call_branches() == []
    assert repo.head() == repo.head("P-0001")

def test_guard_blocks_on_foreign_commit(repo):
    write_text(repo.main / "note.txt", "hi")
    subprocess.run(["git", "add", "-A"], cwd=repo.main, check=True)
    subprocess.run(["git", "commit", "-m", "by hand"], cwd=repo.main, check=True)
    g = repo.guard()
    assert not g.ok and g.blocked and (repo.main / "note.txt").exists()

def test_prompts_and_rewind(repo):
    assert repo.live_prompts() == [1] and repo.next_prompt() == 2
    with pytest.raises(GitError):
        repo.rewind()                                   # Genesis cannot be rewound
    write_text(repo.main / W / "state.yaml", "date: 110-01-01\n"); repo.commit_main("tick")
    repo.tag_prompt(2); repo.push_prompt(2)
    r = repo.rewind()
    assert (r.number, r.back_to, r.commits) == (2, "P-0001", 1)
    assert repo.live_prompts() == [1] and repo.next_prompt() == 3 and repo.head() == repo.head("P-0001")
    assert repo.guard().ok                              # remote was force-pushed too


def _git_out(repo, *a):
    return subprocess.run(["git", *a], cwd=repo.main, check=True, capture_output=True, text=True).stdout.strip()

def test_unpushed_tag_and_special_tags_survive_guard(repo):
    write_text(repo.main / W / "state.yaml", "date: 110-01-01\n"); repo.commit_main("tick")
    repo.tag_prompt(2)                                   # not pushed
    repo.guard()  # blocked: master not pushed yet; tags must survive anyway
    assert repo.live_prompts() == [1, 2] and repo.next_prompt() == 3
    repo.push_prompt(2)
    write_text(repo.main / W / "state.yaml", "date: 120-01-01\n"); repo.commit_main("tick2")
    g = repo.guard()                                     # abandons tick2
    assert g.abandoned
    repo.rewind()
    repo.guard()
    tags = _git_out(repo, "tag", "--list").split()
    assert "rewound/P-0002" in tags and g.abandoned in tags and repo.next_prompt() == 3

def test_file_becomes_directory_and_only_with_deletion(repo):
    repo.start_call("c1")
    (repo.agent / W / "world_notes.md").unlink()
    write_text(repo.agent / W / "world_notes.md" / "y.md", "y")
    write_text(repo.agent / W / "other.md", "o")
    repo.commit_call("swap")
    assert repo.merge_call("c1", "s")
    assert (repo.main / W / "world_notes.md" / "y.md").exists()
    repo.finish_call("c1")
    repo.start_call("c2")
    (repo.agent / W / "factions" / "velm.md").unlink()
    write_text(repo.agent / W / "factions" / "z.md", "z")
    repo.commit_call("c2")
    repo.merge_call("c2", "s", only=[f"factions/velm.md"])
    assert not (repo.main / W / "factions" / "velm.md").exists()
    assert not (repo.main / W / "factions" / "z.md").exists()

def test_committer_identity_and_blocked_changes_nothing(repo):
    write_text(repo.main / "k.txt", "k"); repo.commit_main("c")
    assert _git_out(repo, "log", "-1", "--format=%ce") == "chronicler@local"
    assert _git_out(repo, "log", "-1", "--format=%ae") == "chronicler@local"
    subprocess.run(["git", "commit", "--allow-empty", "-m", "hand"], cwd=repo.main, check=True)
    head, tags = _git_out(repo, "rev-parse", "HEAD"), _git_out(repo, "tag", "--list")
    assert not repo.guard().ok
    assert _git_out(repo, "rev-parse", "HEAD") == head and _git_out(repo, "tag", "--list") == tags

def test_agent_folder_must_be_own_worktree(repo, tmp_path):
    from chronicler.gitops import Repo
    bad = Repo(repo.main, repo.main / "not-a-worktree")
    (repo.main / "not-a-worktree").mkdir()
    with pytest.raises(GitError):
        bad.start_call("x")


def test_commit_diff_and_restore_tree(repo):
    w = repo.main
    base = repo.head()
    (w / "factions").mkdir(exist_ok=True)
    (w / "factions/new.md").write_text("x\n", encoding="utf-8")
    sha = repo.commit_main("add new")
    assert "factions/new.md" in repo.commit_diff(sha, ["factions"])
    assert repo.commit_diff(sha, ["economy"]) == ""
    assert repo.commit_diff(sha, []) == ""
    head = repo.restore_tree(base, "", "reset")
    assert head is not None and not (w / "factions/new.md").exists()
    assert repo.commit_count(f"{base}..HEAD") == 2
    assert repo.is_clean()
    assert repo.restore_tree(base, "", "again") is None


def test_subjects_and_last_subject(repo):
    write_text(repo.main / "a.txt", "a"); sha = repo.commit_main("first new")
    write_text(repo.main / "b.txt", "b"); repo.commit_main("second new")
    assert repo.last_subject() == "second new"
    assert repo.subjects()[:2] == ["second new", "first new"]
    assert repo.subjects(f"{sha}..HEAD") == ["second new"]
    assert repo.subjects("HEAD..HEAD") == []


def test_is_clean_main_and_agent(repo):
    repo.start_call("T1-1-factions")
    assert repo.is_clean() and repo.is_clean(agent=True)
    write_text(repo.main / "dirty.txt", "x")
    assert not repo.is_clean() and repo.is_clean(agent=True)
    write_text(repo.agent / "dirty2.txt", "y")
    assert not repo.is_clean(agent=True)


def test_commit_count(repo):
    base = repo.head()
    write_text(repo.main / "a.txt", "a"); repo.commit_main("one")
    write_text(repo.main / "b.txt", "b"); repo.commit_main("two")
    assert repo.commit_count(f"{base}..HEAD") == 2
    assert repo.commit_count("HEAD..HEAD") == 0


def test_history_text_contains_subjects_and_patches(repo):
    write_text(repo.main / "hist.txt", "unique-patch-line"); repo.commit_main("history subject")
    text = repo.history_text()
    assert "history subject" in text and "unique-patch-line" in text


def _recorded_git(monkeypatch, platform):
    import subprocess
    import sys
    from chronicler import gitops
    seen = {}

    def fake_run(cmd, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(gitops.subprocess, "run", fake_run)
    monkeypatch.setattr(gitops.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    monkeypatch.setattr(sys, "platform", platform)
    gitops._git(".", "status")
    return seen


def test_git_runs_without_a_console_window_on_windows(monkeypatch):
    assert _recorded_git(monkeypatch, "win32")["creationflags"] == 0x08000000


def test_git_has_no_creationflags_elsewhere(monkeypatch):
    assert "creationflags" not in _recorded_git(monkeypatch, "linux")
