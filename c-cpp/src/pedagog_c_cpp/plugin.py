"""pytest plugin for C and C++ assignments, loaded by the c-cpp launcher
(``-p pedagog_c_cpp.plugin``) next to pedagog-pytest's own plugin.

Before any test is collected, the tests are checked (I/O cases and
``cases.yaml``) and the code under test is built; if either fails, the run is
an error saying why, and nothing runs.
"""

from __future__ import annotations

import itertools
import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Final

import pytest
from pedagog_pytest.markers import rubric_item
from pedagog_pytest.plugin import SCORE_KEY

from . import cases, diagnostics
from .build import Builder, BuildError, Built
from .errors import Problems
from .io_tests import NO_PROGRAM, IoDir, Program
from .options import OPTIONS_ENV, ROOT_ENV, RUNNER_ENV, SWEEP_ENV, Options
from .runner.client import Runner

OPTIONS_KEY: Final = pytest.StashKey[Options]()
STATE_KEY: Final = pytest.StashKey["State"]()
COMPILES_CLEANLY: Final = "Compiles cleanly"
UNIT_DIR: Final = "unit"
NOT_YOUR_CODE: Final = "The tests couldn't run because of a problem in the tests, not in your code."


class State:
    """The run's runner and builds (present only under the launcher)."""

    def __init__(self, options: Options, runner: Runner, root: Path, tests: Path, sweeps: bool) -> None:
        self.options = options
        self.runner = runner
        self.root = root
        self.tests = tests
        # Kill what's left of the last case before each run (the launcher's runner only).
        self.sweeps = sweeps
        self.builder = Builder(runner, root, options)
        self.failure: BuildError | None = None
        self.io_tests: list[cases.IoTest] = []
        self._cases = itertools.count(1)

    def build(self, variant: str | None = None) -> Built:
        return self.builder.build(variant or self.builder.default)

    def next_case(self) -> str:
        """A fresh folder (under the runner's) for one run of the program."""
        return f"cases/{next(self._cases)}"


_ACTIVE: State | None = None


def active() -> State:
    if _ACTIVE is None:
        raise RuntimeError(f"no c-cpp run is active: run the tests with pedagog's run-tests ({RUNNER_ENV})")
    return _ACTIVE


def pytest_configure(config: pytest.Config) -> None:
    text = os.environ.get(OPTIONS_ENV)
    config.stash[OPTIONS_KEY] = Options.from_json(text) if text else Options()
    sock, root = os.environ.get(RUNNER_ENV), os.environ.get(ROOT_ENV)
    if sock and root:
        global _ACTIVE
        _ACTIVE = config.stash[STATE_KEY] = State(
            config.stash[OPTIONS_KEY], Runner(sock), Path(root), config.rootpath, os.environ.get(SWEEP_ENV) == "1",
        )


def pytest_unconfigure(config: pytest.Config) -> None:
    global _ACTIVE
    if _ACTIVE is config.stash.get(STATE_KEY, None):
        _ACTIVE = None


def options(config: pytest.Config) -> Options:
    return config.stash[OPTIONS_KEY]


def runner(config: pytest.Config) -> Runner:
    """The runner server the launcher started."""
    path = os.environ.get(RUNNER_ENV)
    if not path:
        raise pytest.UsageError(f"{RUNNER_ENV} isn't set: run the tests with pedagog's run-tests")
    return Runner(path)


def state(config: pytest.Config) -> State:
    found = config.stash.get(STATE_KEY, None)
    if found is None:
        raise pytest.UsageError(f"{RUNNER_ENV} and {ROOT_ENV} aren't set: run the tests with pedagog's run-tests")
    return found


@pytest.fixture
def program(request: pytest.FixtureRequest) -> Program:
    """The student's program: ``program.run(stdin=..., args=[...], timeout=2)``."""
    run = state(request.config)
    if run.build().program is None:
        pytest.fail(NO_PROGRAM, pytrace=False)
    return Program(run)


def _check_tests(run: State) -> None:
    """Mistakes in the tests themselves, before anything compiles."""
    if (run.tests / UNIT_DIR).is_dir():
        message = (
            f"error: `tests/{UNIT_DIR}/` holds unit tests, which c-cpp:1 doesn't run yet\n"
            f"  = help: test through the program for now: I/O tests in `tests/{cases.IO_DIR}/`, "
            "or Python checks in `tests/test_*.py` with the `program` fixture"
        )
        raise BuildError(message, NOT_YOUR_CODE)
    if (run.tests / cases.IO_DIR).is_dir():
        try:
            run.io_tests = cases.plan(run.tests)
        except Problems as e:
            raise BuildError(e.render(), NOT_YOUR_CODE) from e


def _run_error(config: pytest.Config, error: BuildError) -> None:
    """The run can't go on: say why, for staff and for the student."""
    recorder: Any = config.pluginmanager.get_plugin("pedagog-results")
    if recorder is not None:
        recorder.collection_errors.append(error.staff)
        recorder.collection_errors_sanitized.append(error.student)


class Tests(pytest.Dir):  # type: ignore[misc]  # Dir is final only to type checkers
    """The tests folder: built code first, then "Compiles cleanly", then the rest."""

    def collect(self) -> Iterable[pytest.Item | pytest.Collector]:
        run = state(self.config)
        try:
            _check_tests(run)
            built = run.build()
            if run.io_tests and built.program is None:
                raise BuildError(NO_PROGRAM, NO_PROGRAM)
        except BuildError as e:
            run.failure = e
            _run_error(self.config, e)
            return []
        found: list[pytest.Item | pytest.Collector] = []
        if run.options.warnings is not None:
            found.append(CompilesCleanly.from_parent(self, name=COMPILES_CLEANLY, points=run.options.warnings))
        found.extend(super().collect())
        return found


@pytest.hookimpl(tryfirst=True)
def pytest_collect_directory(path: Path, parent: pytest.Collector) -> pytest.Collector | None:
    config = parent.config
    if STATE_KEY not in config.stash:
        return None
    if isinstance(parent, pytest.Session) and path == config.rootpath:
        return Tests.from_parent(parent, path=path)
    if path == config.rootpath / cases.IO_DIR:
        return IoDir.from_parent(parent, path=path)
    return None


class CheckFailed(Exception):
    """A check of the student's code failed; the message says what, for them."""


class CompilesCleanly(pytest.Item):
    """Passes when the code under test compiles without warnings."""

    def __init__(self, *, points: float, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        if points > 0:
            self.add_marker(rubric_item(COMPILES_CLEANLY, points, id="compiles-cleanly"))

    def runtest(self) -> None:
        run = state(self.config)
        warnings = run.build().warnings
        text = ""
        if warnings:
            n = len(warnings)
            text = f"{n} warning{'s' if n > 1 else ''}:\n" + diagnostics.render_all(warnings, run.builder.code)
        score = self.stash.get(SCORE_KEY, None)
        if score is None:
            if warnings:
                raise CheckFailed(text)
            return
        with score.check(reason="no warnings"):
            if warnings:
                raise AssertionError(text)

    def repr_failure(self, excinfo: pytest.ExceptionInfo[BaseException], style: Any = None) -> str:
        return str(excinfo.value)

    def reportinfo(self) -> tuple[Path, int, str]:
        return self.path, 0, self.name


def pytest_terminal_summary(terminalreporter: Any, config: pytest.Config) -> None:
    found = config.stash.get(STATE_KEY, None)
    if found is not None and found.failure is not None:
        terminalreporter.write_sep("=", "the code under test didn't build")
        terminalreporter.write_line(found.failure.staff)
