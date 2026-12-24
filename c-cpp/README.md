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

## Licence

AGPL-3.0, like pedagog-pytest.
