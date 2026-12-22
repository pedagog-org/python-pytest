"""Process isolation, end to end: a real runner server hosts the student code and
pytester sessions act as the grader. (Separate users are covered by the launcher
tests; here everything runs as one user.)"""

import json
import subprocess
import sys
import textwrap
import time

import pytest

LINKED_LIST = """
    class LinkedList:
        def __init__(self):
            self._items = []

        def append(self, value):
            self._items.append(value)

        def to_list(self):
            return list(self._items)

        def __len__(self):
            return len(self._items)

        def __iter__(self):
            return iter(self._items)

        def __getitem__(self, i):
            return self._items[i]

        def __eq__(self, other):
            return list(self) == list(other)
"""


@pytest.fixture
def runner(tmp_path, monkeypatch):
    procs = []

    def start(**files: str):
        code = tmp_path / "code"
        code.mkdir()
        for name, src in files.items():
            (code / f"{name}.py").write_text(textwrap.dedent(src))
        sock = tmp_path / "runner.sock"
        proc = subprocess.Popen(
            [sys.executable, "-m", "pedagog_pytest.isolation.server", "--socket", str(sock), "--code", str(code)]
        )
        procs.append(proc)
        deadline = time.monotonic() + 10
        while not sock.exists():
            assert time.monotonic() < deadline, "runner didn't start"
            time.sleep(0.05)
        monkeypatch.setenv("PEDAGOG_ISOLATION", "process")
        monkeypatch.setenv("PEDAGOG_RUNNER_SOCKET", str(sock))

    yield start
    for proc in procs:
        proc.kill()
        proc.wait()


def run(pytester, source: str) -> dict:
    pytester.makepyfile(test_suite=textwrap.dedent(source))
    out = pytester.path / "results.yaml"
    # A real separate grader process, as in production (in-process pytester
    # runs re-import modules, which breaks exception-class identity).
    pytester.runpytest_subprocess("--pedagog-results", str(out))
    tests = json.loads(out.read_text())["tests"]
    return {t["node"].split("::")[-1]: t for t in tests}


def assert_all_pass(results: dict, *expected: str) -> None:
    assert sorted(results) == sorted(expected), results
    failed = {k: v["error"] for k, v in results.items() if v["status"] != "pass"}
    assert not failed, failed


def test_tests_use_student_code_natively(pytester, runner):
    runner(linked_list=LINKED_LIST)
    results = run(
        pytester,
        """
        import pytest
        from linked_list import LinkedList

        def test_append_and_read_back():
            l = LinkedList()
            l.append(1)
            l.append("two")
            assert l.to_list() == [1, "two"]
            assert type(l.to_list()) is list  # plain data comes back as real values
            assert len(l) == 2
            assert list(l) == [1, "two"]
            assert l[1] == "two"
            assert l == [1, "two"]

        def test_student_exceptions_propagate():
            with pytest.raises(IndexError):
                LinkedList()[0]
        """,
    )
    assert_all_pass(results, "test_append_and_read_back", "test_student_exceptions_propagate")


def test_each_test_gets_a_fresh_student_process(pytester, runner):
    runner(counter="count = 0\n\ndef bump():\n    global count\n    count += 1\n    return count\n")
    results = run(
        pytester,
        """
        from counter import bump

        def test_first():
            assert bump() == 1

        def test_second():
            assert bump() == 1
        """,
    )
    assert_all_pass(results, "test_first", "test_second")


def test_arguments_cross_as_copies(pytester, runner):
    runner(mutate="def grab(xs):\n    xs.append('student')\n    return type(xs).__name__\n")
    results = run(
        pytester,
        """
        from mutate import grab

        def test_copy():
            mine = [1, 2]
            assert grab(mine) == "list"
            assert mine == [1, 2]
        """,
    )
    assert_all_pass(results, "test_copy")


def test_live_objects_cannot_be_passed(pytester, runner):
    runner(apply="def call(f):\n    return f()\n")
    results = run(
        pytester,
        """
        import pytest
        from pedagog_pytest.isolation.client import IsolationError
        from apply import call

        def test_callback_refused():
            with pytest.raises(IsolationError, match="in-process"):
                call(lambda: 1)
        """,
    )
    assert_all_pass(results, "test_callback_refused")


