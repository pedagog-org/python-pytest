# Spike: C/C++ unit testing with libclang 15 (pedagog-c-cpp)

Measured on 2026-12-21. The plan is pedagog PR #219 (`docs/plans/2026-12-21-cpp-testing.md`). This
spike assumes the decisions made since: `pedagog-c-cpp` rewrites at run time in each grading pod,
and libclang 15 is loaded at run time (clang-sys `runtime`) from Ubuntu 22.04's packages.
Nothing here is merged.

**Machine:** Apple M5 (10 cores), podman 6.2.1, podman machine (applehv, 6 vCPU, 8 GiB, kernel
7.1.10 aarch64, 4 KiB pages, Yama `ptrace_scope=0`). Image: `Containerfile` (Ubuntu 22.04,
g++ 11.4/12.3 from jammy, g++ 13.4 from the ubuntu-toolchain-r PPA as in recipes' `gcc/13.yaml`,
`libclang1-15` + `libclang-common-15-dev` 15.0.7). amd64 ran under qemu: it shows correctness,
not timings. kind: `kind-pedagog`, one node (arm64, containerd 2.3.4, same kernel).

**Layout:** `probe/` (Rust, clang-sys 1.9.1 with `runtime` + `clang_15_0`, no other direct
dependencies), `fixtures/` (an `avl.hpp` interface, a `pedagog.hpp` stand-in, a realistic test file
and helper header), `sanitize/`, `link/`, `compile/`, the scripts, and `results/` (raw output of
every run quoted below).

## Summary

| # | Question | Answer |
| --- | --- | --- |
| 1 | Does libclang 15 expose what the rewriter needs? | **Yes for C++17, with 5 workarounds.** All 32 constructs found, with the same output on arm64 and amd64. **No for C++20 range pipelines** (`v \| views::filter(...)`): libclang 15 can't parse them with libstdc++ 11, 12 or 13. libclang 18 can. |
| 2 | Startup version check | `clang_getClangVersion()` → parse the major version → exit 2 with a message. clang-sys's own `version()` can't tell 12 from 15. |
| 3 | ASan + UBSan + LSan on arm64 | Every planted bug is reported, under podman and in a kind pod with the grading security context. LSan works as uid 901 without `SYS_PTRACE`, with no-new-privileges and RuntimeDefault seccomp. |
| 4 | Link throughput | Buffered one-way: 135–235 M frames/s. Round trips: **55 k/s** (18 µs) across cores and 352 k/s (2.8 µs) on one core. Round trips are what costs. |
| 5 | Compile + rewrite per submission (5 files, 30 cases) | **About 22 s on the M5 with a TU per case**, roughly 2 min on a Pi 5. With one TU per test file, about 6.3 s (Pi 5 about 35 s). |
| 6 | Plan changes | See "Surprises": C++20 ranges, image size, callback round trips (`Counted<T>`), compile cost, helper templates, range-for, macro extents, thread-local loading. |

## 1. What libclang 15 exposes

**Method.** `probe constructs` parses `fixtures/tests/rotation_test.cpp` (C++17, `-Iinclude
-Istarter`). The fixtures include a class template `AVL<K>` with a nested iterator, a plain class
`Interpreter`, `operator<<` as a free function template, a template and a `std::function`
callback, a static member, an `extern` global, an `explicit operator bool`, and the author's helper
`checks.hpp`. Each construct line ends in `// @c NAME: Kind`. The probe checks that a cursor of
that kind starts on that line, and it prints every cursor starting there with:

- its kind;
- its file extent and its expansion extent;
- its text, from tokens;
- its type and canonical type;
- for references, the declaration and whether that declaration is in the interface file;
- for operators, the operator from tokens;
- for anything inside a check macro, the macro's name and the argument it sits in.

**Results** (`results/constructs-arm64.txt`; `constructs-amd64.txt` is identical apart from the
triple):

