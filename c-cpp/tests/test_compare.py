"""Comparators: what differs, in a few lines for the student."""

import pytest

from pedagog_c_cpp import compare


def test_lines_ignore_trailing_spaces_and_blank_lines_at_the_end():
    assert compare.lines(b"7 3 12  \n\n\n", b"7 3 12\n") is None
    assert compare.lines(b"a\r\nb\r\n", b"a\nb\n") is None
    assert compare.lines(b"1\n2\n7 12 3\n", b"1\n2\n7 3 12\n") == (
        "line 3 differs\n  expected: 7 3 12\n  printed:  7 12 3"
    )
    assert compare.lines(b"1\n", b"1\n2\n") == "line 2 is missing: it should be: 2"
    assert compare.lines(b"1\n2\n", b"1\n") == "line 2 is extra: 2"


def test_exact_is_byte_for_byte():
    assert compare.exact(b"a\n", b"a\n") is None
    assert compare.exact(b"a \n", b"a\n") == "line 1 differs\n  expected: a\n  printed:  a "
    assert compare.exact(b"a", b"a\n") == "the output ends early: line 2 should be: "


def test_tokens_ignore_all_whitespace():
    assert compare.tokens(b"1  2\n3", b"1 2 3\n") is None
    assert compare.tokens(b"1 2\n4", b"1 2 3") == "word 3 (line 2) differs: expected `3`, printed `4`"
    assert "ends early" in compare.tokens(b"1", b"1 2")
    assert "goes on" in compare.tokens(b"1 2 3", b"1 2")


def test_floats_within_a_tolerance():
    near = compare.named("float(1e-6)")
    assert near is not None
    assert near(b"3.1415927 yes", b"3.14159265 yes") is None
    assert near(b"1000000.5", b"1000000") is None, "relative"
    assert near(b"3.15", b"3.14") == "word 1 (line 1) differs: expected `3.14`, printed `3.15`"
    assert near(b"nan", b"nan") is None


@pytest.mark.parametrize("spec", ["exact", "lines", "tokens", "float(0.001)", "float( 1e-9 )"])
def test_named(spec):
    assert compare.named(spec) is not None


@pytest.mark.parametrize("spec", ["line", "float(x)", "float(-1)", "check.py::check"])
def test_not_named(spec):
    assert compare.named(spec) is None


def test_long_lines_are_cut():
    text = compare.lines(b"x" * 500, b"y")
    assert text is not None and "…" in text and len(text) < 500
