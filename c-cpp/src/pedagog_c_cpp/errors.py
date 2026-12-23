"""Errors for authors and students, in rustc's shape: what's wrong, where, why
(when it isn't obvious), and a ``help:`` line with a concrete fix."""

from __future__ import annotations

import difflib
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Problem:
    what: str
    where: str | None = None
    why: str | None = None
    help: str | None = None

    def render(self) -> str:
        lines = [f"error: {self.what}"]
        if self.where:
            lines.append(f"  --> {self.where}")
        if self.why:
            lines.append(f"  = note: {self.why}")
        if self.help:
            lines.append(f"  = help: {self.help}")
        return "\n".join(lines)


class Problems(Exception):
    """One or more problems, all reported at once."""

    def __init__(self, problems: Iterable[Problem]) -> None:
        self.problems = list(problems)
        super().__init__(self.render())

    def render(self) -> str:
        return "\n\n".join(p.render() for p in self.problems)


def closest(word: str, choices: Iterable[str]) -> str | None:
    found = difflib.get_close_matches(word, list(choices), n=1, cutoff=0.6)
    return found[0] if found else None


def did_you_mean(word: str, choices: Iterable[str]) -> str | None:
    """``did you mean `x`?``, or ``None`` when nothing is close."""
    match = closest(word, choices)
    return f"did you mean `{match}`?" if match else None


def one_of(choices: Iterable[str]) -> str:
    names = [f"`{c}`" for c in choices]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" or {names[-1]}"
