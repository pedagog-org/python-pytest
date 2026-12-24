"""I/O tests: the cases in ``tests/io/`` (every ``NAME.in``, with its
``NAME.out``) and the optional ``cases.yaml`` that groups them into tests,
checked for mistakes before anything runs."""

from __future__ import annotations

import fnmatch
import math
import re
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path
from typing import Any, Final, Literal

import yaml

from . import compare
from .errors import Problem, Problems, did_you_mean, one_of
from .options import BadTimeout, timeout_seconds

IO_DIR: Final = "io"
CASES_FILE: Final = "cases.yaml"
WHERE: Final = f"tests/{IO_DIR}/{CASES_FILE}"
BUILDS: Final = ("sanitized", "optimized")
SCORING: Final = ("each", "all")
LEVELS: Final = ("visible", "hidden", "after_end", "after_publish")
PARTS: Final = ("score", "feedback", "stdout", "error", "name")
EXTRA_CREDIT: Final = {"none": "none", "bonus": "bonus", "attempted_work": "attempted-work",
                       "attempted-work": "attempted-work"}

SETTING_KEYS: Final = ("compare", "timeout", "memory_mb", "build", "exit_code", "args")
NODE_KEYS: Final = ("name", "id", "cases", "points", "scoring", "clamp", "extra_credit", "score", "feedback",
                    *SETTING_KEYS)
PART_KEYS: Final = (*NODE_KEYS, "worth", "items", "parts")
TEST_KEYS: Final = ("name", "id", "number", "cases", "points", "visibility", "expect", "scoring", "clamp",
                    "extra_credit", "items", "parts", *SETTING_KEYS)


class Default(Enum):
    DEFAULT = "default"


# A setting left to the framework's `defaults` (where None would mean "none").
DEFAULT: Final = Default.DEFAULT


@dataclass(frozen=True)
class Case:
    name: str
    input: Path
    expected: Path | None


@dataclass(frozen=True)
class Settings:
    """How a case runs and is judged; ``None`` means the framework's default,
    except for ``timeout``, where it means no time limit."""

    compare: str = "lines"
    timeout: float | None | Literal[Default.DEFAULT] = DEFAULT
    memory_mb: int | None = None
    build: str | None = None
    exit_code: int | None = 0  # None: any
    args: tuple[str, ...] = ()


@dataclass
class Node:
    """A rubric item or part, with the cases it scores."""

    id: str
    name: str
    points: float = 0.0
    worth: float | None = None
    clamp: tuple[Any, Any] | None = (0.0, "full")
    extra_credit: str = "none"
    score: str | None = None
    feedback: str | None = None
    scoring: str = "each"
    settings: Settings = field(default_factory=Settings)
    cases: list[Case] = field(default_factory=list)
    children: list[Node] = field(default_factory=list)
    part: bool = False


@dataclass
class IoTest:
    name: str
    id: str | None = None
    number: str | None = None
    visibility: dict[str, str] | None = None
    expect: str | None = None
    points: float = 0.0
    clamp: tuple[Any, Any] | None = (0.0, "full")
    extra_credit: str = "none"
    scoring: str = "each"
    settings: Settings = field(default_factory=Settings)
    cases: list[Case] = field(default_factory=list)
    # A rubric: the test's items and parts (cases then live on them).
    children: list[Node] = field(default_factory=list)

    @property
    def scored(self) -> bool:
        return bool(self.children) or self.points > 0 or self.extra_credit != "none"

    def all_cases(self) -> list[Case]:
        found: list[Case] = list(self.cases)
        stack = list(self.children)
        while stack:
            node = stack.pop(0)
            found.extend(node.cases)
            stack[:0] = node.children
        return found


def discover(io_dir: Path) -> tuple[list[Case], list[Problem]]:
    """Every ``.in`` under the folder is a case; its ``.out`` may be missing
    only for a Python comparator, which ``plan`` checks."""
    problems: list[Problem] = []
    cases = []
    for path in sorted(io_dir.rglob("*.in")):
        name = path.relative_to(io_dir).with_suffix("").as_posix()
        out = path.with_suffix(".out")
        cases.append(Case(name, path, out if out.is_file() else None))
    for out in sorted(io_dir.rglob("*.out")):
        if not out.with_suffix(".in").is_file():
            rel = out.relative_to(io_dir).as_posix()
            problems.append(Problem(
                f"`{rel}` has no input file",
                f"tests/{IO_DIR}/{rel}",
                help=f"add `{Path(rel).with_suffix('.in').as_posix()}` (empty for a program that reads nothing)",
            ))
    return cases, problems


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "item"


