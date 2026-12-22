#!/usr/bin/env bash
# Q3: compile buggy.cpp with the planned sanitized flags, run each bug as `runner`, report
# the first line of each sanitizer report. Runs in whatever environment calls it.
set -uo pipefail
src=${1:-/spike/sanitize/buggy.cpp}
out=${2:-/tmp/san}
mkdir -p "$out"
flags="-g -O1 -fno-omit-frame-pointer -fsanitize=address,undefined -fno-sanitize-recover=all"
# PREBUILT=dir: run binaries built elsewhere (the kind pod has no compiler).
if [ -n "${PREBUILT:-}" ]; then
  out=$PREBUILT
else
  for cxx in ${CXXS:-g++-11 g++-13}; do
    $cxx $flags -o "$out/buggy-$cxx" "$src" || { echo "$cxx: compile failed"; continue; }
  done
fi
chmod 755 "$out" "$out"/buggy-*
# As the launcher does: root drops to runner (uid 901 when there's no passwd entry).
runner=$(id -u runner 2>/dev/null || echo 901)
as_runner() { if [ "$(id -u)" = 0 ]; then setpriv --reuid="$runner" --regid="$runner" --clear-groups -- "$@"; else "$@"; fi; }
echo "launcher uid=$(id -u) $(grep CapEff /proc/self/status); as runner: $(as_runner grep CapEff /proc/self/status); NoNewPrivs=$(grep NoNewPrivs /proc/self/status | cut -f2); seccomp=$(grep ^Seccomp: /proc/self/status | cut -f2)  ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope 2>/dev/null || echo n/a)"
for cxx in ${CXXS:-g++-11 g++-13}; do
  for bug in heap-overflow use-after-free stack-overflow signed-overflow null-deref shift leak double-free vector-oob none; do
    res=$(cd /tmp && as_runner env ASAN_OPTIONS=detect_leaks=1 "$out/buggy-$cxx" $bug 2>&1)
    code=$?
    first=$(echo "$res" | grep -m1 -E "ERROR: (Address|Leak)Sanitizer|runtime error|LeakSanitizer has encountered|Tracer caught|fatal error|^ok$" | sed -E 's/0x[0-9a-f]+/0x…/g' | cut -c1-150)
    frame=$(echo "$res" | grep -m1 -E "#[0-9]+ .*buggy.cpp:[0-9]+" | sed -E 's/.*(buggy.cpp:[0-9]+).*/\1/')
    printf "%-7s %-16s exit=%-3s %-14s %s\n" "$cxx" "$bug" "$code" "${frame:-}" "$first"
  done
done