- Parse 0 errors; 803 cursors in the test and helper; **32/32 constructs found**.
- Per construct:

| Construct | Cursor | Interface decision (declaration location) | Notes |
| --- | --- | --- | --- |
| `AVL<int> t;` | VarDecl + TemplateRef + CallExpr `AVL` (default constructor) | TemplateRef → ClassTemplate avl.hpp:21; ctor → avl.hpp:33 ✔ | the implicit default-constructor call is exposed |
| range-for over `{30,20,10}` | CXXForRangeStmt | n/a | `insert` call → avl.hpp:37 ✔ |
| `t.root()->key` in `EXPECT_EQ` | CallExpr `root`, MemberRefExpr `key` | `root` → avl.hpp:44 ✔, `key` → FieldDecl avl.hpp:14 ✔ | inside macro arg #0; see the macro note below |
| `is_avl(t.root())` in a check | CallExpr | `is_avl` → checks.hpp (not interface) ✔, `root` ✔ | |
| range-for over the student's `t` | CXXForRangeStmt | the implicit `operator*` → avl.hpp:25 ✔ | **`begin`/`end`/`!=`/`++` are not exposed** (see workarounds) |
| `sorted && prev < k` | BinaryOperator ×3 | n/a | tokens give `=`, `&&`, `<` ✔ |
| `it != t.end()`, `++it`, `*it` | CallExpr `operator!=`/`operator++`/`operator*`, `begin`, `end` | all → avl.hpp:25–49 ✔ | overloaded operators are CallExprs named `operator…` |
| `out << t` | CallExpr `operator<<` | → avl.hpp:63 ✔ **only through the template** (see workarounds) | |
| `auto n = t.size();` | VarDecl, type kind `Auto`, spelling `std::size_t`, canonical `unsigned long` | `size` → avl.hpp:40 ✔ | the callee's declared result type is `std::size_t` (Elaborated): pinning works |
| `auto it = t.begin();` | VarDecl `Auto` → `AVL<int>::iterator` | ✔ | |
| `?:` | ConditionalOperator | | |
| lambda to `for_each(F)` | LambdaExpr, the direct argument of CallExpr `for_each` | `for_each` ✔ | `[&]` captures are **not** listed |
| lambda to `visit(std::function)` | LambdaExpr under UnexposedExpr → CallExpr `function` (std ctor) | `visit` ✔ | explicit capture `[&visited]` is a VariableRef child |
| `switch` / `case` | SwitchStmt / CaseStmt / DefaultStmt | `size` ✔ | `%` from tokens ✔ |
| `t.contains(5) \|\| t.empty()` in `EXPECT_TRUE` | BinaryOperator | ✔ | `\|\|` from tokens, inside a macro arg ✔ |
| try/catch | CXXTryStmt, CXXCatchStmt (VarDecl `e`, TypeRef `std::out_of_range`) | | |
| `if (t)` | IfStmt → UnexposedExpr → CallExpr `operator bool` | CXXConversion avl.hpp:46 ✔ | implicit conversions are exposed as calls |
| `AVL<int> copy = t;` | CallExpr `AVL` (copy ctor) | avl.hpp:34 ✔ | |
| `AVL<int>::max_height(20)` | CallExpr | avl.hpp:55 ✔ | |
| `avl_rotations` | DeclRefExpr | VarDecl avl.hpp:10 ✔ | |
| `in.run("insert 5")` | CallExpr | avl.hpp:67 ✔ | |
| `visited += …` | CompoundAssignOperator | | `+=` from tokens ✔ |
| non-template helper `leftmost_key` | MemberRefExpr `left`/`key` | FieldDecl avl.hpp:16 ✔ | |
| template helper `checked_height<K>` | MemberRefExpr with **empty name, no referenced decl, dependent type**; calls are `OverloadedDeclRef` | **can't be decided** | see workarounds |