class _Parser:
    def __init__(self, cases: list[Case], io_dir: Path) -> None:
        self.cases = cases
        self.io_dir = io_dir
        self.problems: list[Problem] = []

    def bad(self, where: str, what: str, help: str | None = None, why: str | None = None) -> None:
        self.problems.append(Problem(what, f"{WHERE}: {where}" if where else WHERE, why, help))

    def keys(self, where: str, raw: dict[str, Any], known: tuple[str, ...]) -> None:
        for key in raw:
            if key not in known:
                hint = did_you_mean(str(key), known)
                self.bad(f"{where}.{key}" if where else str(key), f"unknown key `{key}`", hint or f"use {one_of(known)}")

    def number(self, where: str, value: object, *, integer: bool = False, minimum: float = 0) -> Any:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if (isinstance(value, int) or not integer) and math.isfinite(value) and value >= minimum:
                return value
        kind = "a whole number" if integer else "a number"
        self.bad(where, f"`{where.rsplit('.', 1)[-1]}` must be {kind}, {minimum:g} or more; it's `{value}`")
        return None

    def choice(self, where: str, value: object, choices: tuple[str, ...]) -> str | None:
        if isinstance(value, str) and value in choices:
            return value
        hint = did_you_mean(value, choices) if isinstance(value, str) else None
        self.bad(where, f"`{where.rsplit('.', 1)[-1]}` can't be `{value}`", hint or f"write one of {one_of(choices)}")
        return None

    def settings(self, where: str, raw: dict[str, Any], base: Settings) -> Settings:
        s = base
        if "compare" in raw:
            spec = raw["compare"]
            if not isinstance(spec, str) or not self.comparator_ok(f"{where}.compare", spec):
                if not isinstance(spec, str):
                    self.bad(f"{where}.compare", "`compare` must be text", "write `compare: tokens`")
            else:
                s = replace(s, compare=spec)
        if "timeout" in raw:
            try:
                s = replace(s, timeout=timeout_seconds(raw["timeout"]))
            except BadTimeout as e:
                self.bad(f"{where}.timeout", f"`timeout` {e.what}", e.help)
        if "memory_mb" in raw:
            s = replace(s, memory_mb=self.number(f"{where}.memory_mb", raw["memory_mb"], integer=True, minimum=1))
        if "build" in raw:
            if raw["build"] == "valgrind":
                self.bad(f"{where}.build", "`build: valgrind` isn't available yet",
                         "use `sanitized` (the default) or `optimized`")
            else:
                s = replace(s, build=self.choice(f"{where}.build", raw["build"], BUILDS))
        if "exit_code" in raw:
            code = raw["exit_code"]
            if code == "any":
                s = replace(s, exit_code=None)
            elif isinstance(code, int) and not isinstance(code, bool) and 0 <= code <= 255:
                s = replace(s, exit_code=code)
            else:
                self.bad(f"{where}.exit_code", f"`exit_code` can't be `{code}`", "write a code from 0 to 255, or `any`")
        if "args" in raw:
            args = raw["args"]
            if isinstance(args, list) and all(isinstance(a, (str, int, float)) and not isinstance(a, bool) for a in args):
                s = replace(s, args=tuple(str(a) for a in args))
            else:
                self.bad(f"{where}.args", "`args` must be a list of arguments", "write `args: [--verbose, 3]`")
        return s

    def comparator_ok(self, where: str, spec: str) -> bool:
        if compare.named(spec) is not None:
            return True
        file, sep, func = spec.partition("::")
        if sep and file.endswith(".py") and func.isidentifier():
            if not (self.io_dir / file).is_file():
                self.bad(where, f"the check `{spec}` names a file that isn't there",
                         f"put `{file}` in tests/{IO_DIR}/, next to {CASES_FILE}")
                return False
            return True
        hint = did_you_mean(spec, ("exact", "lines", "tokens"))
        self.bad(where, f"unknown comparison `{spec}`",
                 hint or "use `exact`, `lines`, `tokens`, `float(1e-6)`, or a Python check like `check.py::check`")
        return False

    def matched(self, where: str, raw: object) -> list[Case]:
        patterns = [raw] if isinstance(raw, str) else raw
        if not (isinstance(patterns, list) and patterns and all(isinstance(p, str) and p for p in patterns)):
            self.bad(where, "`cases` must be a glob or a list of globs", 'write `cases: "hidden/*"`')
            return []
        found: list[Case] = []
        for pattern in patterns:
            hits = [c for c in self.cases if fnmatch.fnmatchcase(c.name, pattern)]
            if not hits:
                names = [c.name for c in self.cases]
                hint = did_you_mean(pattern, names)
                shown = ", ".join(f"`{n}`" for n in names[:10]) + (", …" if len(names) > 10 else "")
                self.bad(where, f"`{pattern}` matches no case", hint,
                         why=f"the cases are {shown}" if names else f"tests/{IO_DIR}/ has no .in files")
            found.extend(c for c in hits if c not in found)
        return found

    def common(self, where: str, raw: dict[str, Any], target: Any) -> None:
        if "points" in raw:
            target.points = float(self.number(f"{where}.points", raw["points"]) or 0)
        if "scoring" in raw:
            target.scoring = self.choice(f"{where}.scoring", raw["scoring"], SCORING) or "each"
        if "extra_credit" in raw:
            value = raw["extra_credit"]
            target.extra_credit = EXTRA_CREDIT.get(value, "none") if isinstance(value, str) else "none"
            if value not in EXTRA_CREDIT:
                self.choice(f"{where}.extra_credit", value, ("none", "bonus", "attempted_work"))
        if "clamp" in raw:
            target.clamp = self.clamp(f"{where}.clamp", raw["clamp"])

    def clamp(self, where: str, value: object) -> tuple[Any, Any] | None:
        if value is None:
            return None
        if isinstance(value, list) and len(value) == 2:
            bounds: list[float | str | None] = []
            for b in value:
                if b is None or b == "unbounded":
                    bounds.append(None)
                elif b == "full":
                    bounds.append("full")
                elif isinstance(b, (int, float)) and not isinstance(b, bool) and math.isfinite(b):
                    bounds.append(float(b))
                else:
                    break
            else:
                return (bounds[0], bounds[1])
        self.bad(where, f"`clamp` can't be `{value}`",
                 "write `clamp: [low, high]` with numbers, `full` or `unbounded`, like `clamp: [unbounded, 0]`")
        return (0.0, "full")

    def visibility(self, where: str, value: object) -> dict[str, str] | None:
        if isinstance(value, str):
            level = self.choice(where, value, LEVELS)
            return dict.fromkeys(PARTS, level) if level else None
        if isinstance(value, dict):
            found = {"score": "visible", "feedback": "visible", "stdout": "visible", "error": "after_end",
                     "name": "visible"}
            for part, level in value.items():
                if part not in PARTS:
                    hint = did_you_mean(str(part), PARTS)
                    self.bad(f"{where}.{part}", f"unknown part `{part}`", hint or f"use {one_of(PARTS)}")
                    continue
                checked = self.choice(f"{where}.{part}", level, LEVELS)
                if checked:
                    found[part] = checked
            return found
        self.bad(where, "`visibility` must be a level or a map of parts",
                 "write `visibility: after_end` or `visibility: { error: hidden }`")
        return None

    def node(self, where: str, raw: object, base: Settings, part: bool, index: int) -> Node | None:
        if not isinstance(raw, dict):
            self.bad(where, "each item must be a map", "write `- { name: samples, cases: \"sample*\", points: 1 }`")
            return None
        self.keys(where, raw, PART_KEYS if part else NODE_KEYS)
        name = raw.get("name")
        if not isinstance(name, str) or not name.strip():
            self.bad(where, f"this {'part' if part else 'item'} has no `name`", "write `name: judge data`")
            name = f"item {index + 1}"
        node = Node(id=str(raw.get("id") or _slug(name)), name=name, part=part)
        self.common(where, raw, node)
        node.settings = self.settings(where, raw, base)
        if "worth" in raw:
            node.worth = self.number(f"{where}.worth", raw["worth"])
        if "score" in raw:
            node.score = self.choice(f"{where}.score", raw["score"], LEVELS)
        if "feedback" in raw:
            node.feedback = self.choice(f"{where}.feedback", raw["feedback"], LEVELS)
        if "cases" in raw:
            node.cases = self.matched(f"{where}.cases", raw["cases"])
        if part:
            node.children = self.nodes(where, raw, node.settings)
            if not node.children:
                self.bad(where, f"the part `{name}` has no items or parts",
                         "add `items:`, or make it an item if it only has cases")
        elif not node.cases:
            self.bad(where, f"`{name}` has no cases", 'add `cases: "glob"`')
        return node

    def nodes(self, where: str, raw: dict[str, Any], base: Settings) -> list[Node]:
        found: list[Node] = []
        for key, part in (("items", False), ("parts", True)):
            entries = raw.get(key, [])
            if not isinstance(entries, list):
                self.bad(f"{where}.{key}", f"`{key}` must be a list")
                continue
            for i, entry in enumerate(entries):
                n = self.node(f"{where}.{key}[{i}]", entry, base, part, i)
                if n is not None:
                    found.append(n)
        ids = [n.id for n in found]
        for dup in sorted({i for i in ids if ids.count(i) > 1}):
            self.bad(where, f"two items or parts have the id `{dup}`", "give one an `id:` of its own")
        return found

    def test(self, where: str, raw: object, base: Settings) -> list[IoTest]:
        if not isinstance(raw, dict):
            self.bad(where, "each test must be a map", 'write `- { cases: "basic*", points: 1 }`')
            return []
        self.keys(where, raw, TEST_KEYS)
        spec = IoTest(name="")
        self.common(where, raw, spec)
        spec.settings = self.settings(where, raw, base)
        if "id" in raw:
            spec.id = str(raw["id"])
        if "number" in raw:
            spec.number = str(raw["number"])
        if "visibility" in raw:
            spec.visibility = self.visibility(f"{where}.visibility", raw["visibility"])
        if "expect" in raw:
            spec.expect = self.choice(f"{where}.expect", raw["expect"], ("pass", "fail"))
        spec.children = self.nodes(where, raw, spec.settings)
        name = raw.get("name")
        if spec.children:
            if "cases" in raw or "points" in raw:
                self.bad(where, "a test with `items` or `parts` takes its cases and points from them",
                         "move `cases` and `points` into the items")
            if not isinstance(name, str):
                self.bad(where, "a test with items needs a `name`", "write `name: Contest problem`")
                return []
            spec.name = name
            return [spec]
        if "cases" not in raw:
            self.bad(where, "this test has no `cases`", 'write `cases: "basic*"`')
            return []
        cases = self.matched(f"{where}.cases", raw["cases"])
        if isinstance(name, str) and "{case}" not in name:
            spec.name = name
            spec.cases = cases
            return [spec]
        # One test per case, named after it.
        tests = []
        for case in cases:
            one = replace(spec, cases=[case], name=(name or "io[{case}]").replace("{case}", case.name))
            if spec.id is not None:
                one.id = f"{spec.id}[{case.name}]"
            tests.append(one)
        return tests


