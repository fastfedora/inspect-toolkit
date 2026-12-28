"""
Tests for diffing two plain directories.

Ported from Control Arena (`control_arena.utils.tests.test_git_diff_utils`, MIT License). Source:
https://github.com/UKGovernmentBEIS/control-arena
"""

import shutil
from pathlib import Path

import pytest
from git import Git, exc

from inspect_toolkit.utils.sandbox.get_diff_from_ref_dir import _diff_dirs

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
