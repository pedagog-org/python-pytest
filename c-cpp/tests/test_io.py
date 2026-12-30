"""I/O tests and Python checks, end to end against the runner."""

from conftest import by_name, needs_gcc

ADD = """
    #include <stdio.h>
    int main(void) {
        long a, b;
        while (scanf("%ld %ld", &a, &b) == 2) printf("%ld\\n", a + b);
        return 0;
    }
"""

pytestmark = needs_gcc


def test_without_cases_yaml_each_case_passes_or_fails(assignment):
    assignment.code({"add.c": ADD})
    assignment.test_files({"io/one.in": "1 2\n", "io/one.out": "3\n", "io/two.in": "2 2\n", "io/two.out": "5\n"})
    results = assignment.run()
    tests = by_name(results)
    assert tests["io[one]"]["status"] == "pass" and tests["io[one]"]["stdout"] == "3\n"
    bad = tests["io[two]"]
    assert (bad["status"], bad["score"], bad["max"]) == ("fail", 0.0, 0.0)
    assert bad["error-sanitized"] == "line 1 differs\n  expected: 5\n  printed:  4"


def test_scored_tests_split_points_and_each_case_is_a_step(assignment):
    assignment.code({"add.c": ADD})
    assignment.test_files({
        "io/a.in": "1 1\n", "io/a.out": "2\n", "io/b.in": "1 2\n", "io/b.out": "4\n",
        "io/cases.yaml": "tests:\n  - { name: Sums, cases: '*', points: 4, id: sums, number: '1' }\n"
                         "  - { name: All or nothing, cases: '*', points: 2, scoring: all }\n",
    })
    tests = by_name(assignment.run())
    sums = tests["Sums"]
    assert (sums["status"], sums["score"], sums["max"], sums["number"]) == ("fail", 2.0, 4.0, "1")
    steps = sums["items"][0]["steps"]
    assert [(s["reason"], s["result"], s["points"]) for s in steps] == [("a", "pass", 2.0), ("b", "fail", 0.0)]
    assert "message" not in steps[1], "wrong output is in the error, which says what was expected"
    assert sums["error-sanitized"] == "b: line 1 differs\n  expected: 4\n  printed:  3"
    assert sums["stdout"] == "--- a ---\n2\n--- b ---\n3\n"
    assert tests["All or nothing"]["score"] == 0.0


def test_crashes_timeouts_and_exit_codes_are_feedback(assignment):
    assignment.code({"prog.c": """
        #include <stdio.h>
        #include <stdlib.h>
        #include <string.h>
        int main(void) {
            char cmd[16] = "";
            if (scanf("%15s", cmd) != 1) return 0;
            if (!strcmp(cmd, "loop")) for (;;) {}
            if (!strcmp(cmd, "segv")) { int *p = NULL; *p = 1; }
            if (!strcmp(cmd, "uaf")) { int *p = malloc(4); free(p); return p[0]; }
            if (!strcmp(cmd, "exit")) return 3;
            puts("ok");
            return 0;
        }
    """})
    files = {}
    for name in ("loop", "segv", "uaf", "exit"):
        files[f"io/{name}.in"] = f"{name}\n"
        files[f"io/{name}.out"] = "ok\n"
    files["io/cases.yaml"] = "defaults: { timeout: 0.5 }\ntests:\n  - { cases: '*', points: 1 }\n"
    assignment.test_files(files)
    tests = by_name(assignment.run())
    message = {n: tests[f"io[{n}]"]["items"][0]["steps"][0].get("message") for n in ("loop", "segv", "uaf", "exit")}
    assert message["loop"] == "it timed out: still running after 0.5 seconds"
    # UBSan sees the null store before it faults.
    assert message["segv"] == "it crashed: prog.c:9:51: runtime error: store to null pointer of type 'int'\n  prog.c:9, in main"
    assert message["uaf"].startswith("it crashed: AddressSanitizer found a heap-use-after-free")
    assert "freed at prog.c:10, in main" in message["uaf"]
    assert message["exit"] == "it exited with code 3, not 0"


def test_timeout_none_runs_with_no_time_limit(assignment):
    assignment.code({"slow.c": """
        #define _POSIX_C_SOURCE 200809L
        #include <stdio.h>
        #include <time.h>
        int main(void) { nanosleep(&(struct timespec){1, 0}, NULL); puts("done"); return 0; }
    """})
    assignment.test_files({
        "io/a.in": "", "io/a.out": "done\n", "io/b.in": "", "io/b.out": "done\n",
        "io/cases.yaml": "defaults: { timeout: 0.3 }\ntests:\n  - { cases: a, timeout: none }\n  - { cases: b }\n",
        "test_slow.py": """
            def test_no_limit(program):
                program.run(timeout=None).require_ok()

            def test_the_options_none(program):
                program.run().require_ok()

            def test_a_timeout_of_0(program):
                program.run(timeout=0)
            """,
    })
    tests = by_name(assignment.run({"defaults": {"timeout": None}}))
    assert tests["io[a]"]["status"] == "pass", tests["io[a]"].get("error")
    assert tests["io[b]"]["error"] == "it timed out: still running after 0.3 seconds"
    assert tests["test_no_limit"]["status"] == "pass", tests["test_no_limit"].get("error")
    assert tests["test_the_options_none"]["status"] == "pass", tests["test_the_options_none"].get("error")
    assert "error: `program.run(timeout=...)` must be more than 0 seconds; it's `0`" in tests["test_a_timeout_of_0"]["error"]


