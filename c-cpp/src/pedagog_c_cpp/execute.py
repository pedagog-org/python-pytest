"""Running the student's program on one input, and saying what went wrong in
the student's terms: the signal in words, the sanitizer's finding at their own
lines, the limit they hit."""

from __future__ import annotations

import os
import re
import signal
from dataclasses import dataclass, field
from typing import Final

from .build import OPTIMIZED, SANITIZED
from .runner.client import Limits, Result

SANITIZER_LOG: Final = "sanitizer"
# How many of the student's frames a report shows.
MAX_FRAMES: Final = 6
STDERR_TAIL: Final = 2000

SIGNALS: Final[dict[int, str]] = {
    signal.SIGSEGV: "a segmentation fault (it touched memory it doesn't own)",
    signal.SIGBUS: "a bus error (a bad memory access)",
    signal.SIGFPE: "an arithmetic error, such as dividing by zero",
    signal.SIGILL: "an illegal instruction",
    signal.SIGABRT: "an abort (abort(), a failed assert, or an uncaught exception)",
    signal.SIGKILL: "being killed",
    signal.SIGTERM: "being terminated",
    signal.SIGPIPE: "writing to a closed pipe",
}


class ProgramFailed(AssertionError):
    """The program crashed, timed out, hit a limit or exited non-zero: nothing
    secret, so it's shown as feedback."""


@dataclass(frozen=True)
class Run:
    """One run of the student's program."""

    stdout: bytes
    stderr: bytes
    exit_code: int | None
    signal: int | None
    timed_out: bool
    output_exceeded: str | None
    cpu_seconds: float
    seconds: float
    # The sanitizers' findings, already in the student's terms ("" if none).
    sanitizer_report: str = ""
    leaks: str = ""
    problem: str | None = None
    limits: Limits = field(default_factory=Limits)

    def require_ok(self, exit_code: int | None = 0) -> None:
        """Raise ``ProgramFailed`` if it crashed, timed out, hit a limit, or
        (with ``exit_code``) exited with another code."""
        problem = self.problem or (
            f"it exited with code {self.exit_code}" if exit_code is not None and self.exit_code != exit_code else None
        )
        if problem is not None:
            raise ProgramFailed(problem)


def environment(variant: str, sanitizers: str, leaks: str, memory_mb: int) -> dict[str, str]:
    if variant != SANITIZED:
        return {}
    halt = "0" if sanitizers == "report" else "1"
    asan = [f"log_path={SANITIZER_LOG}", f"halt_on_error={halt}", f"hard_rss_limit_mb={memory_mb}",
            f"detect_leaks={0 if leaks == 'off' else 1}", "allocator_may_return_null=1"]
    lsan = ["exitcode=0"] if leaks == "report" else []
    ubsan = ["print_stacktrace=1", f"log_path={SANITIZER_LOG}", f"halt_on_error={halt}"]
    return {"ASAN_OPTIONS": ":".join(asan), "UBSAN_OPTIONS": ":".join(ubsan), "LSAN_OPTIONS": ":".join(lsan)}


def limits(variant: str, timeout: float | None, memory_mb: int, stack_mb: int, output_kb: int) -> Limits:
    """Address space is limited only without ASan (which reserves terabytes);
    ASan's own RSS limit stands in for it. A ``timeout`` of None: no time
    limit, and no CPU-time backstop either."""
    return Limits(
        timeout=timeout,
        cpu_seconds=timeout + 1 if timeout is not None else None,
        memory_mb=memory_mb if variant == OPTIMIZED else None,
        stack_mb=stack_mb,
        output_bytes=output_kb * 1024,
    )


_FRAME = re.compile(r"^\s*#\d+ 0x[0-9a-f]+ in (?P<func>.+?) (?P<file>/\S+?):(?P<line>\d+)(?::\d+)?$")
_ASAN = re.compile(r"ERROR: AddressSanitizer: (?P<what>.+)")
_LEAK = re.compile(r"^(?:Direct|Indirect) leak of (?P<bytes>\d+) byte\(s\) in (?P<n>\d+) object\(s\)")
_UBSAN = re.compile(r"^(?P<file>/?\S+?):(?P<line>\d+):(?P<col>\d+): runtime error: (?P<what>.+)$")
_CUT = re.compile(r" (?:on (?:unknown )?address|at pc|\(pc) .*$")


def _student_frames(lines: list[str], code: str) -> list[str]:
    frames = []
    for ln in lines:
        m = _FRAME.match(ln)
        if m and m["file"].startswith(code):
            frames.append(f"{m['file'][len(code):]}:{m['line']}, in {m['func']}")
    return frames


