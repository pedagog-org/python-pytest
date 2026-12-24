"""Sanitizer reports and crashes, in the student's terms."""

import signal

from pedagog_c_cpp.execute import describe_sanitizer, environment, interpret, limits
from pedagog_c_cpp.runner.client import Limits, Result

CODE = "/work/runner/code"

ASAN = f"""=================================================================
==8==ERROR: AddressSanitizer: heap-use-after-free on address 0xfc1fac9e0010 at pc 0xaaaaac360d1c bp 0x1 sp 0x2
READ of size 4 at 0xfc1fac9e0010 thread T0
    #0 0xaaaaac360d18 in AVL<int>::remove_node(Node*, int) {CODE}/avl.cpp:88
    #1 0xaaaaac360d19 in main {CODE}/main.cpp:12:5
    #2 0xffffad6c73fc  (/lib/aarch64-linux-gnu/libc.so.6+0x273fc) (BuildId: 31be)

0xfc1fac9e0010 is located 0 bytes inside of 4-byte region [0xfc1fac9e0010,0xfc1fac9e0014)
freed by thread T0 here:
    #0 0xffffae32fd5c in free ../../../../src/libsanitizer/asan/asan_malloc_linux.cpp:51
    #1 0xaaaaac360cc8 in AVL<int>::remove(int) {CODE}/avl.cpp:121

previously allocated by thread T0 here:
    #0 0xffffae330d94 in malloc ../../../../src/libsanitizer/asan/asan_malloc_linux.cpp:67
    #1 0xaaaaac360cc0 in AVL<int>::insert(int) {CODE}/avl.cpp:42

SUMMARY: AddressSanitizer: heap-use-after-free {CODE}/avl.cpp:88 in main
"""

LEAKS = f"""
=================================================================
==9==ERROR: LeakSanitizer: detected memory leaks

Direct leak of 96 byte(s) in 2 object(s) allocated from:
    #0 0xffff in operator new(unsigned long) ../../../../src/libsanitizer/asan/asan_new_delete.cpp:95
    #1 0xaaaa in AVL<int>::insert(int) {CODE}/avl.cpp:42

Indirect leak of 48 byte(s) in 1 object(s) allocated from:
    #0 0xffff in operator new(unsigned long) ../../../../src/libsanitizer/asan/asan_new_delete.cpp:95
    #1 0xaaaa in AVL<int>::insert(int) {CODE}/avl.cpp:42

SUMMARY: AddressSanitizer: 144 byte(s) leaked in 3 allocation(s).
"""


def test_asan_reports_name_the_bug_and_the_students_lines():
    errors, leaks = describe_sanitizer(ASAN, CODE)
    assert errors == (
        "AddressSanitizer found a heap-use-after-free\n"
        "  avl.cpp:88, in AVL<int>::remove_node(Node*, int)\n"
        "  main.cpp:12, in main\n"
        "  freed at avl.cpp:121, in AVL<int>::remove(int)\n"
        "  allocated at avl.cpp:42, in AVL<int>::insert(int)"
    )
    assert leaks == ""


def test_leaks_are_summed_with_where_they_were_allocated():
    errors, leaks = describe_sanitizer(LEAKS, CODE)
    assert errors == ""
    assert leaks == "3 blocks (144 bytes) still allocated at exit\n  allocated at avl.cpp:42, in AVL<int>::insert(int)"


def test_ubsan_keeps_its_line_without_the_path():
    errors, _ = describe_sanitizer(
        f"{CODE}/b.cpp:4:12: runtime error: signed integer overflow: 1 + 2147483647 cannot be represented in type 'int'\n"
        f"    #0 0xaaaa in main {CODE}/b.cpp:4\n",
        CODE,
    )
    assert errors == (
        "b.cpp:4:12: runtime error: signed integer overflow: 1 + 2147483647 cannot be represented in type 'int'\n"
        "  b.cpp:4, in main"
    )


def result(**kw):
    base = dict(exit_code=0, signal=None, timed_out=False, output_exceeded=None, seconds=0.1, cpu_seconds=0.1,
                max_rss_kb=1, stdout=b"", stderr=b"", collected={})
    base.update(kw)
    return Result(**base)


def test_problems_in_words():
    used = Limits(timeout=2, cpu_seconds=3, output_bytes=1 << 20)
    assert interpret(result(timed_out=True, signal=9, exit_code=None), used, CODE, "fail", "report").problem == (
        "it timed out: still running after 2 seconds"
    )
    crash = interpret(result(signal=signal.SIGSEGV, exit_code=None, stderr=b"debug\n"), used, CODE, "fail", "report")
    assert crash.problem == (
        "it crashed with a segmentation fault (it touched memory it doesn't own) (SIGSEGV)\n"
        "  it printed to stderr:\ndebug"
    )
    asan = interpret(result(exit_code=1, collected={"sanitizer.8": ASAN}), used, CODE, "fail", "report")
    assert asan.problem.startswith("it crashed: AddressSanitizer found a heap-use-after-free")
    reported = interpret(result(exit_code=0, collected={"sanitizer.8": ASAN}), used, CODE, "report", "report")
    assert reported.problem is None and reported.sanitizer_report.startswith("AddressSanitizer")
    leaked = interpret(result(collected={"sanitizer.9": LEAKS}), used, CODE, "fail", "fail")
    assert leaked.problem.startswith("it leaked memory: 3 blocks (144 bytes)")
    assert interpret(result(collected={"sanitizer.9": LEAKS}), used, CODE, "fail", "report").problem is None
    loud = interpret(result(output_exceeded="stdout", signal=9, exit_code=None), used, CODE, "fail", "report")
    assert loud.problem.startswith("it printed more than 1024 KB to stdout")
    oom = interpret(result(signal=signal.SIGABRT, exit_code=None,
                           stderr=b"terminate called after throwing an instance of 'std::bad_alloc'"),
                    used, CODE, "fail", "report")
    assert oom.problem.startswith("it ran out of memory")


def test_require_ok():
    run = interpret(result(exit_code=3), Limits(), CODE, "fail", "report")
    try:
        run.require_ok()
    except AssertionError as e:
        assert str(e) == "it exited with code 3"
    else:
        raise AssertionError("expected ProgramFailed")
    run.require_ok(exit_code=None)


def test_limits_and_environment_by_build():
    sanitized = limits("sanitized", 2, 64, 8, 1024)
    assert sanitized.memory_mb is None and sanitized.cpu_seconds == 3
    assert limits("optimized", 2, 64, 64, 1024).memory_mb == 64
    unlimited = limits("sanitized", None, 64, 8, 1024)
    assert unlimited.timeout is None and unlimited.cpu_seconds is None, "no time limit: no CPU backstop either"
    env = environment("sanitized", "fail", "report", 64)
    assert "hard_rss_limit_mb=64" in env["ASAN_OPTIONS"] and env["LSAN_OPTIONS"] == "exitcode=0"
    assert "print_stacktrace=1" in env["UBSAN_OPTIONS"]
    assert environment("optimized", "fail", "report", 64) == {}
