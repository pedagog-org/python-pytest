#!/usr/bin/env bash
# Builds the probe for one arch and runs it on the fixtures. Usage: run-probe.sh arm64|amd64
set -euo pipefail
arch=$1
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$here/results"
podman volume create spike-cargo >/dev/null 2>&1 || true
if [ "$arch" = amd64 ]; then
  # Cross-compiled: rustc itself segfaults under qemu's x86-64 emulation (Containerfile.cross).
  podman run --rm --platform linux/arm64 -v spike-cargo:/root/.cargo/registry -v "$here:/spike:Z" \
    -e CARGO_TARGET_DIR=/spike/probe/target/cross -w /spike/probe spike-cpp:cross \
    cargo build --release -q --target x86_64-unknown-linux-gnu
  mkdir -p "$here/probe/target/amd64/release"
  cp "$here/probe/target/cross/x86_64-unknown-linux-gnu/release/rewrite-probe" "$here/probe/target/amd64/release/"
else
  podman run --rm --platform "linux/$arch" -v spike-cargo:/root/.cargo/registry -v "$here:/spike:Z" \
    -e CARGO_TARGET_DIR="/spike/probe/target/$arch" -w /spike/probe "spike-cpp:$arch" \
    cargo build --release -q
fi
podman run --rm --platform "linux/$arch" -v "$here:/spike:Z" -w /spike/fixtures "spike-cpp:$arch" bash -c "
  probe=/spike/probe/target/$arch/release/rewrite-probe
  \$probe constructs tests/rotation_test.cpp starter/avl.hpp -x c++ -std=c++17 -Iinclude -Istarter
" > "$here/results/constructs-$arch.txt" 2>&1
podman run --rm --platform "linux/$arch" -v "$here:/spike:Z" -w /spike/fixtures -e PROBE_ALL_UNEXPOSED=1 "spike-cpp:$arch" bash -c "
  /spike/probe/target/$arch/release/rewrite-probe constructs tests/rotation_test.cpp starter/avl.hpp -x c++ -std=c++17 -Iinclude -Istarter | sed -n '/== unexposed/,/== cursor kinds/p'
" > "$here/results/unexposed-$arch.txt" 2>&1
grep -E "^parse|^walk|not found:|NOT FOUND" "$here/results/constructs-$arch.txt"
