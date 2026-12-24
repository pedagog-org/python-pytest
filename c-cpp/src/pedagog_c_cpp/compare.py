"""Comparing what a program printed with what it should have: ``exact``,
``lines``, ``tokens`` and ``float(tol)``. Each returns ``None`` when they
match, else what differs, in a few lines for the student."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from typing import Final

Comparator = Callable[[bytes, bytes], "str | None"]

# Long lines are cut when shown.
SHOW_CHARS: Final = 200
FLOAT: Final = re.compile(r"float\(\s*(?P<tol>[^)\s]+)\s*\)")
NAMES: Final = ("exact", "lines", "tokens", "float(tol)")


def _show(text: str) -> str:
    text = text.replace("\t", "\\t").replace("\r", "\\r")
    return text if len(text) <= SHOW_CHARS else text[:SHOW_CHARS] + "…"


def _text(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def exact(printed: bytes, expected: bytes) -> str | None:
    if printed == expected:
        return None
    a, b = _text(printed).split("\n"), _text(expected).split("\n")
    for i, (got, want) in enumerate(zip(a, b), 1):
        if got != want:
            return f"line {i} differs\n  expected: {_show(want)}\n  printed:  {_show(got)}"
    if len(a) < len(b):
        return f"the output ends early: line {len(a) + 1} should be: {_show(b[len(a)])}"
    return f"the output goes on after the end: line {len(b) + 1} is: {_show(a[len(b)])}"


def _lines(data: bytes) -> list[str]:
    lines = [ln.rstrip() for ln in _text(data).replace("\r\n", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def lines(printed: bytes, expected: bytes) -> str | None:
    """Line by line, ignoring trailing spaces and blank lines at the end."""
    a, b = _lines(printed), _lines(expected)
    for i, (got, want) in enumerate(zip(a, b), 1):
        if got != want:
            return f"line {i} differs\n  expected: {_show(want)}\n  printed:  {_show(got)}"
    if len(a) < len(b):
        return f"line {len(a) + 1} is missing: it should be: {_show(b[len(a)])}"
    if len(a) > len(b):
        return f"line {len(b) + 1} is extra: {_show(a[len(b)])}"
    return None


def _tokens(data: bytes) -> list[tuple[int, str]]:
    return [(n, t) for n, line in enumerate(_text(data).split("\n"), 1) for t in line.split()]


def _tokens_compare(printed: bytes, expected: bytes, same: Callable[[str, str], bool]) -> str | None:
    a, b = _tokens(printed), _tokens(expected)
    for i, ((line, got), (_, want)) in enumerate(zip(a, b), 1):
        if not same(got, want):
            return f"word {i} (line {line}) differs: expected `{_show(want)}`, printed `{_show(got)}`"
    if len(a) < len(b):
        return f"the output ends early: {len(a)} words, expected {len(b)}; next should be `{_show(b[len(a)][1])}`"
    if len(a) > len(b):
        return f"the output goes on: {len(a)} words, expected {len(b)}; first extra: `{_show(a[len(b)][1])}`"
    return None


def tokens(printed: bytes, expected: bytes) -> str | None:
    """Words separated by any whitespace."""
    return _tokens_compare(printed, expected, str.__eq__)


def floats(tol: float) -> Comparator:
    """Words, numbers within ``tol`` (absolute or relative)."""

    def same(got: str, want: str) -> bool:
        try:
            x, y = float(got), float(want)
        except ValueError:
            return got == want
        if math.isnan(y):
            return math.isnan(x)
        return math.isclose(x, y, rel_tol=tol, abs_tol=tol)

    def compare(printed: bytes, expected: bytes) -> str | None:
        return _tokens_compare(printed, expected, same)

    return compare


def named(spec: str) -> Comparator | None:
    """A built-in comparator by its name in cases.yaml; ``None`` if it isn't one."""
    found = {"exact": exact, "lines": lines, "tokens": tokens}.get(spec)
    if found is not None:
        return found
    m = FLOAT.fullmatch(spec.strip())
    if m:
        try:
            tol = float(m["tol"])
        except ValueError:
            return None
        if math.isfinite(tol) and tol >= 0:
            return floats(tol)
    return None