def _sections(text: str) -> list[list[str]]:
    """A report's stacks, each with the line that introduces it."""
    sections: list[list[str]] = [[]]
    for ln in text.splitlines():
        if set(ln.strip()) == {"="}:
            continue
        starts = ln.lstrip().startswith(("freed by thread", "previously allocated by thread"))
        if not ln.strip() or starts:
            if sections[-1]:
                sections.append([])
            if not starts:
                continue
        sections[-1].append(ln)
    return [s for s in sections if s]


def describe_sanitizer(text: str, code: str) -> tuple[str, str]:
    """The sanitizers' output as (errors, leaks) for the student: the finding,
    then where in their code; paths relative, no addresses."""
    code = code.rstrip("/") + "/"
    errors: list[str] = []
    leaks: list[str] = []
    leaked = blocks = 0
    leak_sites: list[str] = []
    for section in _sections(text):
        head = section[0]
        asan = _ASAN.search(head)
        ubsan = _UBSAN.match(head.strip())
        leak = _LEAK.match(head.strip())
        frames = _student_frames(section, code)
        if asan:
            what = _CUT.sub("", asan["what"]).strip()
            if what.startswith("hard rss limit exhausted"):
                errors.append("it used more memory than its limit")
                continue
            errors.append(f"AddressSanitizer found a {what}")
            errors.extend(f"  {f}" for f in frames[:MAX_FRAMES])
        elif ubsan:
            file = ubsan["file"][len(code):] if ubsan["file"].startswith(code) else os.path.basename(ubsan["file"])
            errors.append(f"{file}:{ubsan['line']}:{ubsan['col']}: runtime error: {ubsan['what']}")
            errors.extend(f"  {f}" for f in frames[:MAX_FRAMES])
        elif leak:
            leaked += int(leak["bytes"])
            blocks += int(leak["n"])
            if frames and frames[0] not in leak_sites:
                leak_sites.append(frames[0])
        elif head.lstrip().startswith(("freed by thread", "previously allocated by thread")) and errors and frames:
            verb = "freed" if "freed" in head else "allocated"
            errors.append(f"  {verb} at {frames[0]}")
    if blocks:
        s = "s" if blocks > 1 else ""
        leaks.append(f"{blocks} block{s} ({leaked} bytes) still allocated at exit")
        leaks.extend(f"  allocated at {site}" for site in leak_sites[:MAX_FRAMES])
    return "\n".join(errors), "\n".join(leaks)


def _tail(data: bytes) -> str:
    text = data.decode("utf-8", errors="replace").strip()
    return text if len(text) <= STDERR_TAIL else "…" + text[-STDERR_TAIL:]


def interpret(result: Result, used: Limits, code: str, sanitizers: str, leaks: str) -> Run:
    """The runner's result as a Run, with what went wrong (``problem``) in
    the student's terms, or ``None``."""
    report = "\n".join(result.collected.values())
    errors, leak_text = describe_sanitizer(report + "\n" + result.stderr.decode("utf-8", errors="replace"), code)
    problem: str | None = None
    if result.timed_out:
        problem = f"it timed out: still running after {used.timeout:g} seconds"
    elif result.output_exceeded:
        problem = (f"it printed more than {used.output_bytes // 1024} KB to {result.output_exceeded}, "
                   "the limit; it may be stuck in a loop")
    elif errors and sanitizers == "fail":
        problem = f"it crashed: {errors}" if not errors.startswith("it used") else errors
    elif leak_text and leaks == "fail":
        problem = f"it leaked memory: {leak_text}"
    elif result.signal == signal.SIGXCPU:
        problem = f"it used more than {used.cpu_seconds:g} seconds of CPU time"
    elif result.signal == signal.SIGXFSZ:
        problem = "it wrote a file larger than the limit"
    elif result.signal is not None:
        try:
            name = signal.Signals(result.signal).name
        except ValueError:
            name = f"signal {result.signal}"
        problem = f"it crashed with {SIGNALS.get(result.signal, name)} ({name})"
        if b"std::bad_alloc" in result.stderr:
            problem = "it ran out of memory (std::bad_alloc)"
    if problem is not None and result.stderr.strip() and not errors:
        problem += f"\n  it printed to stderr:\n{_tail(result.stderr)}"
    return Run(
        stdout=result.stdout,
        stderr=result.stderr,
        exit_code=result.exit_code,
        signal=result.signal,
        timed_out=result.timed_out,
        output_exceeded=result.output_exceeded,
        cpu_seconds=result.cpu_seconds,
        seconds=result.seconds,
        sanitizer_report=errors,
        leaks=leak_text,
        problem=problem,
        limits=used,
    )
