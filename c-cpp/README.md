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

## Licence

AGPL-3.0, like pedagog-pytest.
