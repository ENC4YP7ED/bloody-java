#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
out=${1:?pass an output directory}
mkdir -p "$out"
python3 "$root/tools/kernel.py" "$out"
g++ -std=c++17 -Wall -Wextra -Werror -fPIC -fno-exceptions -fno-rtti -O2 \
    -fvisibility=hidden -I"$out" -c "$root/native/host.cpp" -o "$out/host.o"
ld -r "$out/kernel.o" "$out/host.o" -o "$out/bloody.o"
# The JDK launcher and JNI libraries need only the native and virtual memory
# callbacks. A separate local copy works before JVM startup and after teardown.
ld -r --gc-sections --undefined=bj_native --undefined=bj_pages "$out/kernel.o" -o "$out/requests.o"
objcopy --strip-unneeded "$out/requests.o"
g++ -std=c++17 -Wall -Wextra -Werror -fPIC -fno-exceptions -fno-rtti -O2 \
    -DBLOODY_COMPONENT -fvisibility=hidden -I"$out" -c "$root/native/host.cpp" -o "$out/aux.o"
ld -r "$out/requests.o" "$out/aux.o" -o "$out/component.o"
if nm -u "$out/component.o" | grep -Eq 'bj_|__blood|__tls_'; then
    echo "Unexpected JVM or TLS dependency in the standalone JDK component" >&2
    exit 1
fi
