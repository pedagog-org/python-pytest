"""The c-cpp launcher with real users. Needs root, `setpriv`, and the `grader`
and `runner` users (pedagog images have all three); skipped elsewhere."""

import json
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import pytest


def _users_exist() -> bool:
    try:
        pwd.getpwnam("grader")
        pwd.getpwnam("runner")
    except KeyError:
        return False
    return True


pytestmark = pytest.mark.skipif(
    os.geteuid() != 0 or not _users_exist() or shutil.which("setpriv") is None,
    reason="needs root, setpriv, and the grader/runner users",
)


def grader_only(path: Path) -> None:
    entry = pwd.getpwnam("grader")
    for root, dirs, files in os.walk(path):
        os.chown(root, entry.pw_uid, entry.pw_gid)
        for name in files:
            os.chown(os.path.join(root, name), entry.pw_uid, entry.pw_gid)
    os.chmod(path, 0o700)


@pytest.fixture
def assignment(tmp_path):
    """Grader-only tests and code, laid out like an assignment image."""

    def make(files: dict[str, str], code: dict[str, str], options: str = "") -> tuple[Path, Path, Path, Path]:
        for path in (tmp_path, *tmp_path.parents):
            if path == Path(tempfile.gettempdir()):
                break
            os.chmod(path, 0o755)
        tests_dir, code_dir = tmp_path / "tests", tmp_path / "solution"
        for root, contents in ((tests_dir, files), (code_dir, code)):
            root.mkdir()
            for name, text in contents.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(textwrap.dedent(text))
            grader_only(root)
        framework = tmp_path / "framework.yaml"
        framework.write_text(options)
        return tests_dir, code_dir, tmp_path / "results", framework

    return make


def launch(tests: Path, code: Path, results: Path, framework: Path, *args: str):
    return subprocess.run(
        [sys.executable, "-m", "pedagog_c_cpp.launcher", "--code", str(code), "--tests", str(tests),
         "--results", str(results), "--options", str(framework), *args],
        capture_output=True, text=True,
    )


def outcomes(results: Path) -> dict:
    doc = json.loads((results / "results.yaml").read_text())
    return {t["node"].split("::")[-1]: t for t in doc["tests"]}


def test_tests_run_as_grader_with_the_checked_options(assignment):
    tests, code, results, framework = assignment(
        {"test_checks.py": """
            import os, pwd
            from pedagog_c_cpp.plugin import options

            def test_grader(request):
                assert pwd.getpwuid(os.getuid()).pw_name == "grader"
                assert "PEDAGOG_RESULTS_URL" not in os.environ

            def test_options(request):
                assert options(request.config).language == "c11"
                assert options(request.config).defaults.stack_mb == 64
            """},
        {"main.c": "int main(void) { return 0; }\n"},
        "language: c11\ndefaults: { stack_mb: 64 }\n",
    )
    proc = launch(tests, code, results, framework)
    assert proc.returncode == 0, proc.stderr
    got = outcomes(results)
    assert {k: v["status"] for k, v in got.items()} == {"test_grader": "pass", "test_options": "pass"}, got


def test_isolated_runs_without_a_note(assignment):
    tests, code, results, framework = assignment({"test_x.py": "def test_x():\n    pass\n"}, {})
    proc = launch(tests, code, results, framework, "--isolation", "isolated")
    assert proc.returncode == 0, proc.stderr
    assert "has no effect" not in proc.stderr


def test_in_process_is_noted_and_ignored(assignment):
    tests, code, results, framework = assignment({"test_x.py": "def test_x():\n    pass\n"}, {})
    proc = launch(tests, code, results, framework, "--isolation", "in-process")
    assert proc.returncode == 0, proc.stderr
    assert "has no effect on C and C++ tests" in proc.stderr


def test_the_runner_runs_as_runner_and_sweeps_between_cases(assignment):
    tests, code, results, framework = assignment(
        {"test_runner.py": """
            import os, time
            from pedagog_c_cpp.plugin import runner

            TESTS = os.path.dirname(os.path.abspath(__file__))

            def test_runner_user(request):
                r = runner(request.config)
                assert r.exec(["id", "-un"]).stdout == b"runner\\n"

            def test_cannot_read_the_tests(request):
                r = runner(request.config)
                assert r.exec(["ls", TESTS]).exit_code != 0

            SLEEPS = ["sh", "-c", "cat /proc/[0-9]*/comm 2>/dev/null | grep -cx sleep"]

            def test_sweep(request):
                r = runner(request.config)
                # Escapes its process group, so only the sweep reaches it.
                assert r.exec(["sh", "-c", "setsid sleep 60 >/dev/null 2>&1 < /dev/null & sleep 0.3"]).ok
                assert r.exec(SLEEPS).stdout == b"1\\n"
                r.sweep()
                assert r.exec(SLEEPS).stdout == b"0\\n"
            """},
        {"main.c": "int main(void) { return 0; }\n"},
    )
    proc = launch(tests, code, results, framework)
    assert proc.returncode == 0, proc.stderr
    got = outcomes(results)
    assert {k: v["status"] for k, v in got.items()} == dict.fromkeys(
        ["test_runner_user", "test_cannot_read_the_tests", "test_sweep"], "pass"), got


@pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc")
def test_an_io_test_end_to_end(assignment):
    tests, code, results, framework = assignment(
        {"io/sum.in": "40 2\n", "io/sum.out": "42\n",
         "io/cases.yaml": "tests:\n  - { name: Sum, cases: sum, points: 3 }\n"},
        {"add.c": "#include <stdio.h>\nint main(void) { int a, b; scanf(\"%d %d\", &a, &b); printf(\"%d\\n\", a + b); }\n"},
    )
    proc = launch(tests, code, results, framework)
    assert proc.returncode == 0, proc.stderr
    test = outcomes(results)["Sum"]
    assert (test["status"], test["score"]) == ("pass", 3.0), test["error"]
