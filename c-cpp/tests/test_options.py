"""The c-cpp framework's options (``testing.framework.options``)."""

import subprocess
import sys
from pathlib import Path

import pytest

from pedagog_c_cpp.errors import Problems
from pedagog_c_cpp.options import Defaults, Options, load, parse


def problems(raw: object) -> str:
    with pytest.raises(Problems) as e:
        parse(raw)
    return e.value.render()


@pytest.mark.parametrize("raw", [None, {}])
def test_no_options_are_the_defaults(raw):
    options = parse(raw)
    assert options == Options()
    assert options.language == "auto" and options.sources is None and options.program is None
    assert options.flags == ("-Wall",) and options.link == ("-lm",)
    assert options.defaults == Defaults(timeout=10.0, memory_mb=256, output_kb=1024, stack_mb=8)
    assert (options.sanitizers, options.leaks, options.warnings) == ("fail", "report", None)


def test_every_option_can_be_set():
    options = parse({
        "language": "c++20", "sources": ["src/*.cpp"], "program": "main.cpp", "interface": "tests/interface.hpp",
        "flags": ["-Wall", "-Wextra"], "link": [], "defaults": {"timeout": 2, "stack_mb": 64},
        "sanitizers": "report", "leaks": "off", "warnings": {"points": 2},
    })
    assert options.language == "c++20"
    assert options.sources == ("src/*.cpp",) and options.program == "main.cpp"
    assert options.interface == "tests/interface.hpp"
    assert options.flags == ("-Wall", "-Wextra") and options.link == ()
    assert options.defaults == Defaults(timeout=2.0, memory_mb=256, output_kb=1024, stack_mb=64)
    assert (options.sanitizers, options.leaks, options.warnings) == ("report", "off", 2.0)


def test_auto_is_spelled_out_too():
    assert parse({"language": "auto", "sources": "auto", "program": "auto"}) == Options()


def test_a_misspelled_option_suggests_the_one_meant():
    assert problems({"langauge": "c17"}) == (
        "error: unknown option `langauge`\n"
        "  --> assignment.yml: testing.framework.options.langauge\n"
        "  = help: did you mean `language`?"
    )


def test_an_unknown_option_lists_the_ones_there_are():
    text = problems({"colour": True})
    assert "unknown option `colour`" in text
    assert "= help: c-cpp:1 takes `language`, `sources`, `program`," in text and "or `warnings`" in text


def test_nested_options_are_checked_too():
    text = problems({"defaults": {"timout": 2}})
    assert "unknown option `defaults.timout`" in text
    assert "testing.framework.options.defaults.timout" in text
    assert "did you mean `timeout`?" in text


def test_a_value_out_of_its_choices_suggests_the_closest():
    assert problems({"language": "c++21"}) == (
        "error: `language` can't be `c++21`\n"
        "  --> assignment.yml: testing.framework.options.language\n"
        "  = help: did you mean `c++20`?"
    )
    assert "write one of `fail`, `report` or `off`" in problems({"sanitizers": True})


def test_a_language_without_a_standard_suggests_the_default_one():
    assert problems({"language": "c"}) == (
        "error: `language` can't be `c`\n"
        "  --> assignment.yml: testing.framework.options.language\n"
        "  = note: `language` takes a standard: `auto`, `c11`, `c17`, `c++17` or `c++20`\n"
        "  = help: did you mean `c17`?"
    )
    for cxx in ("cpp", "c++", "cxx", "C++"):
        assert problems({"language": cxx}).endswith("= help: did you mean `c++17`?")


def test_a_timeout_of_0_is_refused():
    assert problems({"defaults": {"timeout": 0}}) == (
        "error: `defaults.timeout` must be more than 0; it's `0`\n"
        "  --> assignment.yml: testing.framework.options.defaults.timeout\n"
        "  = help: write a number of seconds, like `timeout: 2`, or `none` for no time limit"
    )
    assert "must be more than 0; it's `0.0`" in problems({"defaults": {"timeout": 0.0}})


@pytest.mark.parametrize("none", [None, "none", "None"])
def test_timeout_none_is_no_time_limit(none):
    options = parse({"defaults": {"timeout": none, "memory_mb": 64}})
    assert options.defaults == Defaults(timeout=None, memory_mb=64)
    assert Options.from_json(options.to_json()) == options


