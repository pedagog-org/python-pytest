#!/usr/bin/env bash
# Does a newer libclang (18, from LLVM's own apt repository for jammy) fix the C++20 ranges
# errors? Throwaway container; nothing here is a decision.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
podman run --rm --platform linux/arm64 -v "$here:/spike:Z" -w /spike/fixtures spike-cpp:arm64 bash -c '
  set -e
  apt-get update -qq >/dev/null && apt-get install -y -qq wget lsb-release >/dev/null 2>&1
  wget -qO- https://apt.llvm.org/llvm-snapshot.gpg.key > /etc/apt/trusted.gpg.d/apt.llvm.org.asc
  echo "deb http://apt.llvm.org/jammy/ llvm-toolchain-jammy-18 main" > /etc/apt/sources.list.d/llvm18.list
  apt-get update -qq >/dev/null && apt-get install -y -qq --no-install-recommends libclang1-18 libclang-common-18-dev >/dev/null 2>&1
  p=/spike/probe/target/arm64/release/rewrite-probe; t=$(gcc -dumpmachine)
  echo "## default pick with 15 and 18 installed"; $p version | head -2
  for v in 11 12 13; do
    echo "## libclang 18, libstdc++ $v, cxx20-ranges.cpp"
    LIBCLANG_PATH=/usr/lib/llvm-18/lib $p headers headers/cxx20-ranges.cpp -x c++ -std=c++20 -nostdinc++ \
      -isystem /usr/include/c++/$v -isystem /usr/include/$t/c++/$v -isystem /usr/include/c++/$v/backward | grep -E "errors,|^  " | sed "s/\[\"-x.*\]:/:/" || true
  done
  echo "## libclang 18 on the construct probe (same output as 15?)"
  LIBCLANG_PATH=/usr/lib/llvm-18/lib $p constructs tests/rotation_test.cpp starter/avl.hpp -x c++ -std=c++17 -Iinclude -Istarter > /tmp/c18.txt
  grep -E "^parse|not found:" /tmp/c18.txt
  /spike/probe/target/arm64/release/rewrite-probe constructs tests/rotation_test.cpp starter/avl.hpp -x c++ -std=c++17 -Iinclude -Istarter > /tmp/c15.txt || true
  echo "diff lines between 15 and 18 construct reports: $(diff <(sed 1,8d /tmp/c15.txt) <(sed 1,8d /tmp/c18.txt) | grep -c "^[<>]" || true)"
  diff <(sed 1,8d /tmp/c15.txt) <(sed 1,8d /tmp/c18.txt) | head -30 || true
  dpkg-query -W -f="\${Package} \${Installed-Size}\n" libclang1-18 libllvm18 libclang-common-18-dev
'
