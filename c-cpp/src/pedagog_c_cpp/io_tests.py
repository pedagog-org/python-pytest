"""Running I/O tests, and the Python API for special checks: the student's
program (``program`` fixture), its runs (``Run``) and the cases (``io_case``)."""

from __future__ import annotations

import importlib.util
import os
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any, Final

import pytest
from pedagog_pytest.markers import Expect, rubric, rubric_item
from pedagog_pytest.plugin import SCORE_KEY, SCORES_KEY
from pedagog_pytest.scoring import FULL, ExtraCredit, Rubric, Score, item, part

from . import compare, execute
from .cases import DEFAULT, IO_DIR, Case, Default, IoTest, Node, Settings
from .execute import ProgramFailed, Run

if TYPE_CHECKING:
    from .plugin import State

NO_PROGRAM: Final = (
    "error: none of your files defines `main`, and the tests run your program\n"
    "  = help: write `int main(void)` (C) or `int main()` (C++) in one of your files"
)


class NoProgram(Exception):
    pass


@dataclass(frozen=True)
class IoCase:
    """A case's input and expected output, as bytes (``expected`` is ``None``
    when it has no ``.out``)."""

    name: str
    input: bytes
    expected: bytes | None


def _read(case: Case) -> IoCase:
    return IoCase(case.name, case.input.read_bytes(), case.expected.read_bytes() if case.expected else None)


def run_program(
    state: State,
    *,
    stdin: bytes | int | None = None,
    args: list[str] | tuple[str, ...] = (),
    timeout: float | None | Default = DEFAULT,
    memory_mb: int | None = None,
    build: str | None = None,
) -> Run:
    """Run the student's program once, in a fresh folder, with nothing from an
    earlier run still alive. ``timeout=None``: no time limit."""
    options = state.options
    variant = build or state.builder.default
    built = state.build(variant)
    if built.program is None:
        raise NoProgram(NO_PROGRAM)
    seconds = options.defaults.timeout if isinstance(timeout, Default) else timeout
    if seconds is not None and not seconds > 0:
        raise ValueError(
            f"error: `program.run(timeout=...)` must be more than 0 seconds; it's `{seconds!r}`\n"
            "  = help: write a number of seconds, like `timeout=2`, or `timeout=None` for no time limit"
        )
    memory = memory_mb or options.defaults.memory_mb
    limits = execute.limits(variant, seconds, memory, options.defaults.stack_mb, options.defaults.output_kb)
    env = execute.environment(variant, options.sanitizers, options.leaks, memory)
    if state.sweeps:
        state.runner.sweep()
    cwd = state.next_case()
    try:
        result = state.runner.exec(
            [os.path.relpath(built.program, cwd), *args], cwd=cwd, env=env, stdin=stdin, limits=limits,
            collect=[execute.SANITIZER_LOG],
        )
    finally:
        state.runner.remove(cwd)
    return execute.interpret(result, limits, str(state.builder.code), options.sanitizers, options.leaks)


class Program:
    """The student's program, for special checks (the ``program`` fixture)."""

    def __init__(self, state: State) -> None:
        self._state = state

    def run(
        self,
        stdin: bytes | str = b"",
        args: list[str] | tuple[str, ...] = (),
        timeout: float | None | Default = DEFAULT,
        memory_mb: int | None = None,
        build: str | None = None,
    ) -> Run:
        """``timeout`` and ``memory_mb`` default to the framework's
        ``defaults``; ``timeout=None`` runs with no time limit; ``build`` is
        ``sanitized`` or ``optimized``."""
        data = stdin.encode() if isinstance(stdin, str) else stdin
        return run_program(self._state, stdin=data, args=args, timeout=timeout, memory_mb=memory_mb, build=build)


def io_case(name: str) -> IoCase:
    """A case from ``tests/io/`` by name (its path there, without ``.in``)."""
    from .plugin import active

    io_dir = active().tests / IO_DIR
    path = io_dir / f"{name}.in"
    if not path.is_file():
        names = sorted(p.relative_to(io_dir).with_suffix("").as_posix() for p in io_dir.rglob("*.in"))
        raise LookupError(f"no I/O case `{name}` in tests/{IO_DIR}/ (there are: {', '.join(names) or 'none'})")
    out = path.with_suffix(".out")
    return _read(Case(name, path, out if out.is_file() else None))


Check = Callable[[IoCase, Run], Any]
_CHECKS: dict[Path, ModuleType] = {}


def _python_check(io_dir: Path, spec: str) -> Check:
    file, _, func = spec.partition("::")
    path = (io_dir / file).resolve()
    module = _CHECKS.get(path)
    if module is None:
        loader = importlib.util.spec_from_file_location(f"pedagog_io_check_{len(_CHECKS)}_{path.stem}", path)
        assert loader is not None and loader.loader is not None
        module = importlib.util.module_from_spec(loader)
        sys.modules[loader.name] = module
        loader.loader.exec_module(module)
        _CHECKS[path] = module
    found = getattr(module, func, None)
    if not callable(found):
        raise TypeError(f"{file} has no function `{func}` (named in cases.yaml's `compare: {spec}`)")
    return found  # type: ignore[no-any-return]


