"""The grader's side of the runner: one connection per request, so requests
from several threads (parallel compiles) run in parallel."""

from __future__ import annotations

import socket
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import protocol


class RunnerError(Exception):
    """The runner refused a request or couldn't be reached: the harness's
    problem, never the student's."""


@dataclass(frozen=True)
class Limits:
    """``timeout`` is wall-clock seconds, more than 0 (None: no time limit);
    ``cpu_seconds`` and ``memory_mb`` (address space) are off unless set."""

    timeout: float | None = 10.0
    cpu_seconds: float | None = None
    memory_mb: int | None = None
    stack_mb: int = 8
    file_mb: int = 16
    output_bytes: int = 1 << 20

    def to_dict(self) -> dict[str, Any]:
        found = {k: v for k, v in self.__dict__.items() if v is not None}
        # Sent even when None: the runner's default is a limit.
        found["timeout"] = self.timeout
        return found


@dataclass(frozen=True)
class Result:
    exit_code: int | None
    signal: int | None
    timed_out: bool
    # "stdout" or "stderr" when one went past its cap (the program was killed).
    output_exceeded: str | None
    seconds: float
    cpu_seconds: float
    max_rss_kb: int
    stdout: bytes
    stderr: bytes
    collected: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out and self.output_exceeded is None


def this_cpu() -> int | None:
    """The CPU this process last ran on (Linux), to pin a pair of processes to."""
    try:
        stat = Path("/proc/self/stat").read_text()
    except OSError:
        return None
    # Field 39; the command name (field 2) may hold spaces, so count from its end.
    return int(stat.rsplit(")", 1)[1].split()[36])


class Runner:
    def __init__(self, socket_path: str | Path) -> None:
        self.socket_path = str(socket_path)

    def _request(self, header: dict[str, Any], data: bytes = b"", fds: Sequence[int] = ()) -> tuple[dict[str, Any], bytes]:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            try:
                sock.connect(self.socket_path)
                protocol.send(sock, header, data, fds)
                reply = protocol.recv(sock)
            except (OSError, protocol.ProtocolError, ValueError) as e:
                raise RunnerError(f"the runner didn't answer a {header.get('op')} request: {e}") from e
        if reply is None:
            raise RunnerError(f"the runner closed the connection during a {header.get('op')} request")
        answer, payload, extra = reply
        for fd in extra:
            socket.close(fd)
        if "error" in answer:
            raise RunnerError(str(answer["error"]))
        return answer, payload

    def put(self, path: str, data: bytes, mode: int = 0o644) -> None:
        self._request({"op": "put", "path": path, "mode": mode}, data)

    def remove(self, path: str) -> None:
        self._request({"op": "remove", "path": path})

    def sweep(self) -> None:
        """Kill everything still running as the runner (between cases)."""
        self._request({"op": "sweep"})

    def exec(
        self,
        argv: Sequence[str],
        *,
        cwd: str = ".",
        env: Mapping[str, str] | None = None,
        stdin: bytes | int | None = None,
        limits: Limits = Limits(),
        cpu: int | None = None,
        fds: Sequence[int] = (),
        collect: Sequence[str] = (),
    ) -> Result:
        """Run ``argv`` as the runner, in ``cwd`` under its folder (made if
        missing). ``stdin`` is bytes or a descriptor the runner couldn't open
        itself; ``fds`` become the program's 3, 4, ...; ``cpu`` pins it;
        ``collect`` names file-name prefixes in ``cwd`` whose files come back
        (and are deleted), e.g. sanitizer logs."""
        sent: list[int] = []
        header: dict[str, Any] = {
            "op": "exec", "argv": list(argv), "cwd": cwd, "env": dict(env or {}),
            "limits": limits.to_dict(), "cpu": cpu, "collect": list(collect),
        }
        with tempfile.TemporaryFile() as buffer:
            if isinstance(stdin, bytes):
                buffer.write(stdin)
                buffer.seek(0)
                stdin = buffer.fileno()
            if stdin is not None:
                header["stdin"] = len(sent)
                sent.append(stdin)
            header["fds"] = list(range(len(sent), len(sent) + len(fds)))
            sent.extend(fds)
            answer, data = self._request(header, b"", sent)
        split = int(answer["stdout_bytes"])
        return Result(
            exit_code=answer["exit_code"],
            signal=answer["signal"],
            timed_out=bool(answer["timed_out"]),
            output_exceeded=answer["output_exceeded"],
            seconds=float(answer["seconds"]),
            cpu_seconds=float(answer["cpu_seconds"]),
            max_rss_kb=int(answer["max_rss_kb"]),
            stdout=data[:split],
            stderr=data[split:],
            collected=dict(answer["collected"]),
        )