- **The interface decision is exact.** It takes `clang_getCursorReferenced`, then
  `clang_getSpecializedCursorTemplate` when the result is a specialization, then
  `clang_getCanonicalCursor`, and compares the file of that cursor's location. It decided every
  name in non-template code correctly.
- **Unexposed** (`results/unexposed-arm64.txt`): 257 `UnexposedExpr`, and no `UnexposedStmt` or
  `UnexposedDecl`.
  - What they are: implicit casts (lvalue-to-rvalue, decay, const), materialized temporaries,
    `std::initializer_list` construction, implicit range-for nodes, and default arguments
    (`CXXDefaultArgExpr`, which has no location at all: `:0`).
  - Every one wraps exactly one exposed child or none, so the fallback is to treat them as
    transparent and use their type.
  - No construct we need is reachable only through an Unexposed cursor.
- **Operators from tokens:** tokenize the operator cursor's **file** range. The binary operator is
  the first token at or after the end of the left operand. A unary operator is prefix when the first
  token comes before the operand; otherwise it is postfix (`seen++` was detected as postfix).
  `clang_getCursorBinaryOperatorKind` is absent from 15; the probe reports `available: false`.
- **libstdc++** (`results/headers-*.txt`): `#include <bits/stdc++.h>` plus uses.

| | libstdc++ 11.4 | 12.3 | 13.4 |
| --- | --- | --- | --- |
| C++17, all headers | 0 errors | 0 | 0 |
| C++20, all headers, no ranges (concepts, span, `<=>`, designated init, `<bit>`) | 0 | 0 | 0 |
| C++20 `ranges::sort`, `ranges::find`, `for (x : views::iota(0, 3))` | 0 | 0 | 0 |
| C++20 `v \| views::reverse`, `v \| views::filter(lambda)` | **errors** | **errors** | **errors** |

  - The errors are `no matching function for call to '__begin'` in `iterator_concepts.h`, then
    `invalid operands to binary expression ('std::vector<int>' and 'const std::ranges::views::_Reverse')`.
  - g++ accepts the same files.
  - The amd64 results are the same.
- **libclang 18 fixes it** (`llvm18-check.sh`, `results/llvm18-check.txt`).
  - Source: LLVM's own apt repository for jammy (`apt.llvm.org`, `libclang1-18`
    `libclang-common-18-dev`).
  - It parses the ranges file with 0 errors on 11, 12 and 13.
  - The construct report is byte-identical to 15's: the probe, written against the 15 API, runs
    unchanged on 18.

**Workarounds the rewriter needs** (each verified in the output above):

1. **Macro-argument extents.** For anything inside a check macro's arguments,
   `clang_getCursorExtent` gives expansion locations that collapse onto the macro name: for
   example `65:5-65:5` for `leftmost_key(t.root())`. Use `clang_getFileLocation` on the range ends
   instead: it gives the spelling for macro arguments and the expansion for macro bodies. Then build
   ranges with `clang_getLocationForOffset` to tokenize. With that, extents (`65:15-65:37`), text
   and operators inside `EXPECT_*` are exact.
2. **Function-template specializations** (the free `operator<<` template) are located at the
   definition they were instantiated from (`avl.tpp:25`). Their canonical cursor is themselves.
   Going through `clang_getSpecializedCursorTemplate` before `clang_getCanonicalCursor` gives
   `avl.hpp:63`. Members of class templates already sit at their in-class declaration.