@pytest.mark.parametrize(
    "timeout, message, help",
    [
        ("2s", "must be a number of seconds, or `none`; it's `2s`", "write the number alone: `timeout: 2`"),
        ("1.5 seconds", "it's `1.5 seconds`", "write the number alone: `timeout: 1.5`"),
        ("forever", "must be a number of seconds, or `none`; it's `forever`", "or `none` for no time limit"),
        (float("inf"), "must be a number of seconds, or `none`", "or `none` for no time limit"),
        ("0s", "it's `0s`", "or `none` for no time limit"),
    ],
)
def test_a_timeout_that_isnt_seconds_says_how_to_write_it(timeout, message, help):
    text = problems({"defaults": {"timeout": timeout}})
    assert message in text and help in text.split("= help: ")[1]


def test_timeouts_read_from_yaml(tmp_path):
    path = tmp_path / "framework.yaml"
    for text in ("defaults: { timeout: none }\n", "defaults: { timeout: ~ }\n", "defaults: { timeout: null }\n"):
        path.write_text(text)
        assert load(path).defaults.timeout is None
    path.write_text("defaults: { timeout: 0.5 }\n")
    assert load(path).defaults.timeout == 0.5


def test_every_problem_is_reported_at_once():
    text = problems({"langauge": "c17", "flags": "-Wall", "defaults": {"timeout": -1, "memory_mb": 1.5}})
    assert text.count("error: ") == 4
    assert "`flags` must be a list" in text and "write `flags: [-Wall]`" in text
    assert "`defaults.timeout` must be more than 0; it's `-1`" in text
    assert "`defaults.memory_mb` must be a whole number, 1 or more; it's `1.5`" in text


@pytest.mark.parametrize(
    "raw, message",
    [
        ({"program": 3}, "`program` must be a file name, or `auto`"),
        ({"sources": [1]}, "`sources` must be a list of text"),
        ({"warnings": {"pts": 2}}, "did you mean `points`?"),
        ({"warnings": {}}, "`warnings` must say what compiling cleanly is worth"),
        ({"warnings": 2}, "`warnings` must be a map"),
        ({"defaults": [1]}, "`defaults` must be a map"),
        ({"defaults": {"timeout": True}}, "`defaults.timeout` must be a number of seconds, or `none`; it's `true`"),
        (["language"], "the framework's options must be a map"),
    ],
)
def test_wrong_shapes_say_how_to_write_them(raw, message):
    assert message in problems(raw)


def test_standards_follow_each_files_language():
    auto = Options()
    assert (auto.standard(".c"), auto.standard(".cpp")) == ("c17", "c++17")
    cxx20 = Options(language="c++20")
    assert (cxx20.standard(".c"), cxx20.standard(".cpp")) == ("c17", "c++20")
    c11 = Options(language="c11")
    assert (c11.standard(".c"), c11.standard(".cpp")) == ("c11", "c++17")


def test_options_survive_the_trip_to_the_plugin():
    options = parse({"sources": ["a.c"], "defaults": {"stack_mb": 64}, "warnings": {"points": 1}})
    assert Options.from_json(options.to_json()) == options
    assert Options.from_json(Options().to_json()) == Options()


def test_load_reads_the_file_pedagog_wrote(tmp_path):
    path = tmp_path / "framework.yaml"
    assert load(path) == Options(), "a missing file is no options"
    path.write_text("")
    assert load(path) == Options()
    path.write_text("language: c11\n")
    assert load(path).language == "c11"
    path.write_text("a: [\n")
    with pytest.raises(Problems, match=r"isn't valid YAML, line 2"):
        load(path)


def test_run_tests_stops_before_running_anything(tmp_path):
    options = tmp_path / "framework.yaml"
    options.write_text("langauge: c17\n")
    proc = subprocess.run(
        [sys.executable, "-m", "pedagog_c_cpp.launcher", "--code", str(tmp_path / "none"),
         "--tests", str(tmp_path / "none"), "--results", str(tmp_path / "results"), "--options", str(options)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 2
    assert proc.stderr.startswith("error: unknown option `langauge`\n")
    assert not (tmp_path / "results").exists()
