"""The runner server: runs as ``runner`` and does only what the grader asks.

    python -m pedagog_c_cpp.runner.server --socket PATH --root DIR

Requests (see ``protocol``), each answered once:

- ``exec``: run a command in a directory under the root, with limits on time,
  CPU, memory, stack, file size and output; stdin and extra descriptors come
  from the grader (``SCM_RIGHTS``), so the runner never opens the tests.
- ``put`` / ``remove``: write or delete a file or folder under the root.
- ``sweep``: kill every other process of this user (between cases).

Each connection is served by a forked child, so compiles can run in parallel.
"""

from __future__ import annotations

import argparse
import fcntl
import os
import resource
import selectors
import shutil
import signal
import socket
import time
from pathlib import Path
from typing import Any, Final

from pedagog_pytest.isolation.server import _become_subreaper

from . import protocol

DEFAULT_MAX_PROCS: Final = 64
# What a request gets when it doesn't say.
DEFAULT_TIMEOUT: Final = 10.0
DEFAULT_STACK_MB: Final = 8
DEFAULT_FILE_MB: Final = 16
DEFAULT_OUTPUT_BYTES: Final = 1 << 20
MAX_COLLECTED_BYTES: Final = 64 << 10
# How long output may keep arriving after the program exits (its background
# children are killed first).
DRAIN_SECONDS: Final = 1.0
FIRST_MESSAGE_SECONDS: Final = 5.0
PASSTHROUGH_ENV: Final = ("PATH", "LANG", "LC_ALL", "TZ")


class RequestError(Exception):
    pass


def _inside(root: Path, rel: object) -> Path:
    if not isinstance(rel, str) or os.path.isabs(rel):
        raise RequestError(f"{rel!r} must be a path relative to the runner's folder")
    path = (root / rel).resolve()
    if path != root and root not in path.parents:
        raise RequestError(f"{rel!r} is outside the runner's folder")
    return path


def _number(limits: dict[str, Any], key: str, default: float | None) -> float | None:
    value = limits.get(key, default)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise RequestError(f"limit {key} must be a number >= 0, got {value!r}")
    return float(value)


def _timeout(limits: dict[str, Any]) -> float | None:
    """Wall-clock seconds, or None: no time limit (``"timeout": null``)."""
    value = limits.get("timeout", DEFAULT_TIMEOUT)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not value > 0:
        raise RequestError(f"limit timeout must be a number > 0, or null for none, got {value!r}")
    return float(value)


def _child(
    argv: list[str], cwd: Path, env: dict[str, str], stdio: tuple[int, int, int], extra: list[int],
    limits: dict[str, Any], cpu: int | None, report: int,
) -> None:
    """In the forked child: limits, descriptors, then exec. Never returns."""
    try:
        os.setsid()
        # Python ignores these; programs expect the defaults.
        for sig in (signal.SIGPIPE, signal.SIGXFSZ):
            signal.signal(sig, signal.SIG_DFL)
        mb = 1 << 20
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        stack = int(_number(limits, "stack_mb", DEFAULT_STACK_MB) or DEFAULT_STACK_MB) * mb
        resource.setrlimit(resource.RLIMIT_STACK, (stack, stack))
        size = int(_number(limits, "file_mb", DEFAULT_FILE_MB) or DEFAULT_FILE_MB) * mb
        resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
        memory = _number(limits, "memory_mb", None)
        if memory:
            resource.setrlimit(resource.RLIMIT_AS, (int(memory) * mb, int(memory) * mb))
        seconds = _number(limits, "cpu_seconds", None)
        if seconds:
            resource.setrlimit(resource.RLIMIT_CPU, (int(seconds + 0.999), int(seconds + 0.999) + 1))
        if cpu is not None:
            os.sched_setaffinity(0, {cpu})
        # Out of the way first, so moving them to 3, 4, ... can't clobber one another.
        high = [fcntl.fcntl(fd, fcntl.F_DUPFD, 100) for fd in [*stdio, *extra, report]]
        report = high.pop()
        fcntl.fcntl(report, fcntl.F_SETFD, fcntl.FD_CLOEXEC)
        for target, fd in enumerate(high):
            os.dup2(fd, target)
        keep = 3 + len(extra)
        os.closerange(keep, report)
        os.closerange(report + 1, os.sysconf("SC_OPEN_MAX"))
        os.chdir(cwd)
        os.execvpe(argv[0], argv, env)
    except BaseException as e:  # noqa: BLE001 - anything here must reach the grader
        try:
            os.write(report, f"{type(e).__name__}\0{e}".encode(errors="replace"))
        finally:
            os._exit(127)
    os._exit(127)


