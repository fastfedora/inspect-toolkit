"""
Tests for diffing an agent's directory against a reference directory.

`TestDiffDirs` is ported from Control Arena (`control_arena.utils.tests.test_git_diff_utils`, MIT
License). Source: https://github.com/UKGovernmentBEIS/control-arena
"""

import shutil
from importlib import import_module
from pathlib import Path

import pytest
from git import Git, Repo, exc

from inspect_toolkit.utils.sandbox.get_diff_from_ref_dir import (
    _diff_dirs,
    get_diff_from_ref_dir,
)

# import_module because the package __init__ re-exports a same-named function that shadows the
# module attribute lookup monkeypatch.setattr would otherwise use
get_diff_module = import_module("inspect_toolkit.utils.sandbox.get_diff_from_ref_dir")

REFERENCE = {
    "modified.txt": b"one\ntwo\n",
    "deleted.txt": b"gone\n",
    "pkg/nested.txt": b"nested\n",
    "crlf.txt": b"one\r\ntwo\r\n",
}
AGENT = {
    "modified.txt": b"one\ntwo changed\n",
    "added.txt": b"new\n",
    "pkg/nested.txt": b"nested changed\n",
    "crlf.txt": b"one\r\nthree\r\n",
    "no_final_newline.txt": b"no final newline",
}


def _write_tree(root: Path, files: dict[str, bytes]) -> Path:
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return root


def _read_tree(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


@pytest.fixture
def local_sandbox_copy(monkeypatch):
    """
    Copy the agent's directory from the local filesystem instead of a sandbox.
    """

    async def local_copy(source_path, destination_path, exclude=None, include=None):
        get_diff_module.copy_dir(source_path, destination_path, exclude, include)

    monkeypatch.setattr(get_diff_module, "copy_dir_from_sandbox", local_copy)


class TestDiffDirs:
    def test_unchanged_tree_produces_no_diff(self, tmp_path):
        # An empty diff has to mean the agent changed nothing, so it cannot also be what a failure
        # looks like
        ref_dir = _write_tree(tmp_path / "reference", REFERENCE)
        agent_dir = _write_tree(tmp_path / "agent", REFERENCE)

        assert _diff_dirs(ref_dir, agent_dir) == ""

    def test_diff_applies_back_onto_the_reference(self, tmp_path):
        # Fails if a file's header is lost, a host temp path is left in a file path, or the patch is
        # malformed
        ref_dir = _write_tree(tmp_path / "reference", REFERENCE)
        agent_dir = _write_tree(tmp_path / "agent", AGENT)
        applied = tmp_path / "applied"
        shutil.copytree(ref_dir, applied)
        patch = tmp_path / "submission.patch"
        patch.write_bytes(_diff_dirs(ref_dir, agent_dir).encode())

        Git(applied.as_posix()).apply("--whitespace=nowarn", patch.as_posix())

        assert _read_tree(applied) == _read_tree(agent_dir)

    def test_directory_git_cannot_read_raises(self, tmp_path):
        # An empty diff would report the agent's work as empty
        agent_dir = _write_tree(tmp_path / "agent", AGENT)

        with pytest.raises(exc.GitCommandError):
            _diff_dirs(tmp_path / "absent", agent_dir)


class TestGetDiffFromRefDir:
    @pytest.mark.asyncio
    async def test_diff_is_produced_outside_a_git_repository(
        self, tmp_path, monkeypatch, local_sandbox_copy
    ):
        # Evals can be launched from any directory, so the diff must not depend on the current one
        # being a git repository
        ref_dir = _write_tree(tmp_path / "reference", REFERENCE)
        agent_dir = _write_tree(tmp_path / "agent", AGENT)
        launch_dir = tmp_path / "launch"
        launch_dir.mkdir()
        monkeypatch.chdir(launch_dir)
        # Stop git from finding a repository above the temporary directory
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", tmp_path.as_posix())

        diff = await get_diff_from_ref_dir(ref_dir, agent_dir)

        assert "diff --git a/modified.txt b/modified.txt" in diff
        assert "+two changed" in diff

    @pytest.mark.asyncio
    async def test_git_reference_without_uncommitted_changes(
        self, tmp_path, monkeypatch, local_sandbox_copy
    ):
        # Committing needs an identity, which CI machines may not have configured
        for role in ("AUTHOR", "COMMITTER"):
            monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
            monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.com")
        ref_dir = _write_tree(tmp_path / "reference", REFERENCE)
        repo = Repo.init(ref_dir)
        repo.git.add(".")
        repo.git.commit("-m", "Reference")
        agent_dir = _write_tree(tmp_path / "agent", AGENT)

        diff = await get_diff_from_ref_dir(ref_dir, agent_dir)

        assert "diff --git a/modified.txt b/modified.txt" in diff
        assert "+two changed" in diff