def test_the_optimized_build_and_its_memory_limit(assignment):
    assignment.code({"hog.c": """
        #include <stdio.h>
        #include <stdlib.h>
        #include <string.h>
        int main(void) {
            size_t mb; if (scanf("%zu", &mb) != 1) return 1;
            char *p = malloc(mb << 20);
            if (!p) { puts("no memory"); return 0; }
            memset(p, 1, mb << 20);
            puts("ok");
            return 0;
        }
    """})
    assignment.test_files({"io/small.in": "8\n", "io/small.out": "ok\n", "io/big.in": "200\n", "io/big.out": "ok\n",
                           "io/cases.yaml": "defaults: { build: optimized, memory_mb: 64 }\ntests:\n  - cases: '*'\n"})
    tests = by_name(assignment.run())
    assert tests["io[small]"]["status"] == "pass"
    assert tests["io[big]"]["status"] == "fail" and "printed:  no memory" in tests["io[big]"]["error"]
    assert (assignment.root / "build" / "optimized" / "program").exists()


def test_args_exit_code_any_and_comparators(assignment):
    assignment.code({"echo.c": """
        #include <stdio.h>
        int main(int argc, char **argv) { for (int i = 1; i < argc; i++) printf("%s  ", argv[i]); puts("3.14159"); return 2; }
    """})
    assignment.test_files({"io/a.in": "", "io/a.out": "x y 3.1416\n", "io/cases.yaml": (
        "tests:\n  - { name: Args, cases: a, args: [x, y], exit_code: any, compare: 'float(1e-4)' }\n"
    )})
    assert by_name(assignment.run())["Args"]["status"] == "pass"


def test_python_checks_judge_a_case(assignment):
    assignment.code({"add.c": ADD})
    assignment.test_files({
        "io/a.in": "1 1\n",
        "io/check_sum.py": "def check(case, run):\n    return run.stdout == b'2\\n' or f'wanted 2, got {run.stdout!r}'\n",
        "io/cases.yaml": "tests:\n  - { name: Checked, cases: a, compare: 'check_sum.py::check', points: 1 }\n",
    })
    assert by_name(assignment.run())["Checked"]["score"] == 1.0


def test_the_program_fixture_and_io_case_in_special_checks(assignment):
    assignment.code({"add.c": ADD})
    assignment.test_files({
        "io/judge1.in": "40 2\n", "io/judge1.out": "42\n",
        "io/cases.yaml": "tests: []\n",
        "test_special.py": """
            from pedagog_pytest import Score, rubric_item
            from pedagog_c_cpp import io_case

            @rubric_item("Adds", points=2)
            def test_adds(score: Score, program):
                case = io_case("judge1")
                run = program.run(stdin=case.input, timeout=2)
                with score.check(points=1, reason="judge1"):
                    run.require_ok()
                    assert run.stdout == case.expected, "wrong sum"
                with score.check(points=1, reason="crash"):
                    program.run(stdin="x", args=["--oops"]).require_ok(exit_code=1)
            """,
    })
    test = by_name(assignment.run())["Adds"]
    assert test["score"] == 1.0, test["error"]
    assert test["items"][0]["steps"][1]["message"] == "it exited with code 0"


def test_io_tests_without_a_program_are_an_error(assignment):
    assignment.code({"lib.c": "int twice(int x) { return 2 * x; }\n"})
    assignment.test_files({"io/a.in": "", "io/a.out": ""})
    results = assignment.run()
    assert results["run"]["status"] == "error"
    assert results["run"]["output-sanitized"].startswith("error: none of your files defines `main`")


def test_mistakes_in_the_tests_dont_blame_the_student(assignment):
    assignment.code({"add.c": ADD})
    assignment.test_files({"io/a.in": "", "io/a.out": "", "io/cases.yaml": "tests:\n  - { cases: '*', pionts: 1 }\n"})
    results = assignment.run()
    assert results["run"]["status"] == "error"
    assert results["run"]["output-sanitized"] == (
        "The tests couldn't run because of a problem in the tests, not in your code."
    )
    assert "did you mean `points`?" in results["run"]["output"]
    assert not (assignment.root / "build").exists(), "nothing compiles when the tests are wrong"


def test_unit_tests_arent_run_yet(assignment):
    assignment.code({"add.c": ADD})
    assignment.test_files({"unit/insert_test.cpp": "// later\n"})
    results = assignment.run()
    assert "holds unit tests, which c-cpp:1 doesn't run yet" in results["run"]["output"]