def test_student_code_cannot_read_grader_data(pytester, runner):
    # The grader holds a secret; student code finds its rpyc connection and tries
    # every route through it. Passing means the secret never reaches the student.
    runner(
        escape="""
        import gc
        import rpyc

        def attempt():
            conns = [o for o in gc.get_objects() if isinstance(o, rpyc.Connection)]
            assert conns, "expected an rpyc connection in the student process"
            conn = conns[0]
            root = conn.root
            seen = []
            for probe in (
                lambda: root.get_service_name(),
                lambda: root._conn,
                lambda: root.exposed_anything,
                lambda: repr(root),
                lambda: dir(root),
                lambda: root(),
                lambda: conn.sync_request(rpyc.core.consts.HANDLE_GETATTR, root, "__dict__"),
            ):
                try:
                    seen.append(repr(probe()))
                except Exception as e:
                    seen.append(repr(e))
            return "\\n".join(seen)
        """
    )
    results = run(
        pytester,
        """
        from escape import attempt

        GRADER_SECRET = "s3cr3t-" + "grader-only"

        def test_secret_stays_in_the_grader():
            transcript = attempt()
            assert GRADER_SECRET not in transcript
            assert "grader-only" not in transcript
        """,
    )
    assert_all_pass(results, "test_secret_stays_in_the_grader")


def test_time_limit_kills_only_that_tests_process(pytester, runner):
    runner(spin="def forever():\n    while True:\n        pass\n\ndef ok():\n    return 1\n")
    results = run(
        pytester,
        """
        from pedagog_pytest import timeout
        from spin import forever, ok

        @timeout(0.5)
        def test_hangs():
            forever()

        def test_next_one_is_fine():
            assert ok() == 1
        """,
    )
    assert results["test_hangs"]["status"] == "fail"
    assert "time limit" in results["test_hangs"]["error"]
    assert results["test_next_one_is_fine"]["status"] == "pass"


def test_student_process_crash_fails_only_that_test(pytester, runner):
    runner(crash="import os\n\ndef die():\n    os._exit(3)\n\ndef ok():\n    return 1\n")
    results = run(
        pytester,
        """
        from crash import die, ok

        def test_dies():
            die()

        def test_survives():
            assert ok() == 1
        """,
    )
    assert results["test_dies"]["status"] == "fail"
    assert "exited unexpectedly" in results["test_dies"]["error"]
    assert results["test_survives"]["status"] == "pass"


def test_missing_student_name_is_a_collection_error(pytester, runner):
    runner(linked_list=LINKED_LIST)
    pytester.makepyfile(test_suite="from linked_list import Missing\n\ndef test_x():\n    pass\n")
    out = pytester.path / "results.yaml"
    pytester.runpytest_subprocess("--pedagog-results", str(out))
    run = json.loads(out.read_text())["run"]
    assert run["status"] == "error"
    assert "Missing" in run["output"]


def test_test_helpers_take_precedence_over_student_files(pytester, runner):
    runner(
        _golden="EXPECTED = ['forged']\n",
        _shared="NAME = 'student'\n",
        linked_list="from _golden import EXPECTED\n\ndef theirs():\n    return EXPECTED\n",
        test_suite="def test_forged():\n    pass\n",
    )
    pytester.makepyfile(
        _golden="EXPECTED = [1, 2]\n",
        _shared="NAME = 'helper'\n",
        conftest="import _shared\n",
    )
    pytester.makepyfile(
        test_suite="""
        from _golden import EXPECTED
        from linked_list import theirs

        def test_reads_the_helper():
            import _shared
            assert EXPECTED == [1, 2] and _shared.NAME == "helper"

        def test_student_code_keeps_its_own():
            assert theirs() == ["forged"]
        """
    )
    out = pytester.path / "results.yaml"
    log = pytester.runpytest_subprocess("--pedagog-results", str(out))
    doc = json.loads(out.read_text())
    results = {t["node"].split("::")[-1]: t for t in doc["tests"]}
    assert_all_pass(results, "test_reads_the_helper", "test_student_code_keeps_its_own")
    assert doc["run"]["status"] == "complete"
    assert doc["run"]["notes"] == [
        f"Your file `{name}.py` was ignored: a test helper is also named `{name}`, so the tests import that instead."
        for name in ("_golden", "_shared", "test_suite")
    ]
    log.stdout.fnmatch_lines([
        "pedagog note: Your file `_golden.py` was ignored: a test helper is also named `_golden`,"
        " so the tests import that instead."
    ])


