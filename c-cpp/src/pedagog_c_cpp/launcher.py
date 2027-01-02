"""The root launcher behind ``/pedagog/bin/run-tests`` for ``c-cpp:1``.

pedagog-pytest's launcher with the c-cpp plugin: checks the framework's
options, starts the runner server as ``runner`` (it compiles and runs the
student's code), then runs pytest over the tests as ``grader``. Neither child
inherits the launcher's environment (the presigned results URL stays here),
and the launcher uploads results.yaml itself.
"""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Final

from pedagog_pytest.isolation.server import _become_subreaper
from pedagog_pytest.launcher import (
    FRAMEWORK_OPTIONS,
    GRADER_USER,
    RESULTS_URL_ENV,
    RUNNER_MAX_PROCS,
    RUNNER_USER,
    SOCKET_WAIT_SECONDS,
    LaunchError,
    _as,
    _chown_tree,
    _clean_env,
    _home,
    _kill_all,
    _make_readable,
    _reap_orphans,
    _upload,
)

from . import options as opts
from .errors import Problems
from .options import CODE_DIR, OPTIONS_ENV, ROOT_ENV, RUNNER_ENV, SWEEP_ENV

PLUGIN: Final = "pedagog_c_cpp.plugin"


def _start_runner(work: Path, root: Path) -> tuple[subprocess.Popen[bytes], Path]:
    """The runner server, as ``runner``, working in ``root``."""
    sock_dir = work / "sock"
    sock_dir.mkdir()
    _chown_tree(root, RUNNER_USER)
    _chown_tree(sock_dir, RUNNER_USER)
    sock = sock_dir / "runner.sock"
    cmd = _as(RUNNER_USER) + [
        sys.executable, "-m", "pedagog_c_cpp.runner.server", "--socket", str(sock), "--root", str(root),
        "--sweep", "--max-procs", str(RUNNER_MAX_PROCS),
    ]
    proc = subprocess.Popen(
        cmd, env=_clean_env(root), start_new_session=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + SOCKET_WAIT_SECONDS
    while not sock.exists():
        if proc.poll() is not None or time.monotonic() > deadline:
            raise LaunchError("the student-code runner failed to start")
        time.sleep(0.05)
    return proc, sock


def _stop(proc: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()


def run(code: Path, tests: Path, results: Path, options: opts.Options, pytest_args: list[str]) -> Path:
    if os.geteuid() != 0:
        raise LaunchError("run-tests must start as root (it drops to grader/runner immediately)")
    if not tests.is_dir():
        raise LaunchError(f"no tests at {tests}")
    if not code.is_dir():
        raise LaunchError(f"no code to test at {code}")

    _become_subreaper()
    work = Path(tempfile.mkdtemp(prefix="pedagog-run-"))
    os.chmod(work, 0o755)
    runner = None
    try:
        # The originals may be grader-only (e.g. /pedagog/solution); the
        # runner compiles from this copy, in its own folder, which the
        # grader can read (for diagnostics).
        root = work / "runner"
        shutil.copytree(code, root / CODE_DIR, symlinks=True)
        _chown_tree(root, RUNNER_USER)
        _make_readable(root)

        results.mkdir(parents=True, exist_ok=True)
        _chown_tree(results, GRADER_USER)
        (results / "results.yaml").unlink(missing_ok=True)

        runner, sock = _start_runner(work, root)
        env = _clean_env(
            _home(work, GRADER_USER),
            PEDAGOG_RESULTS_DIR=str(results),
            **{OPTIONS_ENV: options.to_json(), RUNNER_ENV: str(sock), ROOT_ENV: str(root), SWEEP_ENV: "1"},
        )
        cmd = _as(GRADER_USER) + [
            sys.executable, "-m", "pytest", str(tests), "--rootdir", str(tests),
            "-p", "no:cacheprovider", "-p", PLUGIN, *pytest_args,
        ]
        subprocess.run(cmd, env=env, cwd=work)
    finally:
        if runner is not None:
            _stop(runner)
        _kill_all(GRADER_USER)
        _kill_all(RUNNER_USER)
        _reap_orphans()
        shutil.rmtree(work, ignore_errors=True)

    produced = results / "results.yaml"
    if not produced.exists():
        raise LaunchError("pytest did not produce results.yaml")
    return produced


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run pedagog's C and C++ tests (as root; drops privileges)")
    parser.add_argument("--code", type=Path, required=True, help="code under test (e.g. /pedagog/solution)")
    parser.add_argument("--tests", type=Path, default=Path("/pedagog/tests"))
    parser.add_argument("--results", type=Path, default=Path("/pedagog/results"))
    # pedagog passes it to every framework; C and C++ always run in their own processes.
    parser.add_argument("--isolation", choices=("isolated", "in-process"), default="isolated")
    parser.add_argument("--options", type=Path, default=FRAMEWORK_OPTIONS,
                        help=f"the framework options pedagog wrote (default: {FRAMEWORK_OPTIONS})")
    parser.add_argument("pytest_args", nargs="*", help="extra pytest arguments (after --)")
    args = parser.parse_args(argv)
    try:
        options = opts.load(args.options)
    except Problems as e:
        print(e.render(), file=sys.stderr)
        sys.exit(2)
    if args.isolation == "in-process":
        print(
            "note: `isolation: in-process` has no effect on C and C++ tests: "
            "student code always runs in its own processes",
            file=sys.stderr,
        )
    try:
        produced = run(args.code, args.tests, args.results, options, args.pytest_args)
        url = os.environ.get(RESULTS_URL_ENV)
        if url:
            _upload(produced, url)
        print(f"results: {produced}")
    except LaunchError as e:
        print(f"run-tests: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
