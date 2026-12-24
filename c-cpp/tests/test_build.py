"""Building the code under test: each file by its language, the program from
``nm``, diagnostics for students, and "Compiles cleanly"."""


from conftest import by_name, needs_gcc
from pedagog_c_cpp import diagnostics
from pedagog_c_cpp.build import cpus

PROGRAM_CHECK = """
    from pedagog_c_cpp.plugin import state

    def test_program(request):
        run = state(request.config)
        built = run.build()
        assert built.program is not None
        result = run.runner.exec([built.program], stdin=b"20 22\\n")
        print(result.stdout.decode(), end="")
        assert result.ok, result
"""

def plain(text: str) -> str:
    """gcc quotes names with ‘’ in a UTF-8 locale and '' otherwise."""
    return text.replace("‘", "'").replace("’", "'")


ADD_C = """
    #include <stdio.h>
    int main(void) {
        int a, b;
        if (scanf("%d %d", &a, &b) != 2) return 1;
        printf("%d\\n", a + b);
        return 0;
    }
"""


@needs_gcc
def test_a_c_program_builds_and_runs(assignment):
    assignment.code({"add.c": ADD_C})
    assignment.test_files({"test_program.py": PROGRAM_CHECK})
    results = assignment.run()
    assert results["run"]["status"] == "complete", results["run"]
    test = by_name(results)["test_program"]
    assert test["status"] == "pass", test["error"]
    assert test["stdout"] == "42\n"
    assert (assignment.root / "build" / "sanitized" / "program").exists()


@needs_gcc
def test_c_and_cpp_files_compile_by_their_language_and_link_as_cpp(assignment):
    assignment.code({
        "sum.h": '#ifdef __cplusplus\nextern "C" {\n#endif\nint sum(int a, int b);\n#ifdef __cplusplus\n}\n#endif\n',
        # Valid C, not C++: implicit conversion from void*.
        "sum.c": "#include <stdlib.h>\n#include \"sum.h\"\nint sum(int a, int b) { int *p = malloc(sizeof *p); *p = a + b; int r = *p; free(p); return r; }\n",
        "main.cpp": "#include <iostream>\n#include \"sum.h\"\nint main() { int a, b; std::cin >> a >> b; std::cout << sum(a, b) << '\\n'; }\n",
    })
    assignment.test_files({"test_program.py": PROGRAM_CHECK})
    results = assignment.run()
    assert results["run"]["status"] == "complete", results["run"]["output"]
    assert by_name(results)["test_program"]["stdout"] == "42\n"


@needs_gcc
def test_code_that_doesnt_compile_is_a_run_error_with_the_compilers_messages(assignment):
    assignment.code({"add.c": "int main(void) {\n    return heigth;\n}\n"})
    assignment.test_files({"test_program.py": PROGRAM_CHECK})
    results = assignment.run()
    assert results["run"]["status"] == "error"
    assert results["tests"] == [], "nothing runs"
    student = plain(results["run"]["output-sanitized"])
    assert student.startswith("add.c:2:12: error: 'heigth' undeclared"), student
    assert "  2 |     return heigth;\n    |            ^~~~~~\n" in student
    assert student.count("return heigth") == 1, "a note at the same place doesn't repeat the line"
    assert "build/" not in student and "$ " not in student and str(assignment.root) not in student
    staff = results["run"]["output"]
    assert "$ gcc -std=c17 -Wall -g -O1" in staff and "-c add.c" in staff
    assert "didn't build" in assignment.result.stdout.str()


@needs_gcc
def test_a_missing_function_is_named(assignment):
    assignment.code({"main.c": "int helper(int);\nint main(void) { return helper(1); }\n"})
    results = assignment.run()
    student = results["run"]["output-sanitized"]
    assert "error: undefined reference to `helper`" in student, student
    assert "= help: `helper` is used but never defined" in student
    assert "/usr/bin/ld" not in student and "collect2" not in student and "build/" not in student
    assert "main.c" in student


@needs_gcc
def test_two_mains_are_an_error_naming_both(assignment):
    assignment.code({"a.c": "int main(void) { return 0; }\n", "b.c": "int main(void) { return 1; }\n"})
    results = assignment.run()
    assert results["run"]["output-sanitized"] == (
        "error: `a.c` and `b.c` both define `main`\n  = help: a program has one `main`; remove the others"
    )


@needs_gcc
def test_no_main_means_no_program(assignment):
    assignment.code({"lib.c": "int twice(int x) { return 2 * x; }\n"})
    assignment.test_files({"test_lib.py": """
        from pedagog_c_cpp.plugin import state

        def test_no_program(request):
            built = state(request.config).build()
            assert built.program is None and list(built.objects) == ["lib.c"]
        """})
    results = assignment.run()
    assert by_name(results)["test_no_program"]["status"] == "pass"


@needs_gcc
def test_the_program_option_must_define_main(assignment):
    assignment.code({"lib.c": "int twice(int x) { return 2 * x; }\n", "main.c": "int main(void) { return 0; }\n"})
    results = assignment.run({"program": "lib.c"})
    assert results["run"]["output-sanitized"].startswith("error: `lib.c` doesn't define `main`")
    results = assignment.run({"program": "nope.c"})
    assert "error: the program `nope.c` isn't one of the files compiled" in results["run"]["output-sanitized"]


