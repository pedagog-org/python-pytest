#!/usr/bin/env bash
# Q3 extras, as runner: a leak that reports without failing, ASan under RLIMIT_AS, the
# hard_rss_limit_mb memory cap, and one full leak report (symbolized frames).
set -uo pipefail
b=${1:-/opt/spike/buggy-g++-13}
runner=$(id -u runner 2>/dev/null || echo 901)
r() { setpriv --reuid="$runner" --regid="$runner" --clear-groups -- "$@"; }
cd /tmp
echo "## leak, LSAN_OPTIONS=exitcode=0 (report, don't fail)"
r env ASAN_OPTIONS=detect_leaks=1 LSAN_OPTIONS=exitcode=0 "$b" leak 2>&1 | grep -E "LeakSanitizer|SUMMARY"; echo "exit ${PIPESTATUS[0]}"
echo "## full leak report"
r env ASAN_OPTIONS=detect_leaks=1 "$b" leak 2>&1 | sed -E 's/0x[0-9a-f]+/0x…/g'
echo "## ASan under ulimit -v 1 GiB (RLIMIT_AS)"
r bash -c "ulimit -v 1048576; $b none" 2>&1 | head -3; echo "exit ${PIPESTATUS[0]}"
echo "## hog 400 MB with hard_rss_limit_mb=256"
r env ASAN_OPTIONS=hard_rss_limit_mb=256 "$b" hog 2>&1 | grep -m2 -E "ERROR|rss"; echo "exit ${PIPESTATUS[0]}"
echo "## hog 400 MB, no limit (the pod's 1Gi still applies)"
r "$b" hog 2>&1 | tail -1; echo "exit ${PIPESTATUS[0]}"
echo "## UBSan with print_stacktrace=1"
r env UBSAN_OPTIONS=print_stacktrace=1 "$b" shift 2>&1 | sed -E 's/0x[0-9a-f]+/0x…/g' | head -6
