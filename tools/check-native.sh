#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
out=${1:?pass the build directory}
flags=()
while IFS= read -r name; do flags+=("-Wl,--wrap=$name"); done < "$root/native/wrap.txt"
g++ -std=c++17 -Wall -Wextra -Werror -fno-builtin -pthread -O2 -I"$out" \
    "$root/tests/kernel.cpp" "$out/bloody.o" "${flags[@]}" -o "$out/check-native"
BLOODY_JAVA_STATS=1 "$out/check-native"