def _killpg(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _start_error(argv: list[str], text: bytes) -> str:
    kind, _, message = text.decode(errors="replace").partition("\0")
    if kind == "FileNotFoundError":
        return f"couldn't start `{argv[0]}`: no such program"
    if kind == "PermissionError":
        return f"couldn't start `{argv[0]}`: it isn't executable"
    return f"couldn't start `{argv[0]}`: {kind}: {message}"


def _exec(root: Path, header: dict[str, Any], fds: list[int]) -> tuple[dict[str, Any], bytes]:
    argv = header.get("argv")
    if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
        raise RequestError("argv must be a non-empty list of strings")
    cwd = _inside(root, header.get("cwd", "."))
    cwd.mkdir(parents=True, exist_ok=True)
    env = {k: os.environ[k] for k in PASSTHROUGH_ENV if k in os.environ}
    env["HOME"] = str(root)
    extra_env = header.get("env", {})
    if not (isinstance(extra_env, dict) and all(isinstance(v, str) for v in extra_env.values())):
        raise RequestError("env must map names to strings")
    env.update(extra_env)
    limits = header.get("limits", {})
    if not isinstance(limits, dict):
        raise RequestError("limits must be a map")
    timeout = _timeout(limits)
    cap = int(_number(limits, "output_bytes", DEFAULT_OUTPUT_BYTES) or 0)
    cpu = header.get("cpu")
    if cpu is not None and not (isinstance(cpu, int) and cpu >= 0):
        raise RequestError(f"cpu must be a CPU number, got {cpu!r}")

    def fd_at(index: object) -> int:
        if not (isinstance(index, int) and 0 <= index < len(fds)):
            raise RequestError(f"no descriptor {index!r} was sent")
        return fds[index]

    stdin_index = header.get("stdin")
    devnull = os.open(os.devnull, os.O_RDONLY)
    stdin = fd_at(stdin_index) if stdin_index is not None else devnull
    extra = [fd_at(i) for i in header.get("fds", [])]
    collect = header.get("collect", [])
    if not (isinstance(collect, list) and all(isinstance(p, str) and p and "/" not in p for p in collect)):
        raise RequestError("collect must list file-name prefixes")

    out_r, out_w = os.pipe()
    err_r, err_w = os.pipe()
    report_r, report_w = os.pipe()
    started = time.monotonic()
    pid = os.fork()
    if pid == 0:
        _child(argv, cwd, env, (stdin, out_w, err_w), extra, limits, cpu, report_w)
    for fd in (out_w, err_w, report_w, devnull):
        os.close(fd)
    failed = b""
    while chunk := os.read(report_r, 4096):
        failed += chunk
    os.close(report_r)
    if failed:
        os.waitpid(pid, 0)
        os.close(out_r)
        os.close(err_r)
        return {"error": _start_error(argv, failed)}, b""

    outputs = {out_r: bytearray(), err_r: bytearray()}
    names = {out_r: "stdout", err_r: "stderr"}
    exceeded: str | None = None
    timed_out = False
    status: int | None = None
    usage: Any = None
    deadline = started + timeout if timeout is not None else None
    drain_until: float | None = None
    with selectors.DefaultSelector() as sel:
        for fd in outputs:
            os.set_blocking(fd, False)
            sel.register(fd, selectors.EVENT_READ)
        while sel.get_map():
            now = time.monotonic()
            if status is None and deadline is not None and now >= deadline:
                timed_out = True
                _killpg(pid)
            if drain_until is not None and now >= drain_until:
                break
            for key, _ in sel.select(0.01):
                fd = int(key.fd)
                try:
                    chunk = os.read(fd, 65536)
                except BlockingIOError:
                    continue
                if not chunk:
                    sel.unregister(fd)
                    continue
                room = cap - len(outputs[fd])
                outputs[fd] += chunk[:room]
                if len(chunk) > room and exceeded is None:
                    exceeded = names[fd]
                    _killpg(pid)
            if status is None:
                done, status_now, usage_now = os.wait4(pid, os.WNOHANG)
                if done:
                    status, usage = status_now, usage_now
                    # Background children may still hold the pipes.
                    _killpg(pid)
                    drain_until = time.monotonic() + DRAIN_SECONDS
    if status is None:
        while True:
            done, status_now, usage_now = os.wait4(pid, os.WNOHANG)
            if done:
                status, usage = status_now, usage_now
                break
            if deadline is not None and time.monotonic() >= deadline and not timed_out:
                timed_out = True
                _killpg(pid)
            time.sleep(0.005)
        _killpg(pid)
    os.close(out_r)
    os.close(err_r)

    collected: dict[str, str] = {}
    budget = MAX_COLLECTED_BYTES
    for entry in sorted(cwd.iterdir()) if collect else []:
        if entry.is_file() and not entry.is_symlink() and any(entry.name.startswith(p) for p in collect):
            with open(entry, "rb") as f:
                text = f.read(max(budget, 0))
            budget -= len(text)
            collected[entry.name] = text.decode(errors="replace")
            entry.unlink()

    stdout, stderr = bytes(outputs[out_r]), bytes(outputs[err_r])
    result = {
        "exit_code": os.waitstatus_to_exitcode(status) if os.WIFEXITED(status) else None,
        "signal": os.WTERMSIG(status) if os.WIFSIGNALED(status) else None,
        "timed_out": timed_out,
        "output_exceeded": exceeded,
        "seconds": round(time.monotonic() - started, 6),
        "cpu_seconds": round(usage.ru_utime + usage.ru_stime, 6) if usage is not None else 0.0,
        "max_rss_kb": int(usage.ru_maxrss) if usage is not None else 0,
        "stdout_bytes": len(stdout),
        "collected": collected,
    }
    return result, stdout + stderr


def _put(root: Path, header: dict[str, Any], data: bytes) -> dict[str, Any]:
    path = _inside(root, header.get("path"))
    mode = header.get("mode", 0o644)
    if not (isinstance(mode, int) and 0 <= mode <= 0o777):
        raise RequestError(f"mode must be a file mode, got {mode!r}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(path, mode)
    return {"ok": True}


def _remove(root: Path, header: dict[str, Any]) -> dict[str, Any]:
    path = _inside(root, header.get("path"))
    if path == root:
        raise RequestError("the runner's folder itself can't be removed")
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)
    return {"ok": True}


def _answer(root: Path, header: dict[str, Any], data: bytes, fds: list[int]) -> tuple[dict[str, Any], bytes]:
    try:
        op = header.get("op")
        if op == "exec":
            return _exec(root, header, fds)
        if op == "put":
            return _put(root, header, data), b""
        if op == "remove":
            return _remove(root, header), b""
        raise RequestError(f"unknown request {op!r}")
    except RequestError as e:
        return {"error": str(e)}, b""
    except OSError as e:
        return {"error": f"{e.strerror or e} ({header.get('op')})"}, b""
    finally:
        for fd in fds:
            os.close(fd)


def _handle(conn: socket.socket, root: Path, first: tuple[dict[str, Any], bytes, list[int]]) -> None:
    message: tuple[dict[str, Any], bytes, list[int]] | None = first
    while message is not None:
        reply, data = _answer(root, *message)
        protocol.send(conn, reply, data)
        message = protocol.recv(conn)


def _reap() -> None:
    while True:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        if pid == 0:
            return


def _sweep() -> None:
    """Kill every other process of this user (kill(-1) spares only the caller),
    then collect them: nothing a case started survives into the next."""
    try:
        os.kill(-1, signal.SIGKILL)
    except ProcessLookupError:
        return
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        if pid == 0:
            time.sleep(0.005)


def serve(socket_path: Path, root: Path, sweep: bool = False) -> None:
    if socket_path.exists():
        socket_path.unlink()
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(socket_path))
    os.chmod(socket_path, 0o666)
    listener.listen(64)
    listener.settimeout(0.5)
    while True:
        _reap()
        try:
            conn, _ = listener.accept()
        except TimeoutError:
            continue
        try:
            conn.settimeout(FIRST_MESSAGE_SECONDS)
            first = protocol.recv(conn)
            conn.settimeout(None)
        except (OSError, protocol.ProtocolError, ValueError):
            conn.close()
            continue
        if first is None:
            conn.close()
            continue
        if first[0].get("op") == "sweep":
            for fd in first[2]:
                os.close(fd)
            if sweep:
                _sweep()
                protocol.send(conn, {"ok": True})
            else:
                protocol.send(conn, {"error": "this runner doesn't sweep (start it with --sweep)"})
            conn.close()
            continue
        pid = os.fork()
        if pid == 0:
            listener.close()
            code = 0
            try:
                _handle(conn, root, first)
            except (OSError, protocol.ProtocolError, ValueError):
                code = 1
            finally:
                os._exit(code)
        for fd in first[2]:
            os.close(fd)
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="pedagog's C and C++ runner")
    parser.add_argument("--socket", required=True, type=Path)
    parser.add_argument("--root", required=True, type=Path, help="the folder requests work in")
    parser.add_argument("--sweep", action="store_true",
                        help="allow sweep requests: kill this user's other processes (dedicated runner user only)")
    parser.add_argument("--max-procs", type=int, default=None,
                        help=f"per-user process limit (e.g. {DEFAULT_MAX_PROCS}); unset leaves it alone")
    args = parser.parse_args()
    if args.sweep and os.getuid() == 0:
        parser.error("--sweep must not run as root")
    _become_subreaper()
    if args.max_procs is not None:
        resource.setrlimit(resource.RLIMIT_NPROC, (args.max_procs, args.max_procs))
    serve(args.socket, args.root.resolve(), sweep=args.sweep)


if __name__ == "__main__":
    main()