def judge(io_dir: Path, case: Case, settings: Settings, run: Run) -> None:
    """Raise if the run doesn't pass the case: ``ProgramFailed`` for crashes and
    limits (shown as feedback), ``Failed`` for wrong output (shown in the error,
    which says what was expected)."""
    if run.problem is not None:
        raise ProgramFailed(run.problem)
    if settings.exit_code is not None and run.exit_code != settings.exit_code:
        raise ProgramFailed(f"it exited with code {run.exit_code}, not {settings.exit_code}")
    comparator = compare.named(settings.compare)
    if comparator is not None:
        assert case.expected is not None
        difference = comparator(run.stdout, case.expected.read_bytes())
        if difference is not None:
            pytest.fail(difference, pytrace=False)
        return
    verdict = _python_check(io_dir, settings.compare)(_read(case), run)
    if verdict is True:
        return
    if isinstance(verdict, str):
        raise AssertionError(verdict)
    if verdict is False:
        raise AssertionError("the output isn't right")
    raise TypeError(f"`{settings.compare}` returned {verdict!r}; return True, or a message saying what's wrong")


_SLUG = re.compile(r"[^A-Za-z0-9]+")


def _clamp(value: tuple[Any, Any] | None) -> Any:
    if value is None:
        return None
    return tuple(FULL if b == "full" else b for b in value)


def rubric_class(name: str, nodes: list[Node]) -> type[Rubric]:
    """A Rubric subclass for a test's items and parts, as if written in Python."""
    attrs: dict[str, Any] = {}
    for i, node in enumerate(nodes):
        common: dict[str, Any] = dict(
            id=node.id, clamp=_clamp(node.clamp), extra_credit=ExtraCredit(node.extra_credit),
            score=node.score, feedback=node.feedback,
        )
        if node.part:
            sub = rubric_class(f"{name}_{i}", node.children)
            attrs[f"n{i}"] = part(node.name, points=node.points, worth=node.worth, rubric=sub, **common)
        else:
            attrs[f"n{i}"] = item(node.name, node.points, **common)
    return type(f"Io_{_SLUG.sub('_', name)}", (Rubric,), attrs)


class IoItem(pytest.Item):
    """One I/O test: its cases, each a check step."""

    def __init__(self, *, spec: IoTest, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.spec = spec
        if spec.number is not None:
            self.add_marker(pytest.mark.pedagog_number(spec.number))
        if spec.visibility is not None:
            self.add_marker(pytest.mark.pedagog_visibility(**spec.visibility))
        if spec.expect is not None:
            self.add_marker(pytest.mark.pedagog_solution_expect(Expect(spec.expect)))
        # Each case has its own time limit, enforced by the runner.
        self.add_marker(pytest.mark.pedagog_timeout(0.0))
        if spec.children:
            self.add_marker(rubric(rubric_class(spec.name, spec.children), id=spec.id, name=spec.name))
        elif spec.scored:
            self.add_marker(rubric_item(
                spec.name, spec.points, id=spec.id, clamp=_clamp(spec.clamp),
                extra_credit=ExtraCredit(spec.extra_credit),
            ))

    def runtest(self) -> None:
        from .plugin import state

        run = state(self.config)
        many = len(self.spec.all_cases()) > 1
        if self.spec.children:
            for score, node in zip(self.stash[SCORES_KEY].items(), self.spec.children):
                self._node(run, score, node, many)
        elif self.spec.scored:
            self._cases(run, self.stash[SCORE_KEY], self.spec.cases, self.spec.points, self.spec.scoring,
                        self.spec.settings, many)
        else:
            failures = []
            for case in self.spec.cases:
                try:
                    self._case(run, case, self.spec.settings, many)
                except (AssertionError, pytest.fail.Exception) as e:
                    failures.append(str(e))
            if failures:
                pytest.fail("\n\n".join(failures), pytrace=False)

    def _node(self, run: State, score: Score, node: Node, many: bool) -> None:
        if node.cases:
            self._cases(run, score, node.cases, node.points, node.scoring, node.settings, many)
        for child_score, child in zip(score.children, node.children):
            self._node(run, child_score, child, many)

    def _cases(self, run: State, score: Score, cases: list[Case], points: float, scoring: str,
               settings: Settings, many: bool) -> None:
        for case in cases:
            share = FULL if scoring == "all" else points / len(cases)
            with score.check(points=share, reason=case.name):
                self._case(run, case, settings, many)

    def _case(self, run: State, case: Case, settings: Settings, many: bool) -> None:
        with open(case.input, "rb") as stdin:
            result = run_program(
                run, stdin=stdin.fileno(), args=settings.args, timeout=settings.timeout,
                memory_mb=settings.memory_mb, build=settings.build,
            )
        out = result.stdout.decode("utf-8", errors="replace")
        if many:
            print(f"--- {case.name} ---")
        if out:
            print(out, end="" if out.endswith("\n") else "\n")
        for label, text in (("sanitizers", result.sanitizer_report), ("leaks", result.leaks)):
            if text and result.problem is None:
                print(f"[{label}] {text}")
        try:
            judge(run.tests / IO_DIR, case, settings, result)
        except ProgramFailed as e:
            raise ProgramFailed(f"{case.name}: {e}" if many else str(e)) from None
        except pytest.fail.Exception as e:
            pytest.fail(f"{case.name}: {e.msg}" if many else str(e.msg), pytrace=False)

    def repr_failure(self, excinfo: pytest.ExceptionInfo[BaseException], style: Any = None) -> str:
        return str(excinfo.value)

    def reportinfo(self) -> tuple[Path, int, str]:
        return self.path, 0, self.name


class IoDir(pytest.Directory):
    """``tests/io/``: one item per I/O test; its Python checks aren't tests."""

    def collect(self) -> list[IoItem]:
        from .plugin import state

        return [IoItem.from_parent(self, name=spec.name, spec=spec) for spec in state(self.config).io_tests]
