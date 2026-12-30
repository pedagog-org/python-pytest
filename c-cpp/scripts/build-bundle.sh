#!/bin/sh
# Builds pedagog-c-cpp's offline install bundle: its wheel alone. It installs
# into pedagog-pytest's venv, whose bundle already brought pytest, PyYAML and
# pedagog-pytest itself.
#   c-cpp/scripts/build-bundle.sh [OUT_DIR]   -> OUT_DIR/pedagog-c-cpp-<version>-bundle.tar.gz
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
out="${1:-dist}"
version=$(python -c 'import re, sys; print(re.search(r"^version = \"([^\"]+)\"", open(sys.argv[1]).read(), re.M).group(1))' "$here/pyproject.toml")
work=$(mktemp -d)
pip wheel --quiet --no-deps --wheel-dir "$work/wheels" "$here"
mkdir -p "$out"
tar -czf "$out/pedagog-c-cpp-$version-bundle.tar.gz" -C "$work" wheels
rm -rf "$work"
echo "$out/pedagog-c-cpp-$version-bundle.tar.gz"
