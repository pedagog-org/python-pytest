# pedagog-pytest

pytest helper for [pedagog](https://github.com/pedagog-org/pedagog) assignments: test
metadata decorators, per-test time limits, and pedagog's standard `results.yaml`.

Assignments select it with `testing: { framework: pytest:<version> }`; pedagog installs it
into the assignment image and runs the hidden tests with it.

## Writing tests

Points come only from rubric scoring: a test decorated with `@rubric_item` (one item) or
`@rubric` (several) awards them explicitly. An undecorated test is pass/fail only and
scores 0 of 0.

```python
from pedagog_pytest import AFTER_END, HIDDEN, Expect, Score, number, rubric_item, solution_expect, timeout, visibility

@rubric_item("Appends one element", points=10, id="append")   # see Rubrics
@number("1.1")                   # label and position in the results
@visibility(error=HIDDEN)        # default: VISIBLE, but error AFTER_END
@timeout(5)                      # seconds; default 10.0, 0 disables
def test_append(score: Score):
    ...
    score.award()                # all 10 points (only reached if the asserts above pass)

@visibility(AFTER_END)           # one value sets every part
@solution_expect(Expect.FAIL)    # the reference solution is meant to fail this one
def test_stretch_goal():
    """Reverses in place"""      # first docstring line is the test name
    ...
```

| Decorator | What it's for | Default (undecorated) |
| --- | --- | --- |
| `rubric_item(name, points, *, id, clamp, extra_credit)` | The test is one rubric item, scored through the `score` fixture | pass/fail only, 0 points |
| `rubric(Rubric, *, id, name)` | The test is scored by several items, through the `scores` fixture | pass/fail only, 0 points |
| `number(value)` | Label shown with the test, and its position: results are sorted by number (dotted parts numerically, `1.2` before `1.10`), unnumbered tests last in collection order | none |
| `visibility(level)` / `visibility(score=, feedback=, stdout=, error=, name=)` | When students see each part of the result (see [What students see](#what-students-see)) | `VISIBLE`, but `error` `AFTER_END` |
| `solution_expect(outcome)` | What the reference solution should do during validation; validation fails on a mismatch | `Expect.PASS` |
| `timeout(seconds)` | Time limit; a slower test fails (under isolation its process is killed) | `10.0` |

`Visibility` values: `VISIBLE` (immediately), `HIDDEN` (never), `AFTER_END` (once the student
can no longer submit: the late deadline if late submissions are allowed, otherwise the due
date), `AFTER_PUBLISH` (when the instructor publishes results); also exported as module
constants. The package is typed (`py.typed`, checked with `mypy --strict`).

## Rubrics

An item that's never awarded scores 0, even if the test passes. Awards add up and stand even
if the test fails afterwards, so a failing assert simply stops later awards.

**One item:** `@rubric_item` and the `score` fixture.

```python
from pedagog_pytest import Score, rubric_item

@rubric_item("len counts elements", points=2, id="len")
def test_len(score: Score):
    assert len(make_list(0)) == 0
    score.award(1, reason="empty list")
    assert len(make_list(3)) == 3      # if this fails, the student keeps 1 of 2
    score.award(1, reason="three items")
```

**Several items:** a `Rubric` subclass, `@rubric`, and the `scores` fixture (an instance of
your rubric).

```python
from pedagog_pytest import ExtraCredit, Rubric, Score, item, rubric

class Sorting(Rubric):
    correct: Score = item("sorts correctly", points=4)
    stable: Score = item("keeps equal elements in order", points=1, extra_credit=ExtraCredit.BONUS)
    reverse: Score = item("sorts descending", points=2, extra_credit=ExtraCredit.ATTEMPTED_WORK)
    late: Score = item("late-file penalty", clamp=(None, 0))

@rubric(Sorting, id="sort", name="sort()")
def test_sort(scores: Sorting):
    with scores.correct.check(points=1, reason="empty list"):
        assert sort([]) == []
    with scores.correct.check(points=3, reason="1000 random values"):
        assert sort(data) == sorted(data)
    if hasattr(student, "sort_descending"):
        scores.reverse.attempt()
    ...
```

- **Scoring calls** (on any `Score`):
  - `award(points=FULL, reason=None, *, id=None)` adds points (negative to deduct); `FULL`
    adds the rest of the item's points. With a `reason`, it's a step of the feedback.
  - `set(points, reason=None)` replaces the running total (for computed scores); it shows in
    the trace, not the feedback.
  - `nil()` resets the item: no points, no feedback, not attempted.
  - `check(points=FULL, reason=None, *, id=None)` adds `points` if its block completes. If
    the block raises (including `pytest.raises`' "DID NOT RAISE"), it adds nothing, records
    what it raised in the test's error, and the test carries on but ends as failed. Time
    limits still stop it. Every check is a step of the feedback.
  - Checks without `points=` share the item: a lone one is worth all of it; several are
    all or nothing, earning the item only if every one passes (each step shows an equal
    share). Next to checks with `points=`, they share what those leave, passed or not, in
    any order. Awards stay separate (added or deducted on top, within the clamp), and
    `set()` replaces what earlier checks earned.
  - `id=` names a step (unique within its item), so it can be followed across runs.
  - `attempt()` marks an `ATTEMPTED_WORK` item attempted without points.
- **Items:** `item(name=None, points=0, *, id=None, clamp=(0, FULL), extra_credit=NONE)`.
  The id defaults to the attribute name and the name to the id; item ids must be unique.
- **Clamp** bounds the item's *final* total, so awards and deductions commute. `FULL` is the
  item's points, `None` leaves a side unbounded, and `clamp=None` leaves both.
- **Extra credit:** `NONE` counts in the score and the max; `BONUS` counts in the score
  only; `ATTEMPTED_WORK` counts in the max only once attempted (any points awarded, or
  `attempt()`).
- **Ids:** `id=` on `@rubric_item` / `@rubric` is the test's stable id (parametrized cases
  get `id[param]`); duplicates are a usage error. Tests without one have no id.
- `@rubric_item` and `@rubric` are mutually exclusive.

**Parts (nested rubrics):** `part(...)` places one `Rubric` inside another, to any depth
up to 8 levels below the test. Parts are declared up front, so every maximum is known
even if a test stops at its first line; their checks fill them in as the test runs.

```python
from pedagog_pytest import AFTER_END, ExtraCredit, Rubric, Score, item, part, rubric

class Spans(Rubric):
    count: Score = item("has rank(A) vectors", points=1)
    each: Score = item("each vector belongs", points=2)   # its checks come from a loop

class ColumnSpace(Rubric):
    pivots: Score = item("pivcols = the pivot columns of A", points=1)
    spans: Spans = part("C spans col(A)")

class Bases(Rubric):                                       # 4 points
    col: ColumnSpace = part("Column space", feedback=AFTER_END)

class PartB(Rubric):
    a2: Bases = part("A2", worth=2)                        # Bases rescaled to 2
    a4: Bases = part("A4 (given)", points=0.5)             # 0.5 of its own + 4

@rubric(PartB, id="3b", name="Part B: bases")
def test_part_b(scores: PartB):
    with scores.a4.check(points=0.5, reason="A4 is the given matrix"):   # the part's own points
        assert np.array_equal(a4, GIVEN)
    for j, col in enumerate(c.T, start=1):
        with scores.a4.col.spans.each.check(points=2 / c.shape[1], reason=f"column {j}"):
            assert is_pivot_column(a4, col), f"column {j} isn't a pivot column"
```

- `part(name=None, *, points=0, worth=None, id=None, clamp=(0, FULL), extra_credit=NONE,
  score=None, feedback=None, rubric=None)`. The sub-rubric is the attribute's annotation,
  or `rubric=`.
- **Points:** a part's score is its own checks and awards (worth its own `points`) plus its
  items' and parts', clamped (`FULL` is everything it could earn). A test's own rubric has
  no points of its own: score its items and parts.
- **`worth=`** is the part's total, its own points included. The sub-rubric is rescaled to
  fit: every item, check, award and clamp under it, by one factor (nested factors
  multiply), and tests keep scoring in the sub-rubric's own terms. It aims at the
  sub-rubric's counted total; extra credit inside scales by the same factor without being
  part of the target. On an extra-credit part, `worth` is its bonus value. A sub-rubric
  that is only extra credit can't be scaled on a regular part: mark the part extra credit.
- **Visibility:** `score=` and `feedback=` on a part (or an `item`) hide that part longer
  than the test's `@visibility` says; they can only tighten it. A part whose score is
  hidden is left out of the student's totals, as hidden tests are.
- **Extra credit:** any part may be extra credit, with everything under it.

## What students see

Each test's result has five parts, each with its own visibility (`@visibility`, the only
place it's set: to change what students see, change the tests and upload them again):

| Part | What it is |
| --- | --- |
| `score` | Points, and pass/fail |
| `feedback` | The checks: each item's steps, with your reasons, and the message of a failed check's `assert` |
| `stdout` | What the test printed: write here to tell students something (e.g. intermediate values) |
| `error` | What went wrong: failures outside a `check()`, what failed checks raised, exceptions from the student's code |
| `name` | The test's name: without it, a test whose score shows goes by its number ("Test 4"), and one whose score is hidden is only counted ("1 hidden test · 3 points") rather than named |

Students get the error sanitized (`error-sanitized`): where it happened (their line, when it
was their code) and what, then the lines that led there, one line of code each; never the
test's source, argument dumps, object addresses, absolute paths or the helper's, pytest's or
Python's internals. A setup error in your fixtures reads "The tests couldn't set up; this
isn't your code." Staff also get pytest's raw report (`error`).

```
linked_list.py:42: AttributeError: 'NoneType' object has no attribute 'value'

test_linked_list.py:70, in test_find
    items.find(3)
linked_list.py:38, in find
    return self._find(self.head, value)
linked_list.py:44, in _find (×2)
    return self._find(node.next, value)
linked_list.py:42, in _find
    if node.value == value:
```

`name` is independent of `score`: a test whose score is hidden still shows its name, with
its points and when its result shows, unless `name=HIDDEN`. A test worth no points (a check
for graders, say) isn't mentioned to students at all while its score is hidden, name or not.

Everything is visible by default except `error`, which waits for the deadline (`AFTER_END`):
it can still reveal what a test expects, since asserts show the values they compared. On
exams, hide it: `@visibility(error=HIDDEN)`.

Only what you write reaches feedback: a failed check's step carries its `assert` message
(`assert len(ll) == 3, "len() should count every node"`), never pytest's values; an assert
without a message adds nothing, and one raised in the student's code isn't yours, so its
message stays in the error. The feedback for

```python
with scores.correct.check(points=1, reason="empty list", id="empty"):
    assert sort([]) == []
with scores.correct.check(points=3, reason="1000 random values", id="large"):
    assert sort(data) == sorted(data), "sort() lost an element"
scores.no_globals.award(-1, reason="one global")
```

is, under each item:

```yaml
- { id: empty, result: pass, points: 1, worth: 1, reason: "empty list" }
- { id: large, result: fail, points: 0, worth: 3, reason: "1000 random values",
    message: "sort() lost an element" }
- { points: -1, reason: "one global" }          # an award: no result
```

**Grading trace** (for instructors only): every test's results entry has a `trace` that
explains its score step by step, and the same trace is printed at the end of the run:

```text
sort — sort() (rubric Sorting)
  correct  points 4, clamp [0, 4], none
    check ✓ +1  empty list  = 1
    check ✗ +0  1000 random values (worth 3): AssertionError  = 1
    final 1  -> 1 / 4
  ...
  test: 1 + 0 + 0 + 0 = 1;  max 4 + 0 + 0 + 0 = 4  -> 1 / 4
  status: fail (checks failed: correct)
```

## Results

When `PEDAGOG_RESULTS_DIR` is set (pedagog sets it), or with `--pedagog-results PATH`, the
plugin writes `results.yaml` (as JSON, which is valid YAML):

- `sanitizes-errors: true`: the errors below come sanitized for students too;
- `run`: `status` (`complete`, or `error` when tests couldn't all run, e.g. a module that
  fails to import because the student's code is broken: its tests never ran, so the run
  can't pass vacuously), `output` (what stopped them, pytest's report; for staff) and
  `output-sanitized` (the same for students: `linked_list.py, line 2: SyntaxError: expected
  ':'` with the line and its caret), and `notes` when there's something students should
  know (a file or folder of theirs the tests ignored, see [Isolated](#isolated);
  file and module names are in backticks, to show as code);
- one entry per test: `id` (only if declared), `node` (pytest node id), `name`, `status`
  (`pass`/`fail`/`error`/`skip`), `score`, `max`, `stdout`, `error`, `error-sanitized`,
  `trace`, `visibility`
  (`score`, `feedback`, `stdout`, `error`, `name`), and optional `number` / `solution-expect`;
- scored tests list their `items` (one for `@rubric_item`): `id`, `name`, `score`, `max`,
  `clamp`, `extra-credit`, `attempted`, and `steps` (the feedback). A part adds `points`
  (its own), its `parts` (the same shape, recursively), and optionally `visibility`
  (`score`, `feedback`) and `scale` (the factor its `worth=` applied); its points are
  written already scaled;
- `summary` totals the scores and maxes.

Version 3 writes `format: 3` and adds nested parts; `visibility.name` came after 3.0.0 (results
without it read as visible), and `run.notes` in 3.1.1 (naming the ignored file or folder since 3.1.2). Version 2.2 added `error-sanitized`, `run.output-sanitized` and `sanitizes-errors`. Version 2
changed the format: `output` became `error`, text `feedback` became items'
`steps`, `<collection>` entries became `run`, and `@visibility(output=)` became four parts.
pedagog reads both.

Plain `pytest` runs without either setting write nothing.

## Time limits

Each test gets 10 s by default (`--pedagog-timeout SECONDS` changes the default, `@timeout`
overrides per test). The limit raises an exception that `except Exception` in student code
can't swallow. Isolated, the runner process enforces it as well; a test whose
student process it stops (or that crashes) fails the same way, wherever it was: inside a
`check()`, in a fixture, or while the student's module loads.

## Isolated

With `testing.isolation: isolated` (pedagog's default), student code never runs in the test
process. pedagog's launcher starts a runner server as the unprivileged `runner` user and runs
pytest as `grader`; the plugin routes student modules to the runner:

```python
from linked_list import LinkedList   # resolves to the student's module in the runner

def test_append():
    l = LinkedList()                 # the object lives in the runner process
    l.append(1)
    assert l.to_list() == [1]        # plain data comes back as real local values
```

Rules:

- **Fresh process per test.** Each test talks to a newly forked runner process, so student
  module state never leaks between tests, and a hang or crash only fails that test.
- **Test helpers come first.** A module in the tests' directory (a helper such as
  `_golden.py`, a test module, `conftest.py`) is what the tests import, even if the student
  submits one of the same name. The tests ignore the student's (their own code still imports
  it), and the results say so in `run.notes`, naming the student's file (or folder, for a
  package):
  ``Your file `_golden.py` was ignored: a test helper is also named `_golden`, so the tests import that instead.``
- **Arguments cross as copies.** Plain data (numbers, strings, bytes, lists, tuples, dicts,
  sets) is copied; functions, generators and other live objects can't be passed. Tests that
  need callbacks use `isolation: in-process`.
- **Student objects stay remote.** Tests hold proxies (attribute access, calls, operators,
  iteration, `len`, indexing all work); `isinstance`/`type()` checks against student classes
  don't, and student objects don't outlive the test that made them (so don't keep them in
  module- or session-scoped fixtures).
- **Printed output comes back.** What student code prints (stdout and stderr, including
  `os.write` and subprocesses) reaches the test after each call into it, so `capsys` and the
  results' `stdout` see it, including what a process that crashed or timed out printed first.
  Each stream keeps its first 1 MiB per test.
- **Exceptions:** builtin exceptions raised by student code propagate with their type
  (`pytest.raises(ValueError)` works); custom student exception classes arrive as a generic
  remote error (match on the message instead).

Security model: the runner holds student objects in a table and the grader only ever sees
integer handles, so rpyc's object-reference machinery is never used for student data.
Everything crossing the boundary is plain JSON (no pickle), every reply is type-checked, and
the grader's end of the connection refuses all attribute access. A hostile student process
can break its own grading, but can't read or run anything in the grader. Combined with the
`runner` user (which can't read `/pedagog/tests` or `/pedagog/solution`), student code can't
see the hidden tests.

## Releases

Tagging `vX.Y.Z` (matching `pyproject.toml`) builds `pedagog-pytest-X.Y.Z-bundle.tar.gz`, a
tarball of wheels for this package and all its pinned dependencies (pure Python, except
PyYAML, whose wheel comes for each of Python 3.10–3.14 on x86_64 and aarch64 so pip picks
the matching one), and attaches it to the GitHub release. pedagog's `pedagog-pytest` addon recipe vends that bundle
and installs it offline:

```sh
python3 -m venv --system-site-packages /opt/pedagog/pytest
/opt/pedagog/pytest/bin/pip install --no-index --find-links wheels/ pedagog-pytest
```

`/pedagog/bin/run-tests` (the `pedagog-run-tests` entry point) is the root launcher pedagog
calls; see `src/pedagog_pytest/launcher.py`. Since 3.2.0 it first reads `/pedagog/framework.yaml`,
where pedagog writes the assignment's `testing.framework` options: pedagog-pytest takes
none yet, so any option stops the run ("pytest:3 has no option `timeout`"), and validation
fails. `{}`, an empty file or no file are fine. Since 3.3.0 its `--isolation` (or
`PEDAGOG_ISOLATION`, which the flag overrides) is `isolated` or `in-process`; before, `isolated`
was spelled `process`, which is now refused. PyPI publishing is wired but off until trusted
publishing is configured (`PYPI_PUBLISH` repository variable).

## Development

Tests run in containers, no local Python needed. The launcher tests need root and the
`grader`/`runner` users (skipped otherwise):

```sh
podman run --rm -v "$PWD:/src:z" -w /src python:3.12-slim sh -c '
  useradd -r -M -u 900 grader && useradd -r -M -u 901 runner &&
  pip install -q -e . && cp -r /src /tmp/w && cd /tmp/w &&
  python -m pytest -q -p no:cacheprovider'
```

## License

AGPL-3.0-only.
