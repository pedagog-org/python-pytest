"""pytest plugin for C and C++ assignments, loaded by the c-cpp launcher
(``-p pedagog_c_cpp.plugin``) next to pedagog-pytest's own plugin."""

from __future__ import annotations

import os
from typing import Final

import pytest

from .options import OPTIONS_ENV, RUNNER_ENV, Options
from .runner.client import Runner

OPTIONS_KEY: Final = pytest.StashKey[Options]()


def pytest_configure(config: pytest.Config) -> None:
    text = os.environ.get(OPTIONS_ENV)
    config.stash[OPTIONS_KEY] = Options.from_json(text) if text else Options()


def options(config: pytest.Config) -> Options:
    return config.stash[OPTIONS_KEY]


def runner(config: pytest.Config) -> Runner:
    """The runner server the launcher started."""
    path = os.environ.get(RUNNER_ENV)
    if not path:
        raise pytest.UsageError(f"{RUNNER_ENV} isn't set: run the tests with pedagog's run-tests")
    return Runner(path)
