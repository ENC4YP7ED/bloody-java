#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
out=${1:?pass an output directory}
mkdir -p "$out"
python3 "$root/tools/kernel.py" "$out"
g++ -std=c++17 -Wall -Wextra -Werror -fPIC -fno-exceptions -fno-rtti -O2 \
    -I"$out" -c "$root/native/host.cpp" -o "$out/host.o"
ld -r "$out/kernel.o" "$out/host.o" -o "$out/bloody.o"
