# Fast Git Tests Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the default test run independent of real git, so tests that only need git as plumbing run in the time of tests that do not use git at all, while real git stays verified by a small contract suite.

**Architecture:** `FakeRepo` (in `tests/fake_repo.py`) subclasses `chronicler.gitops.Repo` and replaces every method that runs git with an in-memory model. The model of one repository is kept in a module registry keyed by `main.resolve()`, so every `FakeRepo` built on the same folder sees the same history (as real git does through the disk). One contract suite runs the same scenarios against `FakeRepo` and the real `Repo`; the real-git half is marked `git`. A fixture `repo_cls` returns `FakeRepo` by default and `Repo` for `git`-marked tests or with `--real-git`; every place that builds a `Repo` (application modules and tests) goes through it.

**Tech Stack:** Python, pytest (fixtures, markers, `monkeypatch`, `pytest_collection_modifyitems`), PySide6 offscreen for UI tests.

**Spec:** `docs/specs/chronicler-v10.md` §6, §10.1, §10.2, §10.7 (what `gitops.py` must do). No spec behavior changes: this plan changes tests and adds read-only query methods to `Repo`.

## Global Constraints

- Only `chronicler/gitops.py` runs git in application code. `FakeRepo` runs no git. Tests may use `subprocess` for git only inside `git`-marked tests and the real-backend builder.
- After Task 2, `tests/` contains no call of `._m(` or `._a(` outside `tests/test_repo_contract.py`, `tests/fake_repo.py` and `git`-marked tests (between Task 1 and Task 2 a leftover is allowed only on a line marked `# git-only`).
- Every numeric limit lives in `chronicler/config.py` (`Limits`). No literal caps elsewhere.
- Dates are `Y-MM-DD`. World paths are POSIX-style and relative to the world folder.
- Text files are UTF-8, use `\n` and end with a newline.
- Run tests with `python -m pytest tests -q`; run only focused tests while working (the full real-git suite takes more than 15 minutes). UI tests run offscreen.
- Edit code only with Serena tools. Markdown is read with Read and edited with Edit.
- Application behavior must not change. After each task the focused tests named in it pass.

## Review Focus

Failure modes where the fake could pass while real git would not (each is pinned by a contract test in Tasks 2-4):

1. `reset_main` deletes untracked files and restores deleted ones, as `reset --hard` plus `clean -fd` does.
2. `merge_call` raises `GitError` when the branch moved since `start_call`, and leaves main clean afterwards.
3. A file replaced by a directory of the same name (and the reverse) merges correctly, with deletions applied first.
4. Paths with spaces and non-ASCII characters come back unquoted from `changed_files`.
5. A commit with no changes returns `None` and creates no commit; `guard` with a foreign commit blocks without changing anything.
6. A second `Repo` object on the same folder sees the same commits, tags and call branches (the application builds new `Repo` objects in `session.py`, `worlds.py` and `genesis.py`).

## File Structure

- `chronicler/gitops.py`: add `Repo.subjects`, `last_subject`, `is_clean`, `commit_count`, `history_text` (Task 1).
- `tests/fake_repo.py` (new): `FakeRepo`, the registry, the tamper helpers (Tasks 2-4).
- `tests/repo_builders.py` (new): `build_genesis_repo(repo_cls, world, tmp_path) -> Repo`, the single place that creates the bare remote, clone, genesis commit, tag `P-0001`, push and agent folder, for either backend (Task 2).
- `tests/test_repo_contract.py` (new): scenarios run against both backends (Tasks 2-4).
- `tests/test_gitops.py`: keeps only tests that need real git by nature (Task 4).
- `tests/conftest.py`, `tests/ui/conftest.py`: `repo_cls`, `repo`, `--real-git`, `git` marker handling, the backend patch (Task 5).
- `pyproject.toml`, section `[tool.pytest.ini_options]` (already has `testpaths`): register marker `git`.
- `CLAUDE.md` and the Serena memory `suggested_commands` (Task 6).

---

### Task 1: Public queries; no raw git in tests

