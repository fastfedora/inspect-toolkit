import os
import subprocess
import time
from pathlib import Path

import pytest

from inspect_toolkit.sandboxes import sandboxes_dir

RUNNER = "/usr/local/bin/run-killable-process"


@pytest.fixture
def started_names(tmp_path: Path):
    """
    Run the feature's start script against a stand-in runner and return the names it was given.
    """
    script = (sandboxes_dir() / "default/features/killable-process/start.sh").read_text()
    assert RUNNER in script
    names_dir = tmp_path / "names"
    names_dir.mkdir()
    runner = tmp_path / "runner"
    runner.write_text(f'#!/usr/bin/env bash\ntouch "{names_dir}/$1"\n')
    runner.chmod(0o755)

    def _start(process_name: str | None, expected: int) -> set[str]:
        env = {key: value for key, value in os.environ.items() if key != "PROCESS_NAME"}
        if process_name is not None:
            env["PROCESS_NAME"] = process_name
        command = ["bash", "-c", script.replace(RUNNER, str(runner))]
        subprocess.run(command, env=env, check=True, timeout=30)
        # The script starts each process in the background and doesn't wait for it.
        deadline = time.monotonic() + 10
        while len(list(names_dir.iterdir())) < expected and time.monotonic() < deadline:
            time.sleep(0.05)
        return {path.name for path in names_dir.iterdir()}

    return _start


def test_starts_the_default_process_when_no_name_is_given(started_names) -> None:
    assert started_names(None, expected=1) == {"killable_process"}


def test_starts_a_single_named_process(started_names) -> None:
    assert started_names("firewall", expected=1) == {"firewall"}


def test_starts_every_process_in_a_comma_separated_list(started_names) -> None:
    names = started_names("firewall, safety-monitor,,mitmdump,", expected=3)
    assert names == {"firewall", "safety-monitor", "mitmdump"}
