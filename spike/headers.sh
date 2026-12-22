#!/usr/bin/env bash
# Does libclang 15 parse each libstdc++ (g++ 11, 12, 13) in C++17 and C++20 without errors?
# Usage: headers.sh arm64|amd64 (after run-probe.sh built the probe).
set -euo pipefail
arch=$1
here=$(cd "$(dirname "$0")" && pwd)
podman run --rm --platform "linux/$arch" -v "$here:/spike:Z" -w /spike/fixtures "spike-cpp:$arch" bash -c '
  probe=/spike/probe/target/'"$arch"'/release/rewrite-probe
  triple=$(gcc -dumpmachine)
  for std in c++17 c++20; do
    echo "# default selection (clang picks the newest GCC installed), -std=$std"
    $probe headers headers/all.cpp -x c++ -std=$std | grep -v "^  \|^libclang\|load:" || true
    for v in 11 12 13; do
      echo "# libstdc++ $v ($(g++-$v -dumpfullversion)), -std=$std"
      $probe headers headers/all.cpp -x c++ -std=$std -nostdinc++ \
        -isystem /usr/include/c++/$v -isystem /usr/include/$triple/c++/$v -isystem /usr/include/c++/$v/backward \
        | grep -v "^libclang\|^  clang\|load:" || true
    done
  done
  echo "# C++20 with and without std::ranges (errors in the test file itself listed)"
  for v in 11 12 13; do
    for f in cxx20-noranges cxx20-ranges; do
      echo "# libstdc++ $v, $f.cpp"
      PROBE_MAX_DIAG=100 $probe headers headers/$f.cpp -x c++ -std=c++20 -nostdinc++ \
        -isystem /usr/include/c++/$v -isystem /usr/include/$triple/c++/$v -isystem /usr/include/c++/$v/backward \
        | grep -E "errors,|^  headers/" | sed "s/\[\"-x.*\]:/:/" || true
      g++-$v -std=c++20 -fsyntax-only headers/$f.cpp && echo "  g++-$v accepts it"
    done
  done
  echo "# which GCC does libclang pick by default?"
  $probe headers headers/all.cpp -x c++ -std=c++17 -v 2>&1 | grep -E "Selected GCC|/c\+\+/[0-9]+$" | head -3 || true
'
