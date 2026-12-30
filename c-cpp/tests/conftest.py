import json
import os
import signal
import shutil
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from pedagog_c_cpp.options import OPTIONS_ENV, ROOT_ENV, RUNNER_ENV, parse

pytest_plugins = ["pytester"]

needs_gcc = pytest.mark.skipif(
    sys.platform != "linux" or shutil.which("g++") is None or shutil.which("nm") is None,
    reason="needs Linux, gcc, g++ and nm",
)


class Assignment:
    """A run of the c-cpp plugin in pytester, against a runner server running as
    the current user, like the launcher sets up (without the users)."""

    def __init__(self, pytester: pytest.Pytester, root: Path) -> None:
        self.pytester = pytester
        self.root = root
        self.tests = pytester.path / "tests"
        self.tests.mkdir()

    def code(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            path = self.root / "code" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(textwrap.dedent(text))

    def test_files(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            path = self.tests / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(textwrap.dedent(text) if isinstance(text, str) else text)

    def run(self, options: dict | None = None, *args: str) -> dict:
        os.environ[OPTIONS_ENV] = parse(options or {}).to_json()
        out = self.pytester.path / "out" / "results.yaml"
        self.result = self.pytester.runpytest(
            "-p", "pedagog_c_cpp.plugin", "--pedagog-results", str(out), "--rootdir", str(self.tests),
            str(self.tests), *args,
        )
        return json.loads(out.read_text())


@pytest.fixture
def assignment(pytester, tmp_path_factory, monkeypatch):
    base = tmp_path_factory.mktemp("runner")
    root = base / "root"
    (root / "code").mkdir(parents=True)
    sock = base / "runner.sock"
    proc = subprocess.Popen(
        [sys.executable, "-m", "pedagog_c_cpp.runner.server", "--socket", str(sock), "--root", str(root)],
        start_new_session=True,
    )
    deadline = time.monotonic() + 10
    while not sock.exists():
        assert proc.poll() is None and time.monotonic() < deadline, "the runner didn't start"
        time.sleep(0.02)
    monkeypatch.setenv(RUNNER_ENV, str(sock))
    monkeypatch.setenv(ROOT_ENV, str(root))
    monkeypatch.setenv(OPTIONS_ENV, "")
    yield Assignment(pytester, root)
    os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()


def by_name(results: dict) -> dict:
    return {t["name"]: t for t in results["tests"]}
