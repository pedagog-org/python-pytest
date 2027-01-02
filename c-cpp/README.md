# pedagog-c-cpp

Tests for C and C++ assignments in [pedagog](https://github.com/pedagog-org/pedagog): the
`c-cpp:1` framework, with [pedagog-pytest](../README.md) underneath. Authors list only the
compiler; python and pedagog-pytest come with the framework.

```yaml
environment:
  toolchains: [gcc:13]
testing:
  framework: c-cpp:1             # usually all you need
```

## Options

Every option has a default that works out what it can; set one only to change it:

```yaml
testing:
  framework:
    id: c-cpp:1
    options:
      language: auto             # C17 for .c, C++17 for .cpp; or c11 | c17 | c++17 | c++20
      sources: auto              # every submitted .c and .cpp file; or a list of globs
      program: auto              # the one file that defines main(); or a file name
      interface: ~               # for unit tests: default the starter's headers
      flags: [-Wall]
      link: [-lm]
      defaults: { timeout: 10, memory_mb: 256, output_kb: 1024, stack_mb: 8 }
      sanitizers: fail           # fail | report | off  (AddressSanitizer + UBSan)
      leaks: report              # fail | report | off  (LeakSanitizer at exit)
      warnings: ~                # { points: 2 } adds a "Compiles cleanly" test
```

- **`language`:** a C standard applies to `.c` files and a C++ one to `.cpp` files; the
  other kind keeps its default.
- **`defaults.timeout`:** seconds, more than 0; `none` (or `~`) runs with no time limit.
- A misspelled option stops the run before anything compiles, and says which one you meant:

  ```text
  error: unknown option `langauge`
    --> assignment.yml: testing.framework.options.langauge
    = help: did you mean `language`?
  ```

## Building the code under test

The student's code is compiled once per run, before any test, as the `runner` user:

- **Each file by its language:** `.c` with `gcc -std=c17`, `.cpp` with `g++ -std=c++17` (or
  the `language` you set), with your `flags`. A mix links with `g++`; the C side's headers
  need `extern "C"`.
- **Two builds:** cases run on the sanitized build (`-g -O1 -fsanitize=address,undefined`)
  unless they ask for the optimized one (`-O2 -g`); with `sanitizers: off`, only the
  optimized one is built.
- **The program** is the file whose object defines `main`, found with `nm`; every compiled
  file is linked into it, with your `link` flags.
- **Files compile in parallel,** up to the CPUs the pod may use.

If it doesn't build, nothing runs: the run is an error, and the student sees the compiler's
messages for their own files, with the line and a caret:

```text
add.c:2:12: error: ‘heigth’ undeclared (first use in this function)
  2 |     return heigth;
    |            ^~~~~~
```

A missing function is named (`error: undefined reference to `helper``), with a hint. Staff
also see the commands that ran.

**`warnings: { points: 2 }`** adds a test, "Compiles cleanly", that earns its points when
the build has no warnings and otherwise lists them.

## I/O tests

```text
tests/io/
  cases.yaml        # optional
  basic.in          # the program's stdin
  basic.out         # the stdout it must print
  hidden/big.in     hidden/big.out
```

Every `.in` is a case, run on its own in a fresh folder, with nothing from the last case
still running. With no `cases.yaml`, each case is a pass/fail test worth 0 points (like an
undecorated Python test), compared line by line.

```yaml
# tests/io/cases.yaml
defaults: { compare: lines, timeout: 2 }
tests:
  - cases: "basic*"       # one test per case, named after it: io[basic1], ...
    points: 1
  - name: Judge data      # one test for all its cases
    cases: "hidden/*"
    points: 10
    scoring: all          # all | each (points split evenly; default)
    visibility: { stdout: hidden, error: hidden }
    build: optimized
  - name: Contest problem # items and parts, as in a rubric
    items:
      - { name: samples, cases: "sample*", points: 0 }
      - { name: judge data, cases: "judge*", points: 10, scoring: all }
```

| Key | Meaning |
| --- | --- |
| `cases` | a glob, or a list of them, over case names (paths below `io/`, without `.in`) |
| `name` | one test for all matched cases; without it, one test per case (`{case}` in a name is the case) |
| `id`, `number`, `points`, `visibility`, `expect`, `clamp`, `extra_credit` | as in pedagog-pytest (`expect: fail`, `clamp: [unbounded, 0]`, `extra_credit: bonus`) |
| `timeout`, `memory_mb` | per case; default the options' `defaults` (`timeout: none`: no time limit) |
| `build` | `sanitized` (default) or `optimized` |
| `scoring` | `each`: every case is worth its share; `all`: points only when every case passes |
| `items` / `parts` | a rubric: each with `name`, `cases`, `points` and the keys above; parts take `worth` and nest |
| `compare` | `exact`; `lines` (ignores trailing spaces and blank lines at the end); `tokens`; `float(tol)`; or a Python check, `check_routes.py::check`, in `tests/io/` |
| `exit_code` | `0` (default: anything else fails) or `any` |
| `args` | command-line arguments |

Each case is a step of its test's feedback. A crash, a time limit or a wrong exit code says
so in the feedback; wrong output goes in the error, which shows what was expected:

```text
line 4 differs
  expected: 7 3 12
  printed:  7 12 3
```

A mistake in `cases.yaml` stops the run before anything compiles; staff see what's wrong
(`unknown key `pionts``, `did you mean `points`?`), and the student is told it isn't their
code.

## Special checks (Python)

Ordinary pedagog-pytest tests in `tests/test_*.py`, with the student's program as a fixture:

```python
from pedagog_pytest import Score, rubric_item
from pedagog_c_cpp import io_case

@rubric_item("Prints any shortest route", points=10)
def test_routes(score: Score, program):
    for name in ("judge1", "judge2"):
        case = io_case(name)
        run = program.run(stdin=case.input, timeout=2)
        with score.check(points=5, reason=name):
            run.require_ok()                       # a crash, timeout or exit code fails here
            assert is_shortest_route(case.input, run.stdout), "not a shortest route"

# or, from cases.yaml (compare: check_routes.py::check):
def check(case, run) -> bool | str:                # True, or what's wrong
    return is_shortest_route(case.input, run.stdout) or "not a shortest route"
```

| Python helper | Example |
| --- | --- |
| `program` fixture | `program.run(stdin=b"insert 5\n", args=["-v"], timeout=2, memory_mb=64, build="optimized")`; `timeout=None`: no time limit |
| `Run` | `.stdout`, `.stderr`, `.exit_code`, `.signal`, `.timed_out`, `.sanitizer_report`, `.leaks`, `.cpu_seconds`, `.require_ok()` |
| `io_case(name)` | `.input`, `.expected` (bytes) |

## Limits and sanitizers

| Limit | How | Default (`defaults`) |
| --- | --- | --- |
| time | wall-clock kill of the program and anything it started; CPU time as a backstop; `none`: neither | `timeout: 10` |
| memory | ASan's RSS limit on the sanitized build; the address space on the optimized one | `memory_mb: 256` |
| output | read up to the cap; past it, the program is stopped and the case fails | `output_kb: 1024` per stream |
| stack, file size, processes | 8 MiB (`stack_mb`), 16 MiB, 64 | |

A memory error found by AddressSanitizer or UBSan fails the case (`sanitizers: fail`), named
at the student's own lines:

```text
it crashed: AddressSanitizer found a heap-use-after-free
  avl.cpp:88, in AVL<int>::remove_node(Node*, int)
  freed at avl.cpp:121, in AVL<int>::remove(int)
  allocated at avl.cpp:42, in AVL<int>::insert(int)
```

Leaks are reported in the test's output (`leaks: report`), or fail it (`leaks: fail`).

## Releases

Tagged `c-cpp-vX.Y.Z` (pedagog-pytest's tags are `vX.Y.Z`); each release carries
`pedagog-c-cpp-X.Y.Z-bundle.tar.gz`, the wheel that pedagog's `pedagog-c-cpp` recipe installs
offline into pedagog-pytest's venv. Each needs one pedagog-pytest minor, since it uses its
internals: 1.0.0 needs 3.2, and 1.1.0 needs 3.3. 1.1.0 only renames `--isolation process` to
`isolated` (the default); `process` is refused.

## Licence

AGPL-3.0, like pedagog-pytest.