**Files:**
- Modify: `chronicler/gitops.py` (class `Repo`)
- Modify every test that calls `_m(` or `_a(`. Find them with Serena `fs.search_for_pattern(r"\._[ma]\(", relative_path="tests")`. Known sites: `test_step.py` (lines 25, 62, 79, 107), `test_decree.py:24`, `test_call.py` (48, 49, 85, 258), `test_continuity_call.py:17`, `test_inquiry.py:166`, `test_tick.py:66`, `test_world_root.py:36`, `test_session.py:68`, `test_genesis.py:193`.
- Test: `tests/test_gitops.py`

**Interfaces:**
- Produces on `Repo` (all read-only):
  - `subjects(self, rev_range: str) -> list[str]`: `git log --format=%s <rev_range>`, newest first.
  - `last_subject(self) -> str`: subject of `HEAD`, stripped.
  - `is_clean(self, agent: bool = False) -> bool`: no pending changes in the main folder, or in the agent folder when `agent=True` (replaces `status --porcelain`).
  - `commit_count(self, rev_range: str) -> int`: `rev-list --count`.
  - `history_text(self) -> str`: subjects and bodies of all commits on all refs, with patches (replaces `log -p --format=%s%n%b --all` in `test_session.py:68`).

- [ ] **Step 1: Write the failing tests** in `tests/test_gitops.py` using the existing `repo` fixture: `test_subjects_and_last_subject`, `test_is_clean_main_and_agent`, `test_commit_count`, `test_history_text_contains_subjects_and_patches`.
- [ ] **Step 2: Run** `python -m pytest tests/test_gitops.py -q -k "subjects or is_clean or commit_count or history_text"`. Expected: FAIL, `AttributeError`.
- [ ] **Step 3: Implement** the five methods on top of `_m` and `_a`.
- [ ] **Step 4: Replace** every raw call listed above with the matching method, keeping the assertions identical. A call that checks something none of the five methods expresses stays and its test gets `@pytest.mark.git` (the marker is registered in Task 2; until then mark such a line with a comment `# git-only`).
- [ ] **Step 5: Run the guard search** `fs.search_for_pattern(r"\._[ma]\(|_git_out\(|subprocess", relative_path="tests")`. Expected: matches only in `tests/test_gitops.py` (including its helper `_git_out`, used by `test_unpushed_tag_and_special_tags_survive_guard` and `test_committer_identity_and_blocked_changes_nothing`), in the builders and fixtures that Tasks 2-5 replace, and in lines marked `# git-only`.
- [ ] **Step 6: Run** `python -m pytest tests/test_gitops.py tests/test_genesis.py tests/test_world_root.py tests/test_continuity_call.py -q`. Expected: PASS.
- [ ] **Step 7: Commit** `refactor: Repo query methods replace raw git calls in tests`.

---

### Task 2: FakeRepo core, shared builder and contract suite (commits, tags, tree)

**Files:**
- Create: `tests/fake_repo.py`, `tests/repo_builders.py`, `tests/test_repo_contract.py`