3. **Range-for over an interface type.** Only the range expression and the implicit `operator*`
   (the loop variable's initializer) are exposed; `begin()`, `end()`, `!=` and `++` are invisible.
   The rewriter has to rewrite such a loop into an explicit iterator loop in both copies. It finds
   member `begin`/`end` or ADL from the class's declaration in the interface, which it can visit.
4. **Implicit destructor calls** are not in libclang's AST (0 `~X` CallExprs). The rewriter has to
   derive them from scopes and the types of locals. That matters for stand-in object lifetimes and
   for "hashed after every student call, destructors included".
5. **`[&]` / `[=]` captures** aren't listed. Compute them from the DeclRefExprs in the lambda body
   that refer to variables declared outside it.
6. **The author's helper templates** (`template <class K> bool is_avl(const Node<K>*)`, as in the
   plan's worked example) are only visible as dependent patterns: `n->left` has no declaration, and
   calls are unresolved. libclang has no API for instantiated bodies. Options:
   - (a) require helpers that touch student types to be non-templates (resolves exactly, tested);
   - (b) resolve dependent member access ourselves by looking the name up in the interface's
     primary template (exact for starter-defined templates, but it's our own lookup);
   - (c) refuse it with a static check.

## 2. Startup version check

- **Read:** `clang_getClangVersion()` gives `"Ubuntu clang version 15.0.7"`; parse the number
  after `version `.
- **Don't use** clang-sys's `SharedLibrary::version()`. It probes for symbols and reports
  `V12_0` ("12.0.x – 15.0.x") for 15. It can't tell 12 from 15.
- **Which library loads** (`version-check.sh`, `results/version-check.txt`):
  - 15 only → loads `/usr/lib/aarch64-linux-gnu/libclang-15.so.15.0.7`.
  - 14 and 15 installed → clang-sys picks the highest version by file name (15).
  - `LIBCLANG_PATH=/usr/lib/llvm-15/lib/libclang.so.1` pins a file.
  - Only 14, or pinned to 14 → `error: libclang 14 at /usr/lib/aarch64-linux-gnu/libclang-14.so.14.0.0 is too old: pedagog needs 15 or later (Ubuntu clang version 14.0.0-1ubuntu1.1)`, exit 2.
  - None → clang-sys's search error plus `install libclang1-15 and libclang-common-15-dev (or set LIBCLANG_PATH)`, exit 2.
- **The version check isn't enough.** Without `libclang-common-15-dev` the version check passes,
  but every parse fails with `fatal error: 'stddef.h' file not found`. The startup check should
  also parse a one-line TU (`#include <stddef.h>`) and fail clearly.
- **Cost:** load + version takes 19 ms per process on arm64 (5 runs).

## 3. Sanitizers on arm64

- **Program:** `sanitize/buggy.cpp` with nine planted bugs.
- **Flags:** the plan's `-g -O1 -fno-omit-frame-pointer -fsanitize=address,undefined
  -fno-sanitize-recover=all`, g++ 11.4 and g++ 13.4.
- **Runs:** each bug runs as uid 901 (`runner`), with `ASAN_OPTIONS=detect_leaks=1`.
- **Environments:**

| Environment | Result |
| --- | --- |
| podman, `--user runner` (CapEff 0, default seccomp) | 9/9 reported, the clean run exits 0 (`results/sanitize-podman-user.txt`) |
| podman, root + the grading pod's 6 capabilities + `no-new-privileges`, `setpriv` to runner like the launcher | 9/9 (`results/sanitize-podman-launcher.txt`) |
| **kind pod** in a scratch namespace `spike-cpp` (deleted afterwards): `runAsUser: 0`, drop ALL + `SETUID SETGID CHOWN FOWNER DAC_OVERRIDE KILL`, `allowPrivilegeEscalation: false`, `seccompProfile: RuntimeDefault`, cpu 1, memory 1Gi, ephemeral 256Mi/1Gi (from `crates/k8s/src/validate.rs` and `crates/jobs/src/config.rs`). The runner showed CapEff 0, NoNewPrivs 1, Seccomp 2 | 9/9 (`results/sanitize-kind.txt`) |

- **What reported each bug:**
  - ASan: use-after-free, double free, `vector` out of bounds.
  - **LSan:** the leak — `detected memory leaks` with symbolized frames (`buggy.cpp:17`, `main
    buggy.cpp:37`).
  - UBSan: signed overflow, shift, and out-of-bounds index on a stack array.
  - **UBSan caught two "ASan" bugs first:** a heap overflow (`load of address … with insufficient
    space`) and a null member access (`member access within null pointer`).
- **LSan without `SYS_PTRACE`** works in all three. Its stop-the-world tracer is a child of the
  process it stops, and it calls `PR_SET_PTRACER` itself.
- **Kind extras** (`results/sanitize-kind-extra.txt`):
  - `LSAN_OPTIONS=exitcode=0` → reports and exits 0. That's the plan's "LeakSanitizer reports,
    doesn't fail".
  - ASan under `ulimit -v 1 GiB` → aborts at start (`ReserveShadowMemoryRange failed … Perhaps
    you're using ulimit -v`). This confirms the plan's split: `RLIMIT_AS` only on the optimized
    build.
  - `ASAN_OPTIONS=hard_rss_limit_mb=256` on a 400 MB hog → `hard rss limit exhausted (256Mb vs
    282Mb)`, exit 1. It's checked periodically, so it overshoots.
  - UBSan prints **no stack** unless `UBSAN_OPTIONS=print_stacktrace=1`. With it, the frames are
    symbolized.
- **Not verified here: Pi kernels.**
  - Ubuntu sets Yama `ptrace_scope=1`; this VM has 0. LSan's `PR_SET_PTRACER` is meant for scope
    1, but scope 2 or 3 would break it.
  - The Pi 5's 16 KiB-page kernel and 39-bit-VA kernels are untested.
  - To check on a Pi: `cat /proc/sys/kernel/yama/ptrace_scope; getconf PAGESIZE`, then
    `sanitize/run-sanitize.sh` in any Ubuntu 22.04 container with g++.

## 4. Link throughput

- **Program:** `link/bench.cpp`, a validator (parent) and a runner (forked child) over
  `socketpair(AF_UNIX, SOCK_STREAM)`.
- **Frames:** `[u32 len][u8 type][payload]`, 64 KiB buffers, flushed when full, at the end, or
  before waiting for an answer.
- **Runs:** podman arm64, g++-13 -O2, 3 runs each (`results/link-arm64.txt`). The table shows
  medians.

| Mode | Unconstrained (6 vCPU) | `--cpus=1` (CFS quota, like the pod) | Both pinned to one core |
| --- | --- | --- | --- |
| one-way, 8-byte payload | 233 M frames/s | 134 M/s | 150 M/s |
| one-way, 64-byte payload | 100 M/s | 52 M/s | 71 M/s |
| ask round trip (flush, wait) | **55 k/s (18 µs)** | 54 k/s | **352 k/s (2.8 µs)** |
| a returned value per call + an ask every 100 calls | 5.8 M calls/s | 5.8 M | 32 M |
| a returned value per call + an ask every 10 calls | 0.54 M calls/s | 0.55 M | 3.4 M |

- **Buffered one-way traffic is not a bottleneck.** Round trips are the whole cost.
- **Cross-core round trips are slow** here, probably because a wakeup on another vCPU is a
  virtual IPI. Pinning both processes to one CPU was 6.4× faster.
- **Pi estimate.** Geekbench 6 single-core: M5 about 4,230; Pi 5 764 (Raspberry Pi's own
  100-run average); Pi 4 340. Compute-bound work should be about **5.5× slower on a Pi 5**
  (12× on a Pi 4):
  - one-way: about 25–40 M frames/s;
  - pinned round trips: about 65 k/s (15 µs).
  - Cross-core round trips on bare metal aren't comparable to this VM's: measure on a Pi
    (`link/run-link.sh`, with `PIN=0` and without).
- Sources: [Raspberry Pi: benchmarking Raspberry Pi 5](https://www.raspberrypi.com/news/benchmarking-raspberry-pi-5/),
  [Tom's Guide: Apple M5 leaked benchmark](https://www.tomsguide.com/computing/macbooks/whoops-apple-m5-benchmark-leaked-and-its-the-fastest-single-core-ive-ever-seen),
  [MacRumors: M5 MacBook Pro Geekbench](https://www.macrumors.com/2025/10/17/m5-chip-macbook-pro-geekbench-benchmark/).

## 5. Compile and rewrite times

**Method.** `compile/run-compile.sh`: g++-13, `--cpus=1`, median of 5, seconds
(`results/compile-arm64.txt`).

- **Validator** (`validator_case.cpp`): one case. It includes `<map> <sstream> <string> <vector>`
  and a 200-line stand-in header (`standins.hpp`), shaped like generated stand-ins and padded with
  generated value printers, and is compiled and linked.
- **Student object:** the student's non-template code (`interpreter.cpp`).
- **Runner case** (`runner_case.cpp`): one case's runner copy. It includes the student's `avl.hpp`
  with a real ~90-line AVL in `avl.tpp`. Templates instantiate in each case's TU, so the
  precompiled objects don't help with them. It is linked against the student object.

| Flags (all `-g`) | Validator | Student obj | Runner compile | Runner link | Runner total |
| --- | --- | --- | --- | --- | --- |
| -O0 | 0.301 | 0.176 | 0.176 | 0.022 | 0.198 |
| -O2 | 0.567 | 0.249 | 0.284 | 0.021 | 0.305 |
| -O0 + asan,ubsan | 0.397 | 0.204 | 0.242 | 0.023 | 0.265 |
| **-O1 + asan,ubsan (planned)** | 0.895 | 0.355 | 0.364 | 0.023 | **0.387** |
| -O2 + asan,ubsan | 1.339 | 0.519 | 0.512 | 0.024 | 0.536 |

- **Precompiled headers** (planned flags):
  - validator: 0.810 s instead of 0.895 s, and the PCH takes 0.49 s to build. Most of the time is
    code generation, not parsing.
  - runner: 0.258 s instead of 0.364 s, after 0.44 s to build the PCH once per submission.
  - The PCH files are 54–59 MB each.
- **One TU per test file** (6 cases, picked by `argv[1]`): validator 0.295 s at -O0, 1.157 s at
  -O1+san; runner 0.634 s at -O1+san. That's 1.7× one case's cost for 6 cases.
- **Rewrite cost** (`probe time`, 10 runs, `results/rewrite-time.txt`):
  - one test file (the 76-line fixture plus helper): parse 117–147 ms + walk and inspect 43–46 ms,
    so **about 0.19 s**;
  - process start + library load: 19 ms;
  - all of `<bits/stdc++.h>`: 0.4–0.8 s.

**Per submission, 5 test files and 30 cases** (M5, one CPU like the pod; the validator compiled
at -O0 without sanitizers, since it's our own code):

| Step | TU per case (the plan) | TU per test file |
| --- | --- | --- |
| rewrite 5 files | 0.95 | 0.95 |
| student objects, sanitized + optimized | 0.60 | 0.60 |
| validators | 30 × 0.30 = 9.0 | 5 × 0.30 = 1.5 |
| runners (planned sanitized flags) | 30 × 0.39 = 11.6 | 5 × 0.66 = 3.3 |
| **total on M5** | **22.2 s** | **6.3 s** |
| **Pi 5 estimate (×5.5)** | **about 2 min** | **about 35 s** |

- A validator at the plan's sanitized -O1 instead of -O0 adds 30 × 0.6 s = 18 s per submission on
  the M5.
- Timing tests need a second, optimized build of their cases.

## Surprises that change the plan

1. **C++20 range pipelines don't parse with libclang 15**, on any of Ubuntu 22.04's libstdc++
   versions. libclang 18 from `apt.llvm.org` (LLVM's official jammy repository) parses them, with
   identical probe output. Options: see question 1 below.
2. **Image size per C/C++ grading image:**
   - libclang 15: `libllvm15` 109 MB + `libclang1-15` 30 MB + `libclang-common-15-dev` 53 MB =
     **about 190 MB installed**. Only 13 MB of the last package (its `include/`) is needed; the
     rest is sanitizer and runtime libraries.
   - libclang 18: 114 + 33 + 13 MB = about 160 MB.
3. **libclang picks the newest GCC installed** (`Selected GCC installation: …/13`), whatever the
   assignment compiles with. The rewriter must pass `-nostdinc++` and the assignment compiler's
   own C++ include directories (shown in `headers.sh`).
4. **Callbacks cost a round trip each.**
   - What's affected: `Counted<T>` comparisons, `for_each` lambdas and `ask`. The plan runs
     `Counted<T>`'s comparisons in the validator, so every comparison is a round trip.
   - The plan's complexity example fills an `AVL<Counted<int>>` with up to 2^16 keys: about 1M
     comparisons.
   - On the M5 VM that's 18 s cross-core (3 s pinned). On a Pi 5, about 17 s even pinned.
   - Timing tests that call back would also time the link.
   - Options: count comparisons in the runner (◐); batch the callback results; or cap sizes.
     Pin both processes to one CPU either way (6.4× here).
5. **Compile cost:** a TU per case (Q138) costs 3.5× a TU per test file; about 2 min against
   about 35 s per submission on a Pi 5.
6. **Helper templates and range-for need rewriter work**, not just AST reading (section 1,
   workarounds 3 and 6). The worked example's `is_avl<K>` is exactly the unresolvable case.
7. **Check macros must be fully variadic.** As a two-argument macro, the README's own
   `EXPECT_EQ(t.inorder(), std::vector<int>{3, 5, 8}, "…")` doesn't compile: the preprocessor splits
   the braces at the commas. `#define EXPECT_EQ(...) f(__FILE__, __LINE__, #__VA_ARGS__,
   __VA_ARGS__)` works, and the rewriter takes the sides from the AST.
8. **clang-sys's runtime library is thread-local.** In a PyO3 module, a call from a Python thread
   other than the one that loaded libclang panics (`a libclang shared library is not loaded on this
   thread`). Load once, then `set_library(get_library())` on each thread, or keep all calls on one
   thread.
9. **rustc segfaults under qemu x86-64 emulation** (`rustc -vV`, SIGSEGV). Build the amd64 wheel
   on a native runner or cross-compile, as `Containerfile.cross` does. clang-sys's runtime mode
   needs no libclang at link time.
10. **UBSan reports some memory bugs before ASan does**, in a different format and with no stack
   by default. The report parser must handle both, and set `UBSAN_OPTIONS=print_stacktrace=1`.
11. The plan's text still describes a separate rewriter image with libclang 18 and a build stage;
   the decisions since replace that, so the plan needs those sections rewritten.

## Housekeeping

- The kind namespace `spike-cpp` was created and deleted; nothing else in the cluster was
  touched. The node's image cache still holds `docker.io/library/ubuntu:22.04`, pulled for the
  pod.
- **Dependencies used:**
  - Direct: clang-sys 1.9.1 (approved).
  - Pulled in by clang-sys: libloading 0.8.9, glob 0.3.4, libc 0.2.192, cfg-if 1.0.5,
    windows-link 0.2.1.
  - No anyhow, and no other crate.
- **Packages:** for the test only, the Ubuntu packages `gcc-x86-64-linux-gnu` and
  `libc6-dev-amd64-cross` (cross build), and `bc` (timing script). The LLVM 18 check used
  apt.llvm.org in a throwaway container.
- **Reproduce:** `podman build --platform linux/arm64 -t spike-cpp:arm64 .` (and amd64 and
  `-f Containerfile.cross -t spike-cpp:cross`), then `run-probe.sh arm64|amd64`, `headers.sh`,
  `version-check.sh`, `llvm18-check.sh`, `sanitize/run-sanitize.sh`, `link/run-link.sh` and
  `compile/run-compile.sh`. Run the last three inside the image, mounted at `/spike`; compile
  timings used `--cpus=1`.