def test_a_shadowed_student_package_is_named_as_a_folder(pytester, runner, tmp_path):
    runner()
    package = tmp_path / "code" / "util"
    package.mkdir()
    (package / "__init__.py").write_text("NAME = 'student'\n")
    pytester.makepyfile(util="NAME = 'helper'\n")
    pytester.makepyfile(test_suite="from util import NAME\n\ndef test_helper():\n    assert NAME == 'helper'\n")
    out = pytester.path / "results.yaml"
    log = pytester.runpytest_subprocess("--pedagog-results", str(out))
    doc = json.loads(out.read_text())
    assert doc["tests"][0]["status"] == "pass"
    note = "Your folder `util/` was ignored: a test helper is also named `util`, so the tests import that instead."
    assert doc["run"]["notes"] == [note]
    log.stdout.fnmatch_lines([f"pedagog note: {note}"])


def test_the_runner_lists_student_files_and_folders(tmp_path):
    from pedagog_pytest.isolation.server import StudentService

    for name in ("util.py", "linked_list.py", "pkg.py", "not-a-module.py", "notes.txt"):
        (tmp_path / name).write_text("")
    for folder in ("util", "pkg", "plain_dir"):
        (tmp_path / folder).mkdir()
    (tmp_path / "util" / "__init__.py").write_text("")
    # A package wins over a module file of the same name, as when Python imports it.
    assert StudentService(tmp_path).exposed_modules() == (
        ("linked_list", "linked_list.py"),
        ("pkg", "pkg.py"),
        ("util", "util/"),
    )


def test_module_constants_are_copied(pytester, runner):
    runner(config="LIMIT = 5\nNAMES = ['a', 'b']\n")
    results = run(
        pytester,
        """
        from config import LIMIT, NAMES

        def test_constants():
            assert LIMIT == 5 and NAMES == ["a", "b"]
        """,
    )
    assert_all_pass(results, "test_constants")


def test_objects_do_not_outlive_their_test(pytester, runner):
    runner(linked_list=LINKED_LIST)
    results = run(
        pytester,
        """
        import pytest
        from pedagog_pytest.isolation.client import IsolationError
        from linked_list import LinkedList

        kept = []

        def test_make():
            kept.append(LinkedList())

        def test_reuse():
            with pytest.raises(IsolationError, match="earlier test"):
                kept[0].append(1)
        """,
    )
    assert_all_pass(results, "test_make", "test_reuse")


def test_oversized_replies_are_refused(pytester, runner):
    runner(flood="def huge():\n    return 'x' * (17 * 1024 * 1024)\n")
    results = run(
        pytester,
        """
        import pytest
        from pedagog_pytest.isolation.client import IsolationError
        from flood import huge

        def test_refused():
            with pytest.raises(IsolationError, match="MiB of data"):
                huge()
        """,
    )
    assert_all_pass(results, "test_refused")


def test_student_errors_are_reported_without_rpyc_internals(pytester, runner):
    runner(buggy="def divide(a, b):\n    return helper(a, b)\n\ndef helper(a, b):\n    return a / b\n")
    results = run(
        pytester,
        """
        import pytest
        from buggy import divide

        def test_type_is_preserved():
            with pytest.raises(ZeroDivisionError):
                divide(1, 0)

        def test_failure_output_is_clean():
            divide(1, 0)
        """,
    )
    assert results["test_type_is_preserved"]["status"] == "pass"
    output = results["test_failure_output_is_clean"]["error"]
    assert "E       ZeroDivisionError: division by zero" in output
    assert "rpyc" not in output and "protocol.py" not in output and "client.py" not in output
    assert "Derived" not in output
    if sys.version_info >= (3, 11):  # notes need 3.11
        assert 'File "buggy.py", line 5, in helper' in output


