#!/usr/bin/env bash
# Q4: link throughput, three runs each (the report takes the median by eye; all lines kept).
set -euo pipefail
g++-13 -O2 -o /tmp/bench /spike/link/bench.cpp
cd /tmp
echo "nproc=$(nproc) cpu.max=$(cat /sys/fs/cgroup/cpu.max 2>/dev/null) pin=${PIN:-none}"
run() { if [ -n "${PIN:-}" ]; then taskset -c "$PIN" /tmp/bench "$@"; else /tmp/bench "$@"; fi; }
for i in 1 2 3; do run oneway 20000000 8; done
for i in 1 2 3; do run oneway 5000000 64; done
for i in 1 2 3; do run ask 200000; done
for i in 1 2 3; do run mixed 5000000 100; done
for i in 1 2 3; do run mixed 2000000 10; done
