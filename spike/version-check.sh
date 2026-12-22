#!/usr/bin/env bash
# Q2: what the probe's startup check says with no libclang, only 14, 14 and 15, and a pinned path.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
podman run --rm --platform linux/arm64 -v "$here:/spike:Z" spike-cpp:arm64 bash -c '
  p=/spike/probe/target/arm64/release/rewrite-probe
  echo "## 15 only (the image)"; $p version; echo "exit $?"
  apt-get update -qq >/dev/null && apt-get install -y -qq --no-install-recommends libclang1-14 >/dev/null 2>&1
  echo "## 14 and 15 installed"; $p version; echo "exit $?"
  echo "## LIBCLANG_PATH pinned to 14"; LIBCLANG_PATH=/usr/lib/llvm-14/lib $p version || echo "exit $?"
  echo "## LIBCLANG_PATH pinned to 15 by file"; LIBCLANG_PATH=/usr/lib/llvm-15/lib/libclang.so.1 $p version; echo "exit $?"
  apt-get remove -y -qq libclang1-15 >/dev/null 2>&1
  echo "## only 14"; $p version || echo "exit $?"
  apt-get remove -y -qq libclang1-14 >/dev/null 2>&1
  echo "## none"; $p version || echo "exit $?"
'