def plan(tests_dir: Path) -> list[IoTest]:
    """The I/O tests, or ``Problems`` with everything wrong in them."""
    io_dir = tests_dir / IO_DIR
    cases, problems = discover(io_dir)
    parser = _Parser(cases, io_dir)
    parser.problems.extend(problems)
    path = io_dir / CASES_FILE
    if not path.is_file():
        tests = [IoTest(name=f"io[{c.name}]", cases=[c]) for c in cases]
    else:
        tests = _from_file(parser, path)
    for test in tests:
        for case in test.all_cases():
            if case.expected is None:
                settings = _settings_for(test, case)
                if compare.named(settings.compare) is not None:
                    parser.problems.append(Problem(
                        f"the case `{case.name}` has no expected output",
                        f"tests/{IO_DIR}/{case.name}.in",
                        help=f"add `{case.name}.out`, or judge it with a Python check (`compare: check.py::check`)",
                    ))
    names = [t.name for t in tests]
    for dup in sorted({n for n in names if names.count(n) > 1}):
        parser.bad("tests", f"two tests are named `{dup}`", "give one a different `name`")
    if parser.problems:
        raise Problems(_unique(parser.problems))
    return tests


def _unique(problems: list[Problem]) -> list[Problem]:
    seen: list[Problem] = []
    for p in problems:
        if p not in seen:
            seen.append(p)
    return seen


