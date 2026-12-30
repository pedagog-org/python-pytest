"""The c-cpp framework's options: ``testing.framework.options`` in
assignment.yml, which pedagog copies unread to ``/pedagog/framework.yaml``.
Every option has a default; a misspelled one is an error suggesting the one
meant."""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Final

import yaml

from .errors import Problem, Problems, did_you_mean, one_of

FRAMEWORK: Final = "c-cpp:1"
WHERE: Final = "assignment.yml: testing.framework.options"
# The launcher hands the checked options to the plugin in this variable, as JSON.
OPTIONS_ENV: Final = "PEDAGOG_C_CPP_OPTIONS"
# ... and the runner server's socket.
RUNNER_ENV: Final = "PEDAGOG_C_CPP_RUNNER"
# ... and its folder, with the code under test in CODE_DIR.
ROOT_ENV: Final = "PEDAGOG_C_CPP_ROOT"
# "1" when the runner may sweep (kill the runner user's leftovers) between runs.
SWEEP_ENV: Final = "PEDAGOG_C_CPP_SWEEP"
CODE_DIR: Final = "code"

AUTO: Final = "auto"
C_STANDARDS: Final = ("c11", "c17")
CXX_STANDARDS: Final = ("c++17", "c++20")
LANGUAGES: Final = (AUTO, *C_STANDARDS, *CXX_STANDARDS)
# What `language: auto` compiles each kind of file as.
DEFAULT_C: Final = "c17"
DEFAULT_CXX: Final = "c++17"
# What people write first for `language`, and the standard each one means.
LANGUAGE_NAMES: Final = {"c": DEFAULT_C, "cpp": DEFAULT_CXX, "c++": DEFAULT_CXX, "cxx": DEFAULT_CXX}
# `timeout: none` (or `~`): no time limit.
NO_LIMIT: Final = "none"
TIMEOUT_HELP: Final = "write a number of seconds, like `timeout: 2`, or `none` for no time limit"
_WITH_UNITS: Final = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(?:s|secs?|seconds?)\s*$")
SANITIZERS: Final = ("fail", "report", "off")
LEAKS: Final = ("fail", "report", "off")


@dataclass(frozen=True)
class Defaults:
    """Each case's limits unless a test sets its own."""

    # Wall-clock seconds; None: no time limit.
    timeout: float | None = 10.0
    memory_mb: int = 256
    output_kb: int = 1024
    stack_mb: int = 8


@dataclass(frozen=True)
class Options:
    language: str = AUTO
    # None: every submitted .c and .cpp file.
    sources: tuple[str, ...] | None = None
    # None: the one source that defines main().
    program: str | None = None
    interface: str | None = None
    flags: tuple[str, ...] = ("-Wall",)
    link: tuple[str, ...] = ("-lm",)
    defaults: Defaults = field(default_factory=Defaults)
    sanitizers: str = "fail"
    leaks: str = "report"
    # Points for "Compiles cleanly"; None: no such test.
    warnings: float | None = None

    def standard(self, suffix: str) -> str:
        """The -std= a file with this suffix compiles with."""
        cxx = suffix != ".c"
        if self.language in (CXX_STANDARDS if cxx else C_STANDARDS):
            return self.language
        return DEFAULT_CXX if cxx else DEFAULT_C

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, text: str) -> Options:
        raw = json.loads(text)
        for key in ("sources", "flags", "link"):
            if raw[key] is not None:
                raw[key] = tuple(raw[key])
        raw["defaults"] = Defaults(**raw["defaults"])
        return cls(**raw)


NAMES: Final = tuple(f.name for f in Options.__dataclass_fields__.values())
DEFAULT_NAMES: Final = tuple(Defaults.__dataclass_fields__)


def _show(value: object) -> str:
    return json.dumps(value) if not isinstance(value, str) else value


class BadTimeout(ValueError):
    """What's wrong with a `timeout` (after its name), and how to write it."""

    def __init__(self, what: str, help: str) -> None:
        super().__init__(what)
        self.what = what
        self.help = help


def timeout_seconds(value: object) -> float | None:
    """A `timeout`: seconds, more than 0, or None (`none`, `~`) for no time
    limit; ``BadTimeout`` otherwise."""
    if value is None or (isinstance(value, str) and value.strip().lower() == NO_LIMIT):
        return None
    shown = _show(value)
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        if value > 0:
            return float(value)
        raise BadTimeout(f"must be more than 0; it's `{shown}`", TIMEOUT_HELP)
    units = _WITH_UNITS.match(value) if isinstance(value, str) else None
    if units and float(units[1]) > 0:
        raise BadTimeout(f"must be a number of seconds, or `{NO_LIMIT}`; it's `{shown}`",
                         f"write the number alone: `timeout: {units[1]}`")
    raise BadTimeout(f"must be a number of seconds, or `{NO_LIMIT}`; it's `{shown}`", TIMEOUT_HELP)


