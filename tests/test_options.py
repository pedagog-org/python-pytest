"""The framework options pedagog writes to /pedagog/framework.yaml."""

import subprocess
import sys
from pathlib import Path

import pytest

from pedagog_pytest.launcher import LaunchError, check_options


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "framework.yaml"
    path.write_text(text)
    return path


@pytest.mark.parametrize("text", ["{}\n", "", "# nothing\n"])
def test_no_options_pass(tmp_path, text):
    check_options(write(tmp_path, text))


def test_a_missing_file_reads_as_no_options(tmp_path):
    check_options(tmp_path / "framework.yaml")


def test_any_option_is_refused_by_name(tmp_path):
    with pytest.raises(LaunchError, match=r"^pytest:3 has no option `timeout`$"):
        check_options(write(tmp_path, "timeout: 5\n"))
    with pytest.raises(LaunchError, match=r"^pytest:3 has no options `timeout`, `defaults`$"):
        check_options(write(tmp_path, "timeout: 5\ndefaults:\n  stack_mb: 64\n"))


@pytest.mark.parametrize("text", ["[a]\n", "5\n", "a: [\n"])
def test_a_file_that_isnt_a_map_is_refused(tmp_path, text):
    with pytest.raises(LaunchError, match="framework.yaml"):
        check_options(write(tmp_path, text))


def test_run_tests_stops_before_running_anything(tmp_path):
    options = write(tmp_path, "timeout: 5\n")
    proc = subprocess.run(
        [sys.executable, "-m", "pedagog_pytest.launcher", "--code", str(tmp_path / "none"),
         "--tests", str(tmp_path / "none"), "--results", str(tmp_path / "results"), "--options", str(options)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 2
    assert proc.stderr == "run-tests: pytest:3 has no option `timeout`\n"
    assert not (tmp_path / "results").exists()
