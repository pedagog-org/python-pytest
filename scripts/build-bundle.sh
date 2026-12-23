#!/bin/sh
# Builds the offline install bundle: this package plus pinned wheels of all its
# dependencies. Built on the oldest supported Python so version-conditional
# backports (exceptiongroup, tomli) are included. PyYAML's wheels are compiled,
# so the bundle carries the same PyYAML for every Python and processor below;
# pip installs the one that matches.
#   scripts/build-bundle.sh [OUT_DIR]   -> OUT_DIR/pedagog-pytest-<version>-bundle.tar.gz
set -eu
out="${1:-dist}"
version=$(python -c 'import tomllib; print(tomllib.load(open("pyproject.toml","rb"))["project"]["version"])' 2>/dev/null \
  || python -c 'import re; print(re.search(r"^version = \"([^\"]+)\"", open("pyproject.toml").read(), re.M).group(1))')
work=$(mktemp -d)
pip wheel --quiet --only-binary=:all: --wheel-dir "$work/wheels" .
pyyaml=$(ls "$work/wheels" | sed -n 's/^[Pp]y[Yy][Aa][Mm][Ll]-\([^-]*\)-.*/\1/p' | head -n 1)
test -n "$pyyaml" || { echo "no PyYAML wheel was resolved" >&2; exit 1; }
for py in 3.10 3.11 3.12 3.13 3.14; do
  for arch in x86_64 aarch64; do
    pip download --quiet --only-binary=:all: --no-deps --dest "$work/wheels" \
      --implementation cp --python-version "$py" --abi "cp$(echo "$py" | tr -d .)" \
      --platform "manylinux2014_$arch" "pyyaml==$pyyaml"
  done
done
mkdir -p "$out"
tar -czf "$out/pedagog-pytest-$version-bundle.tar.gz" -C "$work" wheels
rm -rf "$work"
echo "$out/pedagog-pytest-$version-bundle.tar.gz"
