"""tests/io/: the cases, and cases.yaml checked for mistakes."""

import textwrap

import pytest

from pedagog_c_cpp.cases import DEFAULT, plan
from pedagog_c_cpp.errors import Problems


def layout(tmp_path, files, yaml=None):
    io = tmp_path / "io"
    io.mkdir(parents=True)
    for name, text in files.items():
        (io / name).parent.mkdir(parents=True, exist_ok=True)
        (io / name).write_text(text)
    if yaml is not None:
        (io / "cases.yaml").write_text(textwrap.dedent(yaml))
    return tmp_path


def problems(tmp_path, files, yaml=None):
    with pytest.raises(Problems) as e:
        plan(layout(tmp_path, files, yaml))
    return e.value.render()


CASES = {"basic1.in": "", "basic1.out": "", "basic2.in": "", "basic2.out": "",
         "hidden/big.in": "", "hidden/big.out": ""}


def test_without_cases_yaml_each_case_is_an_unscored_test(tmp_path):
    tests = plan(layout(tmp_path, CASES))
    assert [t.name for t in tests] == ["io[basic1]", "io[basic2]", "io[hidden/big]"]
    assert not any(t.scored for t in tests)
    assert tests[0].settings.compare == "lines"


def test_cases_yaml_groups_cases(tmp_path):
    tests = plan(layout(tmp_path, CASES, """
        defaults: { compare: tokens, timeout: 2 }
        tests:
          - cases: "basic*"
            points: 1
            id: basic
          - name: Judge data
            cases: "hidden/*"
            points: 10
            scoring: all
            visibility: { stdout: hidden, error: hidden }
            build: optimized
            number: "2"
    """))
    assert [t.name for t in tests] == ["io[basic1]", "io[basic2]", "Judge data"]
    assert tests[0].id == "basic[basic1]" and tests[0].points == 1
    judge = tests[2]
    assert [c.name for c in judge.cases] == ["hidden/big"]
    assert (judge.scoring, judge.number, judge.settings.build, judge.settings.compare) == ("all", "2", "optimized", "tokens")
    assert judge.settings.timeout == 2
    assert judge.visibility == {"score": "visible", "feedback": "visible", "stdout": "hidden", "error": "hidden",
                                "name": "visible"}


def test_timeout_none_is_no_time_limit_and_0_is_refused(tmp_path):
    first, second = plan(layout(tmp_path, {"a.in": "", "a.out": "", "b.in": "", "b.out": ""}, """
        defaults: { timeout: 2 }
        tests:
          - { cases: a, timeout: none }
          - { cases: b }
    """))
    assert (first.settings.timeout, second.settings.timeout) == (None, 2)
    (only,) = plan(layout(tmp_path / "x", {"a.in": "", "a.out": ""}, "tests: [{ cases: a, timeout: ~ }]\n"))
    assert only.settings.timeout is None
    (unset,) = plan(layout(tmp_path / "y", {"a.in": "", "a.out": ""}, "tests: [{ cases: a }]\n"))
    assert unset.settings.timeout is DEFAULT, "left to the framework's defaults"
    assert problems(tmp_path / "z", {"a.in": "", "a.out": ""}, "defaults: { timeout: 0 }\ntests: [{ cases: a }]\n") == (
        "error: `timeout` must be more than 0; it's `0`\n"
        "  --> tests/io/cases.yaml: defaults.timeout\n"
        "  = help: write a number of seconds, like `timeout: 2`, or `none` for no time limit"
    )


def test_items_and_parts(tmp_path):
    (test,) = plan(layout(tmp_path, CASES, """
        tests:
          - name: Contest problem
            items:
              - { name: samples, cases: "basic*", points: 0 }
              - { name: judge data, cases: "hidden/*", points: 10, scoring: all, compare: "float(1e-6)" }
            parts:
              - name: Extra
                worth: 2
                items: [{ name: again, cases: basic1, points: 1, extra_credit: bonus }]
    """))
    assert [(n.id, n.part) for n in test.children] == [("samples", False), ("judge-data", False), ("extra", True)]
    assert test.children[1].settings.compare == "float(1e-6)"
    assert test.children[2].children[0].extra_credit == "bonus"
    assert len(test.all_cases()) == 4


def test_a_name_with_case_makes_one_test_per_case(tmp_path):
    tests = plan(layout(tmp_path, CASES, 'tests:\n  - { name: "Sample {case}", cases: "basic*" }\n'))
    assert [t.name for t in tests] == ["Sample basic1", "Sample basic2"]


@pytest.mark.parametrize("yaml, expected", [
    ('tests:\n  - cases: "basci*"\n', "`basci*` matches no case"),
    ('tests:\n  - { cases: "*", pionts: 2 }\n', "unknown key `pionts`\n  --> tests/io/cases.yaml: tests[0].pionts\n  = help: did you mean `points`?"),
    ('tests:\n  - { cases: "*", compare: line }\n', "unknown comparison `line`"),
    ('tests:\n  - { cases: "*", compare: "check.py::check" }\n', "names a file that isn't there"),
    ('tests:\n  - { cases: "*", scoring: every }\n', "`scoring` can't be `every`"),
    ('tests:\n  - { cases: "*", build: valgrind }\n', "`build: valgrind` isn't available yet"),
    ('tests:\n  - { cases: "*", exit_code: -1 }\n', "`exit_code` can't be `-1`"),
    ('tests:\n  - { cases: "*", visibility: { eror: hidden } }\n', "did you mean `error`?"),
    ('tests:\n  - { name: X, items: [{ cases: "*" }] }\n', "this item has no `name`"),
    ('tests:\n  - { name: X, cases: "*", items: [{ name: a, cases: "*" }] }\n', "takes its cases and points from them"),
    ('tests:\n  - { name: X, parts: [{ name: p, cases: "*" }] }\n', "the part `p` has no items or parts"),
    ('tests:\n  - { name: X, cases: "*" }\n  - { name: X, cases: "*" }\n', "two tests are named `X`"),
    ('tests: [\n', "cases.yaml isn't valid YAML, line 2"),
    ('test:\n  - cases: "*"\n', "did you mean `tests`?"),
    ('tests:\n  - points: 2\n', "this test has no `cases`"),
])
def test_mistakes_are_explained(tmp_path, yaml, expected):
    text = problems(tmp_path, CASES, yaml)
    assert expected in text, text


def test_a_case_without_expected_output_needs_a_python_check(tmp_path):
    files = {"a.in": "", "check.py": "def check(case, run):\n    return True\n"}
    assert "the case `a` has no expected output" in problems(tmp_path, files)
    tests = plan(layout(tmp_path / "x", files, 'tests:\n  - { cases: a, compare: "check.py::check" }\n'))
    assert tests[0].cases[0].expected is None


def test_an_output_without_input_is_an_error(tmp_path):
    assert "`lonely.out` has no input file" in problems(tmp_path, {"lonely.out": "x"})