class _Checker:
    def __init__(self) -> None:
        self.problems: list[Problem] = []

    def bad(self, path: str, what: str, help: str | None = None, why: str | None = None) -> None:
        self.problems.append(Problem(what, f"{WHERE}.{path}", why, help))

    def choice(self, path: str, value: object, choices: tuple[str, ...]) -> str | None:
        if isinstance(value, str) and value in choices:
            return value
        hint = did_you_mean(value, choices) if isinstance(value, str) else None
        self.bad(path, f"`{path}` can't be `{_show(value)}`", hint or f"write one of {one_of(choices)}")
        return None

    def strings(self, path: str, value: object, example: str) -> tuple[str, ...] | None:
        if isinstance(value, str):
            self.bad(path, f"`{path}` must be a list", f"write `{path}: [{value}]`")
            return None
        if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
            self.bad(path, f"`{path}` must be a list of text, like `{path}: {example}`")
            return None
        return tuple(value)

    def number(self, path: str, value: object, *, integer: bool, minimum: float) -> float | None:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if (isinstance(value, int) or not integer) and math.isfinite(value) and value >= minimum:
                return value
        kind = "a whole number" if integer else "a number"
        self.bad(path, f"`{path}` must be {kind}, {minimum:g} or more; it's `{_show(value)}`")
        return None

    def timeout(self, path: str, value: object) -> float | None:
        try:
            return timeout_seconds(value)
        except BadTimeout as e:
            self.bad(path, f"`{path}` {e.what}", e.help)
            return None

    def unknown(self, path: str, name: object, known: tuple[str, ...]) -> None:
        shown = name if isinstance(name, str) else _show(name)
        full = f"{path}.{shown}" if path else shown
        owner = f"`{path}`" if path else FRAMEWORK
        self.bad(full, f"unknown option `{full}`", did_you_mean(shown, known) or f"{owner} takes {one_of(known)}")


def parse(raw: object) -> Options:
    """The options, checked; every problem is reported at once."""
    if raw is None:
        return Options()
    if not isinstance(raw, dict):
        raise Problems([Problem(
            "the framework's options must be a map",
            WHERE,
            help="write them as `options: { language: c++20 }`",
        )])
    c = _Checker()
    values: dict[str, Any] = {}
    for name, value in raw.items():
        if name not in NAMES:
            c.unknown("", name, NAMES)
            continue
        if name == "language":
            values[name] = _language(c, value)
        elif name in ("sources", "program"):
            if value == AUTO:
                values[name] = None
            elif name == "sources":
                values[name] = c.strings(name, value, '["src/*.c", "main.c"]')
            elif isinstance(value, str) and value:
                values[name] = value
            else:
                c.bad(name, "`program` must be a file name, or `auto`", "write `program: main.cpp`")
        elif name == "interface":
            if value is None or (isinstance(value, str) and value):
                values[name] = value
            else:
                c.bad(name, "`interface` must be a file name", "write `interface: tests/interface.hpp`")
        elif name in ("flags", "link"):
            values[name] = c.strings(name, value, "[-Wall]" if name == "flags" else "[-lm]")
        elif name == "defaults":
            values[name] = _defaults(c, value)
        elif name in ("sanitizers", "leaks"):
            values[name] = c.choice(name, value, SANITIZERS if name == "sanitizers" else LEAKS)
        elif name == "warnings":
            values[name] = _warnings(c, value)
    if c.problems:
        raise Problems(c.problems)
    return Options(**{k: v for k, v in values.items() if k != "warnings" or v is not None})


def _language(c: _Checker, value: object) -> str | None:
    meant = LANGUAGE_NAMES.get(value.lower()) if isinstance(value, str) else None
    if meant is None:
        return c.choice("language", value, LANGUAGES)
    c.bad(
        "language", f"`language` can't be `{value}`", f"did you mean `{meant}`?",
        why=f"`language` takes a standard: {one_of(LANGUAGES)}",
    )
    return None


def _defaults(c: _Checker, value: object) -> Defaults | None:
    if not isinstance(value, dict):
        c.bad("defaults", "`defaults` must be a map", "write `defaults: { timeout: 2, memory_mb: 64 }`")
        return None
    found: dict[str, Any] = {}
    before = len(c.problems)
    for key, v in value.items():
        if key not in DEFAULT_NAMES:
            c.unknown("defaults", key, DEFAULT_NAMES)
            continue
        path = f"defaults.{key}"
        if key == "timeout":
            found[key] = c.timeout(path, v)
        else:
            found[key] = c.number(path, v, integer=True, minimum=1)
    if len(c.problems) > before:
        return None
    base = Defaults()
    return Defaults(
        timeout=found.get("timeout", base.timeout),
        memory_mb=int(found.get("memory_mb", base.memory_mb)),
        output_kb=int(found.get("output_kb", base.output_kb)),
        stack_mb=int(found.get("stack_mb", base.stack_mb)),
    )


def _warnings(c: _Checker, value: object) -> float | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        c.bad("warnings", "`warnings` must be a map", "write `warnings: { points: 2 }`")
        return None
    for key in value:
        if key != "points":
            c.unknown("warnings", key, ("points",))
    if "points" not in value:
        c.bad("warnings", "`warnings` must say what compiling cleanly is worth", "write `warnings: { points: 2 }`")
        return None
    points = c.number("warnings.points", value["points"], integer=False, minimum=0)
    return None if points is None else float(points)


def load(path: Path) -> Options:
    """The options pedagog wrote; a missing file (an image built before pedagog
    wrote one) is no options."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Options()
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        line = f", line {mark.line + 1}" if mark is not None else ""
        raise Problems([Problem(
            f"{path} isn't valid YAML{line}",
            str(path),
            why="pedagog copies `testing.framework.options` here; this file should never be malformed",
            help="upload the assignment again; if it persists, report it to pedagog's maintainers",
        )]) from e
    return parse(raw)
