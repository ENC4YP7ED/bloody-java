#!/usr/bin/env bash
# Run from the pinned OpenJDK source root. The CUPS headers are the only
# dependency some Ubuntu installations split across two development packages.
set -euo pipefail
version=${1:?missing release}
boot=${2:?missing boot JDK}
jobs=${3:-2}
root=$(cd "$(dirname "$0")/.." && pwd)
build=$(awk -v v="$version" '$1 == v {print $4}' "$root/versions.lock")
[[ -n "$build" && -x "$boot/bin/javac" ]]
cups=${CUPS_ROOT:-/usr}
printf '#include <cups/cups.h>\n#include <cups/ppd.h>\n' |
    gcc -I"$cups/include" -fsyntax-only -x c -
flags=(--with-conf-name=bloody --with-boot-jdk="$boot" --with-cups="$cups"
       --with-vendor-name=Olivia --with-jobs="$jobs"
       --with-boot-jdk-jvmargs="-Xmx1536m -XX:ActiveProcessorCount=$jobs")
if [[ $version == 8 ]]; then
    flags+=(--with-milestone=fcs --with-build-number="b0$build"
            --with-user-release-suffix=BloodyJava --disable-debug-symbols
            --disable-zip-debug-info --with-extra-cflags=-std=gnu11
            --with-extra-cxxflags=-std=gnu++98)
else
    gc=-g1gc,-parallelgc,-zgc,-shenandoahgc,-epsilongc
    case "$version" in
        11) gc+=,-cmsgc,-aot,-graal ;;
        16) gc+=,-aot,-graal ;;
    esac
    flags+=(--with-native-debug-symbols=none --with-jvm-features="$gc"
            --with-version-opt=BloodyJava --with-version-build="$build" --without-version-pre
            --with-vendor-version-string=Bloody-Java-0.2.0 --disable-warnings-as-errors)
    if [[ $version -le 16 ]]; then flags+=(--with-extra-cflags=-std=gnu11); fi
fi
exec bash configure "${flags[@]}"