@needs_gcc
def test_sources_pick_files_and_a_glob_matching_nothing_says_so(assignment):
    assignment.code({"src/add.c": ADD_C, "scratch/broken.c": "this isn't C\n"})
    assignment.test_files({"test_program.py": PROGRAM_CHECK})
    results = assignment.run({"sources": ["src/*.c"]})
    assert by_name(results)["test_program"]["stdout"] == "42\n"
    results = assignment.run({"sources": ["source/*.c"]})
    assert results["run"]["output-sanitized"].startswith("error: no submitted file matches `source/*.c`")
    assert "the submitted .c and .cpp files: `scratch/broken.c`, `src/add.c`" in results["run"]["output-sanitized"]


@needs_gcc
def test_nothing_to_compile_says_what_to_submit(assignment):
    assignment.code({"only.h": "int f(void);\n"})
    results = assignment.run()
    assert results["run"]["output-sanitized"].startswith("error: no .c or .cpp files were submitted")


@needs_gcc
def test_language_sets_the_standard_for_its_kind_of_file(assignment):
    assignment.code({"main.cpp": "consteval int f() { return 1; }\nint main() { return f() - 1; }\n"})
    assert assignment.run()["run"]["status"] == "error", "consteval is C++20"
    assert assignment.run({"language": "c++20"})["run"]["status"] == "complete"


@needs_gcc
def test_sanitizers_off_builds_only_the_optimized_program(assignment):
    assignment.code({"add.c": ADD_C})
    assignment.test_files({"test_program.py": PROGRAM_CHECK})
    results = assignment.run({"sanitizers": "off"})
    assert by_name(results)["test_program"]["stdout"] == "42\n"
    assert (assignment.root / "build" / "optimized" / "program").exists()
    assert not (assignment.root / "build" / "sanitized").exists()


@needs_gcc
def test_compiles_cleanly_is_worth_its_points_without_warnings(assignment):
    assignment.code({"add.c": ADD_C})
    test = by_name(assignment.run({"warnings": {"points": 2}}))["Compiles cleanly"]
    assert (test["status"], test["score"], test["max"]) == ("pass", 2.0, 2.0)
    assert test["id"] == "compiles-cleanly"
    assert test["items"][0]["steps"] == [{"result": "pass", "points": 2.0, "worth": 2.0, "reason": "no warnings"}]


@needs_gcc
def test_compiles_cleanly_lists_the_warnings(assignment):
    assignment.code({"add.c": "int main(void) {\n    int unused;\n    return 0;\n}\n"})
    test = by_name(assignment.run({"warnings": {"points": 2}}))["Compiles cleanly"]
    assert (test["status"], test["score"]) == ("fail", 0.0)
    message = plain(test["items"][0]["steps"][0]["message"])
    assert message.startswith("1 warning:\nadd.c:2:9: warning: unused variable 'unused' [-Wunused-variable]")
    assert test["error-sanitized"].startswith("1 warning:\nadd.c:2:9")
    unscored = by_name(assignment.run({"warnings": {"points": 0}}))["Compiles cleanly"]
    assert (unscored["status"], unscored["max"]) == ("fail", 0.0)
    assert "unused variable" in unscored["error-sanitized"]


def test_diagnostics_parse_gccs_json_and_the_drivers_lines():
    stderr = (
        'g++: warning: something from the driver\n'
        '[{"kind": "error", "message": "boom", "children": [{"kind": "note", "message": "here",\n'
        '  "locations": []}], "locations": [{"caret": {"file": "a.c", "line": 1, "column": 5},\n'
        '  "finish": {"file": "a.c", "line": 1, "column": 7}}]}]\n'
    )
    found, plain = diagnostics.parse(stderr)
    assert plain == ["g++: warning: something from the driver"]
    assert [d.message for d in found] == ["boom"] and found[0].children[0].message == "here"
    assert diagnostics.parse("plain only\n") == ([], ["plain only"])


def test_diagnostics_render_the_line_with_a_caret(tmp_path):
    (tmp_path / "a.c").write_text("int x = yy;\n")
    d = diagnostics.Diagnostic("error", "‘yy’ undeclared", diagnostics.Location("a.c", 1, 9, 10))
    assert diagnostics.render(d, tmp_path) == [
        "a.c:1:9: error: ‘yy’ undeclared",
        "  1 | int x = yy;",
        "    |         ^~",
    ]
    many = [diagnostics.Diagnostic("warning", f"w{i}", None) for i in range(30)]
    assert diagnostics.render_all(many, tmp_path).endswith("warning: w24\n... and 5 more")


def test_linker_messages_lose_their_paths():
    stderr = (
        "/usr/bin/ld: build/sanitized/000-main.o: in function `main':\n"
        "/work/runner/code/main.c:2:(.text+0x8): undefined reference to `helper'\n"
        "collect2: error: ld returned 1 exit status\n"
    )
    text = diagnostics.linker(stderr, {"build/sanitized/000-main.o": "main.c"}, "/work/runner/code")
    assert text == (
        "main.c: in function `main':\n"
        "main.c:2: error: undefined reference to `helper`\n"
        "  = help: `helper` is used but never defined: check the spelling and the parameters, "
        "and that the file defining it was submitted"
    )


def test_parallel_compiles_use_the_pods_cpus():
    assert cpus() >= 1
