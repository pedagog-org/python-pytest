"""The runner server: exec with limits, put, remove, descriptors, pinning.
Linux only; runs as whoever runs the tests (the sweep is in test_launcher)."""

import os
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from pedagog_c_cpp.runner.client import Limits, Runner, RunnerError, this_cpu

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the runner needs Linux")


@pytest.fixture
def runner(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    sock = tmp_path / "runner.sock"
    proc = subprocess.Popen(
        [sys.executable, "-m", "pedagog_c_cpp.runner.server", "--socket", str(sock), "--root", str(root)],
        start_new_session=True,
    )
    deadline = time.monotonic() + 10
    while not sock.exists():
        assert proc.poll() is None and time.monotonic() < deadline, "the runner didn't start"
        time.sleep(0.02)
    yield Runner(sock), root
    os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()


def sh(script: str) -> list[str]:
    return ["sh", "-c", script]


def test_runs_a_command_and_captures_its_output(runner):
    r, _ = runner
    result = r.exec(sh("echo out; echo err >&2; exit 3"))
    assert (result.stdout, result.stderr, result.exit_code, result.signal) == (b"out\n", b"err\n", 3, None)
    assert not result.ok and not result.timed_out


def test_a_crash_reports_its_signal(runner):
    r, _ = runner
    result = r.exec(sh("kill -SEGV $$"))
    assert (result.exit_code, result.signal) == (None, signal.SIGSEGV)


def test_a_hang_is_killed_at_its_time_limit(runner):
    r, _ = runner
    start = time.monotonic()
    result = r.exec(["sleep", "30"], limits=Limits(timeout=0.3))
    assert result.timed_out and result.signal == signal.SIGKILL
    assert time.monotonic() - start < 3


def test_no_timeout_is_no_time_limit(runner):
    r, _ = runner
    assert Limits(timeout=None).to_dict()["timeout"] is None
    result = r.exec(sh("sleep 0.3; echo done"), limits=Limits(timeout=None))
    assert result.ok and result.stdout == b"done\n" and not result.timed_out


@pytest.mark.parametrize("timeout", [0, -1, "2"])
def test_a_timeout_must_be_more_than_0(runner, timeout):
    r, _ = runner
    with pytest.raises(RunnerError, match=r"limit timeout must be a number > 0, or null for none"):
        r.exec(["true"], limits=Limits(timeout=timeout))


def test_background_children_die_with_the_program(runner):
    r, root = runner
    start = time.monotonic()
    result = r.exec(sh("(sleep 30; touch late) & echo started"), limits=Limits(timeout=20))
    assert result.ok and result.stdout == b"started\n"
    assert time.monotonic() - start < 3, "a child holding stdout mustn't keep the request open"
    time.sleep(0.2)
    assert not (root / "late").exists()


def test_output_over_its_cap_stops_the_program(runner):
    r, _ = runner
    result = r.exec(sh("yes"), limits=Limits(timeout=10, output_bytes=1000))
    assert result.output_exceeded == "stdout" and len(result.stdout) == 1000
    assert not result.ok


def test_memory_stack_and_file_limits(runner):
    r, _ = runner
    hog = [sys.executable, "-c", "b = bytearray(400 << 20)"]
    assert r.exec(hog, limits=Limits(memory_mb=200)).exit_code == 1, "MemoryError"
    assert r.exec(hog).exit_code == 0, "address space is unlimited unless set"
    assert r.exec(sh("ulimit -s")).stdout == b"8192\n"
    assert r.exec(sh("ulimit -s"), limits=Limits(stack_mb=64)).stdout == b"65536\n"
    big = r.exec(sh("head -c 20000000 /dev/zero > big"), limits=Limits(file_mb=16))
    assert big.signal == signal.SIGXFSZ or big.exit_code != 0


def test_cpu_time_is_limited_and_measured(runner):
    r, _ = runner
    result = r.exec(sh("while :; do :; done"), limits=Limits(timeout=10, cpu_seconds=1))
    assert result.signal in (signal.SIGXCPU, signal.SIGKILL) and not result.timed_out
    assert result.cpu_seconds >= 0.9


def test_stdin_from_bytes_or_a_descriptor_it_couldnt_open(runner, tmp_path):
    r, _ = runner
    assert r.exec(["cat"], stdin=b"hello").stdout == b"hello"
    secret = tmp_path / "case.in"
    secret.write_bytes(b"from the grader")
    with open(secret, "rb") as f:
        assert r.exec(["cat"], stdin=f.fileno()).stdout == b"from the grader"
    assert r.exec(["cat"]).stdout == b"", "no stdin reads as empty"


def test_extra_descriptors_become_3_and_up(runner):
    r, _ = runner
    mine, theirs = socket.socketpair()
    other_r, other_w = os.pipe()
    with mine, theirs:
        result = r.exec(sh("echo link >&3; echo second >&4; ls /proc/self/fd | wc -l"), fds=[theirs.fileno(), other_w])
        os.close(other_w)
        assert result.ok
        assert mine.recv(100) == b"link\n"
        assert os.read(other_r, 100) == b"second\n"
        # 0, 1, 2, 3, 4 and the one ls opens to list them: nothing else leaks in.
        assert result.stdout == b"6\n"
    os.close(other_r)


def test_pinning_to_one_cpu(runner):
    r, _ = runner
    cpu = sorted(os.sched_getaffinity(0))[-1]
    result = r.exec([sys.executable, "-c", "import os; print(sorted(os.sched_getaffinity(0)))"], cpu=cpu)
    assert result.stdout == f"[{cpu}]\n".encode()
    assert this_cpu() in os.sched_getaffinity(0)


def test_the_environment_is_only_what_was_asked(runner):
    r, root = runner
    os.environ["PEDAGOG_SECRET"] = "x"
    try:
        result = r.exec(sh("env"), env={"ASAN_OPTIONS": "detect_leaks=1"})
    finally:
        del os.environ["PEDAGOG_SECRET"]
    names = {line.split("=", 1)[0] for line in result.stdout.decode().splitlines()}
    assert "ASAN_OPTIONS" in names and "HOME" in names and "PEDAGOG_SECRET" not in names
    assert f"HOME={root.resolve()}" in result.stdout.decode()


def test_put_exec_in_a_folder_collect_and_remove(runner):
    r, root = runner
    r.put("case-1/run.sh", b"#!/bin/sh\necho report > sanitizer.42\necho ran\n", mode=0o755)
    assert (root / "case-1" / "run.sh").stat().st_mode & 0o777 == 0o755
    result = r.exec(["./run.sh"], cwd="case-1", collect=["sanitizer."])
    assert result.stdout == b"ran\n"
    assert result.collected == {"sanitizer.42": "report\n"}
    assert not (root / "case-1" / "sanitizer.42").exists(), "collected files are removed"
    r.remove("case-1")
    assert not (root / "case-1").exists()
    r.remove("case-1")  # already gone


@pytest.mark.parametrize("path", ["../escape", "/etc/passwd", "a/../../b"])
def test_paths_stay_in_the_runners_folder(runner, path):
    r, _ = runner
    with pytest.raises(RunnerError, match="outside the runner's folder|relative to the runner's folder"):
        r.put(path, b"x")
    with pytest.raises(RunnerError):
        r.exec(["true"], cwd=path)


def test_a_missing_program_is_a_clear_error(runner):
    r, _ = runner
    with pytest.raises(RunnerError, match=r"^couldn't start `no-such-program`: no such program$"):
        r.exec(["no-such-program"])


def test_sweep_is_refused_unless_enabled(runner):
    r, _ = runner
    with pytest.raises(RunnerError, match="doesn't sweep"):
        r.sweep()


def test_requests_run_in_parallel(runner):
    r, _ = runner
    results = []
    threads = [threading.Thread(target=lambda: results.append(r.exec(["sleep", "0.5"]))) for _ in range(4)]
    start = time.monotonic()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(results) == 4 and all(x.ok for x in results)
    assert time.monotonic() - start < 1.5