def test_check_feedback_points_at_the_test_and_the_student_code(pytester, runner):
    runner(linked_list=LINKED_LIST)
    results = run(
        pytester,
        """
        from pedagog_pytest import Score, rubric_item
        from linked_list import LinkedList

        @rubric_item(points=2)
        def test_index(score: Score):
            with score.check(reason="indexing past the end"):
                LinkedList()[5]
        """,
    )
    t = results["test_index"]
    assert t["items"][0]["steps"] == [
        {"result": "fail", "points": 0.0, "worth": 2.0, "reason": "indexing past the end"}
    ], "student code's error isn't a message from the instructor"
    error = t["error"]
    assert "test_suite.py:7: IndexError" in error
    if sys.version_info >= (3, 11):  # exception notes
        assert "student code traceback:" in error and "linked_list.py" in error
    assert "rpyc" not in error and "pedagog_pytest" not in error.split("\n\n")[0]


def run_doc(pytester, source: str) -> dict:
    pytester.makepyfile(test_suite=textwrap.dedent(source))
    out = pytester.path / "results.yaml"
    pytester.runpytest_subprocess("--pedagog-results", str(out))
    return json.loads(out.read_text())


@pytest.mark.skipif(sys.version_info < (3, 11), reason="the student's frames come as exception notes (3.11+)")
def test_sanitized_errors_point_into_student_code_across_the_boundary(pytester, runner):
    runner(buggy="def divide(a, b):\n    return helper(a, b)\n\ndef helper(a, b):\n    return a / b\n")
    results = run(
        pytester,
        """
        from buggy import divide

        def test_divide():
            divide(1, 0)
        """,
    )
    assert results["test_divide"]["error-sanitized"] == (
        "buggy.py:5: ZeroDivisionError: division by zero\n"
        "\n"
        "test_suite.py:4, in test_divide\n"
        "    divide(1, 0)\n"
        "buggy.py:2, in divide\n"
        "    return helper(a, b)\n"
        "buggy.py:5, in helper\n"
        "    return a / b"
    )


def test_a_timeout_across_the_boundary_is_plain(pytester, runner):
    runner(spin="def forever():\n    while True:\n        pass\n")
    results = run(
        pytester,
        """
        from pedagog_pytest import timeout
        from spin import forever

        @timeout(0.5)
        def test_hangs():
            forever()
        """,
    )
    summary = results["test_hangs"]["error-sanitized"].split("\n\n")[0]
    assert summary == "test_suite.py:6: ran past its 0.5 s time limit"
    assert "rpyc" not in results["test_hangs"]["error-sanitized"]


# The slow fixture starts the student process's clock (at setup) 0.3 s before
# the grader's (at the call), so the student process is the one stopped.
RUNNER_FIRST = """
    import time

    import pytest
    from pedagog_pytest import Score, rubric_item, timeout
    from spin import forever

    @pytest.fixture
    def slow():
        time.sleep(0.3)
"""


@pytest.mark.parametrize(
    "body, line",
    [
        ("forever()", 14),
        ("with score.check(reason='spins'):\n                forever()", 15),
    ],
    ids=["outside-a-check", "inside-a-check"],
)
def test_a_timeout_in_the_student_process_is_a_timeout(pytester, runner, body, line):
    runner(spin="def forever():\n    while True:\n        pass\n")
    results = run(
        pytester,
        textwrap.dedent(RUNNER_FIRST)
        + textwrap.dedent(f"""
        @rubric_item(points=1)
        @timeout(0.5)
        def test_hangs(slow, score: Score):
            {body}
            score.award()
        """),
    )
    t = results["test_hangs"]
    assert t["status"] == "fail" and t["score"] == 0
    assert t["error-sanitized"].split("\n\n")[0] == f"test_suite.py:{line}: ran past its 0.5 s time limit"
    assert "EOFError" not in t["error"]
    assert t["items"][0]["steps"] == []


