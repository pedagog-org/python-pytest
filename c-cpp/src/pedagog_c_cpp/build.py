"""Compiling the code under test, once per run and as ``runner``: each file by
its language, in parallel up to the pod's CPUs; then the program, found by
which object defines ``main`` (``nm``, never a parser on student code)."""

from __future__ import annotations

import fnmatch
import math
import os
import shlex
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from . import diagnostics
from .diagnostics import Diagnostic
from .options import CODE_DIR, Options
from .runner.client import Limits, Result, Runner

SANITIZED: Final = "sanitized"
OPTIMIZED: Final = "optimized"
_SANITIZE: Final = ("-g", "-O1", "-fno-omit-frame-pointer", "-fsanitize=address,undefined")
VARIANT_FLAGS: Final = {OPTIMIZED: ("-O2", "-g")}
# Per compiler or linker call.
COMPILE_LIMITS: Final = Limits(timeout=60, memory_mb=1024, file_mb=256)
SUFFIXES: Final = {".c": False, ".cpp": True}


class BuildError(Exception):
    """The code didn't build: what staff see (with commands), and what the
    student sees (their own files' messages)."""

    def __init__(self, staff: str, student: str) -> None:
        super().__init__(student)
        self.staff = staff
        self.student = student


@dataclass(frozen=True)
class Source:
    path: str
    cxx: bool


@dataclass
class Built:
    """One variant's objects, and the program linked from them."""

    variant: str
    objects: dict[str, str]
    warnings: list[Diagnostic]
    program: str | None = None
    commands: list[str] = field(default_factory=list)


def cpus() -> int:
    """The CPUs this pod may use: its cgroup quota, else its affinity."""
    try:
        available = len(os.sched_getaffinity(0))
    except AttributeError:
        available = os.cpu_count() or 1
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        if quota != "max":
            available = min(available, math.ceil(int(quota) / int(period)))
    except (OSError, ValueError):
        pass
    return max(1, available)