def _settings_for(test: IoTest, case: Case) -> Settings:
    stack = list(test.children)
    while stack:
        node = stack.pop(0)
        if case in node.cases:
            return node.settings
        stack[:0] = node.children
    return test.settings


def _from_file(parser: _Parser, path: Path) -> list[IoTest]:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        line = f", line {mark.line + 1}" if mark is not None else ""
        problem = getattr(e, "problem", None) or "it isn't valid YAML"
        parser.problems.append(Problem(f"{CASES_FILE} isn't valid YAML{line}: {problem}", WHERE))
        return []
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        parser.bad("", f"{CASES_FILE} must be a map with `tests:`", 'write `tests:\n  - cases: "*"`')
        return []
    parser.keys("", raw, ("defaults", "tests"))
    base = Settings()
    defaults = raw.get("defaults", {})
    if isinstance(defaults, dict):
        parser.keys("defaults", defaults, SETTING_KEYS)
        base = parser.settings("defaults", defaults, base)
    else:
        parser.bad("defaults", "`defaults` must be a map", "write `defaults: { compare: tokens }`")
    entries = raw.get("tests")
    if not isinstance(entries, list):
        parser.bad("tests", "`tests` must be a list of tests", 'write `tests:\n  - cases: "*"`')
        return []
    tests: list[IoTest] = []
    for i, entry in enumerate(entries):
        tests.extend(parser.test(f"tests[{i}]", entry, base))
    return tests