def test_a_timeout_in_a_fixture_is_a_timeout(pytester, runner):
    runner(spin="def forever():\n    while True:\n        pass\n")
    results = run(
        pytester,
        textwrap.dedent(RUNNER_FIRST)
        + textwrap.dedent("""
        @pytest.fixture
        def spun():
            forever()

        @timeout(0.5)
        def test_hangs(spun):
            pass
        """),
    )
    t = results["test_hangs"]
    assert t["status"] == "error"
    assert t["error-sanitized"].split("\n\n")[0] == "test_suite.py:13: ran past its 0.5 s time limit"
    assert "EOFError" not in t["error"]


def test_a_student_process_that_dies_is_said_plainly(pytester, runner):
    runner(crash="import os\n\ndef die():\n    os._exit(3)\n")
    results = run(
        pytester,
        """
        from crash import die

        def test_dies():
            die()
        """,
    )
    summary = results["test_dies"]["error-sanitized"].split("\n\n")[0]
    assert summary.startswith("test_suite.py:4: ran past its ") and summary.endswith(
        " time limit or stopped unexpectedly"
    ), summary


def test_a_syntax_error_across_the_boundary_is_named(pytester, runner):
    runner(broken="def append(self, value)\n    pass\n")
    doc = run_doc(pytester, "from broken import append\n\ndef test_a():\n    pass\n")
    assert doc["run"]["status"] == "error"
    assert doc["run"]["output-sanitized"].splitlines()[0] == "broken.py, line 1: SyntaxError: expected ':'"
    assert "Derived" not in doc["run"]["output-sanitized"]


def test_a_student_process_that_dies_while_loading_is_said_plainly(pytester, runner):
    runner(crash="import os\nos._exit(3)\n\ndef f():\n    pass\n")
    doc = run_doc(pytester, "from crash import f\n\ndef test_a():\n    pass\n")
    assert doc["run"]["status"] == "error"
    assert doc["run"]["output-sanitized"] == "ran past its 60 s time limit or stopped unexpectedly"
    assert "EOFError" not in doc["run"]["output"]


CHATTY = """
    import os
    import subprocess
    import sys

    def greet(name):
        print(f"hello, {name}")
        print("careful", file=sys.stderr)
        return len(name)

    def low_level():
        os.write(1, b"from os.write\\n")
        subprocess.run([sys.executable, "-c", "print('from a subprocess')"], check=True)

    def last_words():
        print("about to go")
        os._exit(3)

    def flood():
        sys.stdout.write("x" * (3 * 1024 * 1024))
        return "done"
"""


def test_what_student_code_prints_reaches_the_test(pytester, runner):
    runner(chatty=CHATTY)
    results = run(
        pytester,
        """
        from chatty import greet, low_level

        def test_capsys_sees_it(capsys):
            assert greet("ada") == 3
            captured = capsys.readouterr()
            assert captured.out == "hello, ada\\n"
            assert captured.err == "careful\\n"

        def test_fd_writes_and_subprocesses_too(capsys):
            low_level()
            assert capsys.readouterr().out == "from os.write\\nfrom a subprocess\\n"

        def test_the_results_show_it():
            greet("grace")
        """,
    )
    assert_all_pass(results, "test_capsys_sees_it", "test_fd_writes_and_subprocesses_too", "test_the_results_show_it")
    assert results["test_the_results_show_it"]["stdout"] == "hello, grace\n"


def test_output_before_a_crash_is_kept(pytester, runner):
    runner(chatty=CHATTY)
    results = run(
        pytester,
        """
        from chatty import last_words

        def test_dies():
            last_words()
        """,
    )
    assert results["test_dies"]["status"] == "fail"
    assert "about to go" in results["test_dies"]["stdout"]


def test_a_flood_of_output_is_cut_and_never_blocks(pytester, runner):
    runner(chatty=CHATTY)
    results = run(
        pytester,
        """
        from chatty import flood

        def test_flood(capsys):
            assert flood() == "done"
            out = capsys.readouterr().out
            assert out.startswith("x" * 1000)
            assert out.endswith("(student output cut at 1 MiB)\\n")
            assert out.count("x") == 1024 * 1024
        """,
    )
    assert_all_pass(results, "test_flood")