**Interfaces:**
- Produces `class FakeRepo(Repo)`.
  - Rule: a `Repo` method that calls `_m`, `_a`, `_git` or `_commit_all` is overridden; only methods that are pure Python are inherited. Inherited: `__init__`, `lock`, `local_dir`, `live_prompts`, `next_prompt` (these use `_tags`, which is overridden). Overridden, besides the lists below: `tag_prompt` (it runs `git tag`). `_diff` and `_commit_all` are never reached from an overridden method; do not call them. `_dirty` is overridden (Task 4). `_prefix` and `_call_ref` are pure and may be called.
  - Classmethod `FakeRepo.init(main: Path, agent: Path, branch: str = "master", with_remote: bool = False) -> FakeRepo` creates `main/.git/` as a plain folder (so `(folder / ".git").exists()` in `worlds.py` keeps working). Like `Repo.init`, it leaves `has_remote()` false unless `with_remote=True`; `attach_remote() -> None` adds the remote later. The remote name is `self.remote` (`"origin"`).
  - Errors: every failure raises `GitError` with the same message prefixes as `Repo` (`fetch failed:`, `remote branch <remote>/<branch> not found; push the first prompt before running`, `<branch> moved since start_call(...)`, `commits not made by the Chronicler: ...`, `nothing to rewind: only Genesis remains`), because `tests/test_final_fixes.py` and others assert them.
  - Refs: `head`, `show`, `tag_date`, `commit_diff`, `restore_tree` and `reset_main` accept a full or abbreviated sha, `HEAD`, the branch name, a tag (`P-0001`, `rewound/P-0002`, `abandoned/<sha8>`), `call/<name>` and `<remote>/<branch>`. Confirm the list against the app's call sites with `fs.search_for_pattern(r"\.(head|show|restore_tree|reset_main|tag_date)\(", relative_path="chronicler")` and add every other form found. An unknown ref raises `GitError`.
  - The `date` of a fake commit is `datetime.now().astimezone().strftime("%Y-%m-%d")` (local time, as git's `%cd`).
  - The fake keeps files only: no `.gitignore` handling and no empty directories; `reset_main` and `restore_tree` also remove directories left empty.
  - Model: `_Model` holds `commits: dict[str, _Commit]`, `refs: dict[str, str]`, `tags: dict[str, str]`, `remote: _Remote | None`. `_Commit(sha, parent, subject, email, tree: dict[str, bytes], date)`. A tree holds every file under a folder except `.git`, keyed by POSIX relative path. `sha` is the SHA-1 hex of `(parent, subject, tree digest, serial)`, 40 hex characters, so 8-character prefixes used in `abandoned/<sha[:8]>` do not collide. New commits use `IDENTITY_EMAIL`.
  - Registry `_MODELS: dict[Path, _Model]` keyed by `main.resolve()`. The constructor `FakeRepo(main, agent, branch, remote)` gets or creates the model, so two objects on one folder share it. `FakeRepo.init` always replaces any existing model for that path with a fresh one (genesis cleans a folder and calls `Repo.init` on it again: `genesis.py:402`, `worlds.py:93`). `FakeRepo.reset_all() -> None` clears the whole registry; the autouse fixture in Task 5 calls it after each test.
  - `<remote>/<branch>` (for example `origin/master`) is a tracking ref stored in the local model; it is updated only by `fetch`, `push_prompt` and `rewind`, never by a live lookup into the remote's model, as in real git.
  - Overrides (same signatures as `Repo`): `head`, `show`, `tag_date`, `commit_main`, `commit_diff`, `restore_tree`, `reset_main`, `tag_prompt`, `subjects`, `last_subject`, `is_clean`, `commit_count`, `history_text`, `_tags`, and the pieces `build_genesis_repo` needs: `setup_agent_folder` (creates the agent folder with an `.git` marker file), `has_remote`, `push_prompt` (copies the branch and the tag to the remote and updates the `<remote>/<branch>` tracking ref) and `fetch` (updates the tracking ref and tags from the remote; no-op without a remote). In Task 2 `is_clean(agent=True)` and `history_text` cover main-folder commits only; Task 3 extends them to call refs.
  - `commit_diff(sha, paths)` diffs against the parent tree and uses `difflib.unified_diff`; it must contain every path and the added and removed lines. For a root commit (no parent) it raises `GitError`, as real `git diff <sha>^ <sha>` does; `Repo` is not changed.
  - `restore_tree(ref, under, subject)` accepts `under` of `""`, `"."` and `"a/b"`, as `Repo.restore_tree` does. It raises `GitError` when `under` is absent from `ref`'s tree, after the subtree was already removed from main (as real git leaves it).
- Produces `build_genesis_repo(repo_cls: type[Repo], world: Path, tmp_path: Path, with_remote: bool = True) -> Repo` in `tests/repo_builders.py`. For `Repo` with a remote: today's `repo` fixture body (bare remote, clone, `core.autocrlf false`, copy world, `commit_main("genesis")`, `tag_prompt(1)`, `push_prompt(1)`, `setup_agent_folder()`); without a remote: `Repo.init(main, agent)` and the same steps (`push_prompt` then does nothing). For `FakeRepo`: the same steps through `FakeRepo.init(main, agent, with_remote=with_remote)`. Only `FakeRepo` has `with_remote` and `attach_remote`; code outside the builder never passes them to a `repo_cls`. `tamper.drop_remote()` runs `git remote remove origin` on the real side.
- Produces fixture `any_repo` in `tests/test_repo_contract.py`, parametrized `["fake", pytest.param("real", marks=pytest.mark.git)]`, built by `build_genesis_repo`. The real half also uses `git_env`.

- [ ] **Step 1: Write contract tests** in `tests/test_repo_contract.py`, taking `any_repo`:
  - `test_commit_main_returns_none_when_clean` (Review Focus 5): second `commit_main` with no changes returns `None`; `subjects("P-0001..HEAD") == []`.
  - `test_reset_main_removes_untracked_and_restores_deleted` (Review Focus 1).
  - `test_restore_tree_replaces_subtree_and_commits`, run with `under` of `"canon"` and `"."`: port of `test_commit_diff_and_restore_tree` in `tests/test_gitops.py`.
  - `test_commit_diff_of_first_commit_raises_git_error`: `commit_diff(any_repo.head("P-0001"), ["world.yaml"])` raises `GitError` on both backends.
  - `test_restore_tree_missing_path_raises_git_error`: `restore_tree("P-0001", "no-such-folder", "x")` raises `GitError` on both backends.
  - `test_show_and_tag_date`: `show` returns the file text at `P-0001` and `None` for a missing path; `tag_date("P-0001")` matches `\d+-\d\d-\d\d`.
  - `test_unicode_and_space_paths_commit_and_diff` (Review Focus 4): commit `"Карта мира/Северный берег.md"`; `commit_diff` mentions it.
  - The Task 1 query tests live here, on `any_repo`, and are removed from `tests/test_gitops.py`: `test_subjects_and_last_subject`, `test_commit_count`, `test_is_clean_main` (a new file makes main unclean; `commit_main` makes it clean; `is_clean(agent=True)` is true for a fresh agent folder), `test_history_text_contains_subjects_bodies_and_patches` (a changed line from a main commit appears in the text).
  - `test_second_instance_sees_the_same_history` (Review Focus 6): `type(any_repo)(any_repo.main, any_repo.agent)` has equal `head()`, `live_prompts()`, `subjects("P-0001..HEAD")`.
  - `test_short_sha_prefixes_differ_across_commits`: ten commits give ten distinct `head()[:8]`.
  - `test_head_accepts_every_ref_form_the_app_uses`: one assertion per form listed under Refs above (`HEAD`, `master`, `P-0001`, a sha prefix, and `origin/master`); `test_unknown_ref_raises_git_error`.
  - `test_tag_date_is_local_date_of_commit`: `tag_date("P-0001") == datetime.now().astimezone().strftime("%Y-%m-%d")` (stable unless the test crosses midnight; accept either day).
  - Register marker `git` in `pyproject.toml` in this task (moved from Task 5), so `pytest.mark.git` in the contract suite never warns.
- [ ] **Step 2: Run** `python -m pytest tests/test_repo_contract.py -q -k real`. Expected: PASS (they pin real git behavior first). Then `-k fake`. Expected: FAIL, `fake_repo` missing.
- [ ] **Step 3: Implement** `FakeRepo` core and `build_genesis_repo`. `commit_main` snapshots the main folder and returns `None` when the tree equals the head tree. `reset_main` rewrites the main folder from the ref's tree and deletes files not in it.
- [ ] **Step 4: Run** `python -m pytest tests/test_repo_contract.py -q`. Expected: PASS for both backends.
- [ ] **Step 5: Commit** `test: FakeRepo core, shared genesis builder and contract suite`.

---

### Task 3: FakeRepo call branches

**Files:**
- Modify: `tests/fake_repo.py`, `tests/test_repo_contract.py`

**Interfaces:**
- Consumes: Task 2's model, `any_repo`, `build_genesis_repo`.
- Produces overrides: `_check_agent`, `start_call`, `commit_call`, `changed_files`, `changed_outside`, `merge_call`, `finish_call`, `discard_call`, `call_branches`, `_park_agent`.
  - `start_call` wipes the agent folder (except the marker), writes the branch tree into it and sets `refs["call/<name>"]` to the branch head.
  - `commit_call` snapshots the agent folder onto the call ref.
  - `merge_call` mirrors `Repo.merge_call` including `only`, `under` and the `GitError` when the branch moved.
  - The fake `_diff`-equivalent compares the trees of `refs[branch]` and `refs["call/<name>"]`. It never reads the agent folder, so an edit is invisible to `changed_files`, `changed_outside` and `merge_call` until `commit_call`, as in real git.
  - `merge_call` writes or deletes the selected files in the main folder and builds the new commit from the head tree plus those changes; other untracked or dirty files in main are not committed.
  - `finish_call` wipes the agent folder and deletes the call ref.

- [ ] **Step 1: Write contract tests** (both backends), ported from `tests/test_gitops.py`: `test_call_cycle`, `test_partial_merge_and_moved_master` (Review Focus 2), `test_file_becomes_directory_and_only_with_deletion` (Review Focus 3), `test_start_call_cleans_leftovers`. Add `test_changed_outside_lists_paths_beyond_under`, `test_second_instance_sees_call_branches` (Review Focus 6), `test_is_clean_agent_after_commit_call` (`is_clean(agent=True)` is false after an agent edit and true after `commit_call`), `test_history_text_includes_call_refs` (a commit made with `commit_call` appears), `test_uncommitted_agent_edit_is_invisible_to_changed_files` and `test_merge_writes_selected_files_into_main_and_ignores_other_dirty_files`.
- [ ] **Step 2: Run** `python -m pytest tests/test_repo_contract.py -q -k "call or merge or directory or leftovers"`. Expected: real PASS, fake FAIL.
- [ ] **Step 3: Implement** the overrides. `merge_call` applies deletions before additions on the dict tree and returns `None` when the tree is unchanged.
- [ ] **Step 4: Run** the same command. Expected: PASS for both.
- [ ] **Step 5: Commit** `test: FakeRepo call branches`.

---

### Task 4: FakeRepo remote, guard, rewind, tamper helpers

**Files:**
- Modify: `tests/fake_repo.py`, `tests/test_repo_contract.py`, `tests/test_gitops.py`

**Interfaces:**
- Produces overrides: `guard`, `rewind`, `_foreign_commits`, `_dirty`. (`has_remote`, `push_prompt` and `fetch` already exist from Task 2.)
  - The remote is a stored copy of the branch and tags (`model.remote`), or `None` for "no remote". `rewind` mirrors the push of the deleted and rewound tags.
  - `guard` follows the order of `Repo.guard`: fetch, park the agent, delete call branches, abandon unfinished work as tag `abandoned/<head()[:8]>`, compare to the remote.
- Produces tamper helpers on `FakeRepo`: `add_foreign_commit(path: str, text: str) -> str` (commit on main with a non-Chronicler email), `drop_remote() -> None` (`has_remote()` becomes `False`), `break_remote() -> None` (`fetch` raises `GitError`), `empty_remote() -> None` (the remote exists but has no branch; real side: create an empty bare repository and `remote set-url origin` to it).
- Produces fixture `tamper` in `tests/test_repo_contract.py` (also importable from `tests/repo_builders.py` for other test files) with the same four methods for either backend. The real backend uses `subprocess` exactly as `tests/test_step.py` and `tests/test_final_fixes.py` do today.

- [ ] **Step 1: Write contract tests** (both backends, using `tamper`): `test_guard_abandons_unfinished_work`, `test_guard_blocks_on_foreign_commit` (Review Focus 5), `test_unpushed_tag_and_special_tags_survive_guard` (reads the tag list through `repo._tags()` and the commit through `repo.head()`, not through `_git_out`), `test_prompts_and_rewind`, `test_no_remote_guard_and_push` (built with `build_genesis_repo(..., with_remote=False)`), `test_has_remote`, `test_rewind_refuses_foreign_commits`, `test_guard_reports_failed_fetch`, `test_guard_blocks_when_remote_branch_missing` (uses `tamper.empty_remote()`; the message starts `remote branch origin/master not found`).
- [ ] **Step 2: Run** `-k "guard or rewind or remote"`. Expected: real PASS, fake FAIL.
- [ ] **Step 3: Implement** the overrides and helpers.
- [ ] **Step 4: Prune `tests/test_gitops.py`**: delete the tests now covered by the contract suite. Keep: `test_lock_reentrant`, `test_committer_identity_and_blocked_changes_nothing`, `test_agent_folder_must_be_own_worktree`, `test_git_runs_without_a_console_window_on_windows`, and `test_git_has_no_creationflags_elsewhere` (the Task 1 query tests moved to the contract suite in Task 2). Mark each `@pytest.mark.git` except the lock and the two creationflags tests (they run no real git; verify while editing).
- [ ] **Step 5: Run** `python -m pytest tests/test_repo_contract.py tests/test_gitops.py -q`. Expected: PASS.
- [ ] **Step 6: Commit** `test: FakeRepo remote, guard, rewind; contract suite replaces duplicated gitops tests`.

---

### Task 5: Switch the fixtures and every `Repo` construction site

**Files:**
- Modify: `tests/conftest.py` (fixture `repo` at line 95; `settings` and `app` depend on it), `tests/ui/conftest.py:8,21` (calls `Repo.init`), `pyproject.toml`
- Modify the tests that import or build `Repo` themselves: `test_genesis.py` (9, 185, 418), `test_worlds.py:6`, `test_world_root.py:7`, `test_final_fixes.py` (70-71, 101-111), `test_session.py` (10, 21-26), `test_gitops.py`. Find all with `fs.search_for_pattern(r"\bRepo\b|subprocess", relative_path="tests")`.
- Test: `tests/test_fixture_backend.py` (new)

**Interfaces:**
- Consumes: `FakeRepo`, `build_genesis_repo`, `tamper`.
- Produces:
  - Option `--real-git` (`pytest_addoption`); the marker `git` is already registered (Task 2); `addopts` stays unchanged.
  - Hook `pytest_collection_modifyitems`: unless `--real-git` or `-m` is given, items marked `git` are skipped with reason "real git; run with --real-git or -m git" (a skip, not a deselect, so the count is visible).
  - Fixture `repo_cls(request) -> type[Repo]`: `Repo` for tests with the `git` marker or when `--real-git` is set, `FakeRepo` otherwise.
  - Fixture `repo(world, tmp_path, git_env, repo_cls)`: `build_genesis_repo(repo_cls, world, tmp_path)`.
  - Autouse fixture `repo_backend(repo_cls, monkeypatch)`: sets `Repo` to `repo_cls` in `chronicler.gitops`, `chronicler.session`, `chronicler.genesis`, `chronicler.worlds`, and calls `FakeRepo.reset_all()` afterwards. `call.py`, `tick.py`, `packet.py`, `explore.py` use `Repo` only in annotations and need nothing.
  - Tests and `tests/ui/conftest.py` that built `Repo(...)` or `Repo.init(...)` use `repo_cls(...)` or `repo_cls.init(...)` instead; tests that must stay on real git are marked `git`.

- [ ] **Step 1: Write the failing tests** in `tests/test_fixture_backend.py`: `test_default_backend_is_fake` (`isinstance(repo, FakeRepo)`); `test_marked_test_gets_real_git` (marked `git`: `type(repo) is Repo`); `test_session_builds_fake_repo` (the session opened from the `settings` fixture, `session.py:75`, holds a `FakeRepo` that sees the same history as the `repo` fixture); `test_genesis_builds_fake_repo` (`genesis.py:402`).
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement** the option, marker, hook, fixtures and the patch described above; then convert the construction sites listed under Files.
- [ ] **Step 4: Adapt tamper tests**: `test_step.py` (stray commit) and `test_final_fixes.py` (remote set-url, empty bare remote) use `tamper`. `test_session.py` and `test_genesis.py` build their repository through `build_genesis_repo(repo_cls, world, tmp_path)` (or `repo_cls.init(main, agent)` without remote arguments), at `settings.worlds_home / "testia"` with the agent folder under `.agents/testia`; the registry is keyed by `main.resolve()`, so the session and the test must use that same path. Tests that need a real clone are marked `git`.
- [ ] **Step 4a: Mark real-git-only tests.** Run `fs.search_for_pattern(r"monkeypatch\.setenv\(\"GIT_|gitops\._git|subprocess", relative_path="tests")` and mark `git` every test that checks real git behavior with no fixture involved: `test_final_fixes.py::test_git_scrubs_inherited_repo_env` (line ~171; it would pass vacuously on the fake). `tests/test_logs.py:54` calls `gitops._git` on its own folder and needs no change.
- [ ] **Step 5: Run focused slices**, timing them: `python -m pytest tests/test_call.py tests/test_decree.py tests/test_step.py tests/test_session.py tests/test_final_fixes.py -q --durations=5`. Expected: PASS; `tests/test_decree.py` drops from about 115 s to well under 20 s. Then `python -m pytest tests/ui -q`.
- [ ] **Step 6: Check under xdist**: `python -m pytest tests/test_repo_contract.py tests/test_session.py -q -n 2`. Expected: PASS (the registry is per process; temp folders are unique).
- [ ] **Step 7: Run the whole suite in both modes**, in the background: `python -m pytest tests -q` and `python -m pytest tests -q --real-git`. Expected: both PASS. A failure only in `--real-git` means the fake drifted: add the missing contract test first (Tasks 2-4), then fix the fake.
- [ ] **Step 8: Run the guard search** from Task 1 Step 5 and `fs.search_for_pattern(r"\bRepo(\.init)?\(", relative_path="tests")`. Expected: construction only in `tests/repo_builders.py`, `tests/fake_repo.py`, `tests/test_repo_contract.py`, `git`-marked tests and the `repo_cls` users.
- [ ] **Step 9: Commit** `test: default to FakeRepo; real git behind marker and --real-git`.

---

### Task 6: Document the new workflow

**Files:**
- Modify: `CLAUDE.md` (the "Run the tests" line), the Serena memory `suggested_commands`, and the project instruction that says the full suite takes more than 15 minutes (find where it is stored with `s.cfg.get_current_config()`; do not guess a file).

- [ ] **Step 1: Edit** the `CLAUDE.md` rule: `python -m pytest tests -q` runs with git faked; `python -m pytest tests -q --real-git` checks real git and must pass before merging changes to `chronicler/gitops.py` or `tests/fake_repo.py`.
- [ ] **Step 2: Add a rule line** to `CLAUDE.md`: a change to a public `Repo` method changes `FakeRepo` and the contract test in the same commit.
- [ ] **Step 3: Update** the `suggested_commands` memory and the "more than 15 minutes" instruction with the durations of both modes measured in Task 5.
- [ ] **Step 4: Commit** `docs: test workflow with FakeRepo and --real-git`.

---

## Self-Review

- **Coverage:** public queries (1), fake backend and shared state (2-4), contract suite (2-4), fixture switch with marker, option, every construction site (5), documentation (6).
- **Names:** `FakeRepo`, `repo_cls`, `any_repo`, `tamper`, `build_genesis_repo`, `--real-git`, marker `git`, `subjects`, `last_subject`, `is_clean`, `commit_count`, `history_text`, `FakeRepo.reset_all` are used identically across tasks.
- **Order:** every task ends green on its own; `test_call.py` is first run on the fake in Task 5, after the fixtures switch.
- **Risk:** the fake duplicates the logic of `guard`, `rewind` and `merge_call`. The contract suite and the `--real-git` run before changing `gitops.py` keep it honest.
