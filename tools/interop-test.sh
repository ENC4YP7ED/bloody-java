#!/usr/bin/env bash
# Build the JNI consumer once with the oldest JDK, then run that binary on each VM.
set -euo pipefail
ulimit -c 0
root=$(cd "$(dirname "$0")/.." && pwd)
launcher="$root/bloody-java"
work=$(mktemp -d "${TMPDIR:-/tmp}/bloody-jni.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
cd "$work"
unset JDK_JAVA_OPTIONS _JAVA_OPTIONS JAVA_TOOL_OPTIONS JDK_ALTERNATE_VM BLOODY_JAVA_STATS BLOODY_JAVA_COMPONENTS CLASSPATH
if (($# == 0)); then set -- 8 11 16 21 25; fi
oldest=$(printf '%s\n' "$@" | sort -n | head -n 1)
home=$("$launcher" "$oldest" --home)
"$home/bin/javac" -J-XX:ActiveProcessorCount=2 -h . -d . "$root/tests/jni/NativeRoots.java"
gcc -std=gnu11 -Wall -Wextra -Werror -O2 -shared -fPIC -I. -I"$home/include" -I"$home/include/linux" \
    "$root/tests/jni/roots.c" -o "$work/libroots.so"
gcc -std=gnu11 -Wall -Wextra -Werror -O2 -pthread -I"$home/include" -I"$home/include/linux" \
    "$root/tests/jni/embed.c" -ldl -o "$work/embed"
for v in "$@"; do
    flags=(-XX:ActiveProcessorCount=2 -Xint -Xcheck:jni -Xms24m -Xmx32m -XX:+ClassUnloading)
    if [[ $v == 25 ]]; then flags+=(--enable-native-access=ALL-UNNAMED); fi
    if ! timeout 90 "$launcher" --stats "$v" "${flags[@]}" -cp . NativeRoots "$work/libroots.so" >output.txt 2>&1 ||
        grep -Eq 'WARNING|FATAL|^Exception' output.txt ||
        ! grep -Eq '^BLOODY_JAVA .*trace=[1-9][0-9]*/' output.txt; then
        tail -n 25 output.txt >&2
        exit 1
    fi
    printf 'Java %s  ' "$v"
    grep '^PASS JNI roots' output.txt

    image=$("$launcher" "$v" --home)
    vm="$image/lib/server/libjvm.so"
    if [[ $v == 8 ]]; then vm="$image/jre/lib/amd64/server/libjvm.so"; fi
    if ! env -u JAVA_HOME BLOODY_JAVA_STATS=1 timeout 90 ./embed "$vm" > embedded.txt 2>&1 ||
        grep -Eq 'WARNING|FATAL|^Exception' embedded.txt ||
        ! grep -Fxq 'PASS embedded VM, 3 attached threads, 12288 arrays' embedded.txt ||
        ! grep -Eq '^BLOODY_JAVA .*trace=[1-9][0-9]*/.*pressure=[1-9][0-9]*/' embedded.txt; then
        tail -n 25 embedded.txt >&2
        exit 1
    fi
    printf 'Java %s  ' "$v"
    grep '^PASS embedded VM' embedded.txt
done
