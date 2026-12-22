#!/usr/bin/env bash
# Q5: compile times with g++-13 (the plan's compiler), median of 5, in seconds.
set -euo pipefail
cd /spike/compile
CXX=${CXX:-g++-13}
W=/tmp/c; rm -rf $W; mkdir -p $W
median() { sort -n | awk '{a[NR]=$1} END {print a[int((NR+1)/2)]}'; }
t() { local s e; s=$(date +%s.%N); "$@" >/dev/null 2>&1; e=$(date +%s.%N); echo "$e - $s" | bc; }
time5() { for i in 1 2 3 4 5; do t "$@"; done | median; }
san="-fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all"
echo "compiler: $($CXX --version | head -1); cpu.max=$(cat /sys/fs/cgroup/cpu.max)"
printf "%-28s %10s %10s %10s %10s %10s\n" flags validator student-obj runner-cc runner-link runner-total
for cfg in "O0:-O0 -g" "O2:-O2 -g" "O0+san:-O0 -g $san" "O1+san (planned):-O1 -g $san" "O2+san:-O2 -g $san"; do
  name=${cfg%%:*}; flags=${cfg#*:}
  v=$(time5 $CXX -std=c++17 $flags -o $W/validator validator_case.cpp)
  s=$(time5 $CXX -std=c++17 $flags -Istudent -c -o $W/interp.o student/interpreter.cpp)
  c=$(time5 $CXX -std=c++17 $flags -Istudent -c -o $W/case.o runner_case.cpp)
  l=$(time5 $CXX $flags -o $W/case $W/case.o $W/interp.o)
  printf "%-28s %10.3f %10.3f %10.3f %10.3f %10.3f\n" "$name" $v $s $c $l $(echo "$c + $l" | bc)
done
echo "# with a precompiled header (std headers + stand-ins for the validator; std headers + the student's avl.hpp for the runner), planned sanitized flags"
flags="-O1 -g $san"
mkdir -p $W/pch-v $W/pch-r
printf '#include <map>\n#include <sstream>\n#include <string>\n#include <vector>\n#include "%s/standins.hpp"\n' "$PWD" > $W/pch-v/pre.hpp
printf '#include <sstream>\n#include <vector>\n#include "%s/student/avl.hpp"\n#include "%s/link.hpp"\n' "$PWD" "$PWD" > $W/pch-r/pre.hpp
pv=$(time5 $CXX -std=c++17 $flags -x c++-header -o $W/pch-v/pre.hpp.gch $W/pch-v/pre.hpp)
pr=$(time5 $CXX -std=c++17 $flags -Istudent -x c++-header -o $W/pch-r/pre.hpp.gch $W/pch-r/pre.hpp)
v=$(time5 $CXX -std=c++17 $flags -include $W/pch-v/pre.hpp -o $W/validator validator_case.cpp)
c=$(time5 $CXX -std=c++17 $flags -Istudent -include $W/pch-r/pre.hpp -c -o $W/case.o runner_case.cpp)
echo "build validator PCH $pv s (once), validator with PCH $v s; build runner PCH $pr s (once per submission), runner-cc with PCH $c s"
ls -la $W/pch-v/pre.hpp.gch $W/pch-r/pre.hpp.gch | awk '{print $5, $9}'
echo "# one TU per test file (6 cases in one program, picked by argv), same flags"
for cfg in "O0:-O0 -g" "O1+san (planned):-O1 -g $san"; do
  name=${cfg%%:*}; flags=${cfg#*:}
  v=$(time5 $CXX -std=c++17 $flags -o $W/validator validator_file.cpp)
  c=$(time5 $CXX -std=c++17 $flags -Istudent -c -o $W/file.o runner_file.cpp)
  printf "%-28s validator-file %.3f  runner-file-cc %.3f\n" "$name" $v $c
done