class Builder:
    def __init__(self, runner: Runner, root: Path, options: Options) -> None:
        self.runner = runner
        self.root = root
        self.code = root / CODE_DIR
        self.options = options
        self._built: dict[str, Built] = {}
        self._lock = threading.Lock()

    @property
    def default(self) -> str:
        """The variant cases run on unless they ask: sanitized, unless the
        sanitizers are off."""
        return OPTIMIZED if self.options.sanitizers == "off" else SANITIZED

    def flags(self, variant: str) -> tuple[str, ...]:
        if variant == SANITIZED:
            recover = "-fsanitize-recover=all" if self.options.sanitizers == "report" else "-fno-sanitize-recover=all"
            return (*_SANITIZE, recover)
        return VARIANT_FLAGS[variant]

    def sources(self) -> list[Source]:
        submitted = sorted(
            p.relative_to(self.code).as_posix()
            for p in self.code.rglob("*")
            if p.suffix in SUFFIXES and p.is_file()
        )
        if self.options.sources is None:
            chosen = submitted
            if not chosen:
                raise BuildError(
                    "no .c or .cpp files in the code under test",
                    "error: no .c or .cpp files were submitted\n"
                    "  = help: submit your source files (headers alone can't be compiled)",
                )
        else:
            chosen = []
            for pattern in self.options.sources:
                matched = [s for s in submitted if fnmatch.fnmatchcase(s, pattern)]
                if not matched:
                    have = ", ".join(f"`{s}`" for s in submitted) or "none"
                    message = (
                        f"error: no submitted file matches `{pattern}`\n"
                        f"  --> assignment.yml: testing.framework.options.sources\n"
                        f"  = note: the submitted .c and .cpp files: {have}"
                    )
                    raise BuildError(message, message)
                chosen.extend(m for m in matched if m not in chosen)
        return [Source(s, SUFFIXES[Path(s).suffix]) for s in chosen]

    def _compile_one(self, variant: str, index: int, source: Source) -> tuple[Source, str, Result, str]:
        obj = f"build/{variant}/{index:03d}-{Path(source.path).stem}.o"
        argv = [
            "g++" if source.cxx else "gcc",
            f"-std={self.options.standard(Path(source.path).suffix)}",
            *self.options.flags,
            *self.flags(variant),
            "-fdiagnostics-format=json",
            "-c", source.path, "-o", f"../{obj}",
        ]
        result = self.runner.exec(argv, cwd=CODE_DIR, limits=COMPILE_LIMITS)
        return source, obj, result, shlex.join(argv)

    def build(self, variant: str) -> Built:
        """Compile and link ``variant`` once; later calls reuse it."""
        with self._lock:
            if variant not in self._built:
                self._built[variant] = self._build(variant)
            return self._built[variant]

    def _build(self, variant: str) -> Built:
        sources = self.sources()
        mkdir = self.runner.exec(["mkdir", "-p", f"build/{variant}"], limits=COMPILE_LIMITS)
        if not mkdir.ok:
            raise BuildError(f"couldn't make the build folder: {mkdir.stderr.decode(errors='replace')}", "")
        with ThreadPoolExecutor(max_workers=min(cpus(), len(sources))) as pool:
            done = list(pool.map(lambda pair: self._compile_one(variant, *pair), enumerate(sources)))
        built = Built(variant, {}, [])
        errors: list[str] = []
        staff: list[str] = []
        for source, obj, result, command in done:
            built.commands.append(command)
            found, plain = diagnostics.parse(result.stderr.decode(errors="replace"))
            built.warnings.extend(d for d in found if d.kind == "warning")
            if result.ok:
                built.objects[source.path] = obj
                continue
            if result.timed_out:
                text = (
                    f"error: compiling `{source.path}` took longer than {COMPILE_LIMITS.timeout:g} s\n"
                    "  = help: very large templates or constant expressions can do this; simplify them"
                )
            else:
                rendered = diagnostics.render_all([d for d in found if d.kind != "warning"] or found, self.code)
                text = rendered or "\n".join(plain) or f"error: compiling `{source.path}` failed"
            errors.append(text)
            staff.append(f"$ {command}\n{text}\n" + "\n".join(plain))
        if errors:
            raise BuildError("\n\n".join(staff).strip(), "\n\n".join(errors))
        built.program = self._link(built)
        return built

    def program_source(self, built: Built) -> str | None:
        """The source whose object defines ``main``; ``None`` if none does."""
        if not built.objects:
            return None
        listing = self.runner.exec(["nm", "-A", "-g", "--defined-only", *built.objects.values()], limits=COMPILE_LIMITS)
        if not listing.ok:
            raise BuildError(f"nm failed: {listing.stderr.decode(errors='replace')}", "")
        by_object = {obj: src for src, obj in built.objects.items()}
        mains = []
        for line in listing.stdout.decode(errors="replace").splitlines():
            obj, _, symbol = line.partition(":")
            fields = symbol.split()
            if len(fields) == 3 and fields[1] == "T" and fields[2] == "main" and obj in by_object:
                mains.append(by_object[obj])
        if self.options.program is not None:
            name = self.options.program
            if name not in built.objects:
                message = (
                    f"error: the program `{name}` isn't one of the files compiled\n"
                    "  --> assignment.yml: testing.framework.options.program\n"
                    f"  = note: compiled: {', '.join(f'`{s}`' for s in built.objects)}"
                )
                raise BuildError(message, message)
            if name not in mains:
                message = f"error: `{name}` doesn't define `main`\n  = help: the program's `main` goes in `{name}`"
                raise BuildError(message, message)
            return name
        if len(mains) > 1:
            found = sorted(mains)
            names = ", ".join(f"`{m}`" for m in found[:-1]) + f" and `{found[-1]}`"
            message = (
                f"error: {names} {'both' if len(found) == 2 else 'all'} define `main`\n"
                "  = help: a program has one `main`; remove the others"
            )
            raise BuildError(message, message)
        return mains[0] if mains else None

    def _link(self, built: Built) -> str | None:
        if self.program_source(built) is None:
            return None
        cxx = any(s.endswith(".cpp") for s in built.objects)
        program = f"build/{built.variant}/program"
        argv = ["g++" if cxx else "gcc", *self.flags(built.variant), *built.objects.values(), "-o", program,
                *self.options.link]
        built.commands.append(shlex.join(argv))
        result = self.runner.exec(argv, limits=COMPILE_LIMITS)
        if not result.ok:
            objects = {obj: src for src, obj in built.objects.items()}
            text = diagnostics.linker(result.stderr.decode(errors="replace"), objects, str(self.code))
            text = text or "error: linking your program failed"
            raise BuildError(f"$ {shlex.join(argv)}\n{result.stderr.decode(errors='replace')}", text)
        return program
