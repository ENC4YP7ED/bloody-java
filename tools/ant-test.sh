#!/usr/bin/env bash
# Optional offline third-party workload. Use the local Ant jars and no user plugins.
set -euo pipefail
ulimit -c 0
root=$(cd "$(dirname "$0")/.." && pwd)
export LC_ALL=C
if [[ -n ${BLOODY_JAVA_ROOT:-} ]]; then BLOODY_JAVA_ROOT=$(readlink -f -- "$BLOODY_JAVA_ROOT"); fi
ant=$(readlink -f -- "${ANT_LIB:-/usr/share/java}")
[[ -r "$ant/ant.jar" && -r "$ant/ant-launcher.jar" ]] || {
    echo 'Set ANT_LIB to the directory containing ant.jar and ant-launcher.jar.' >&2
    exit 1
}
work=$(mktemp -d "${TMPDIR:-/tmp}/bloody-ant.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
unset JDK_JAVA_OPTIONS _JAVA_OPTIONS JAVA_TOOL_OPTIONS JDK_ALTERNATE_VM BLOODY_JAVA_STATS BLOODY_JAVA_COMPONENTS CLASSPATH
if (($# == 0)); then set -- 8 11 16 21 25; fi
for v in "$@"; do
    case "$v" in 8|11|16|21|25) ;; *) echo "Unsupported JDK: $v" >&2; exit 2 ;; esac
    home=$("$root/bloody-java" "$v" --home)
    classpath="$ant/ant.jar:$ant/ant-launcher.jar"
    if [[ $v == 8 ]]; then classpath+=":$home/lib/tools.jar"; fi
    mkdir -p "$work/JDK $v/src"
    cd "$work/JDK $v"
    cp "$root/tests/ant.xml" build.xml
    cp "$root/examples/MemoryTour.java" src/
    if ! "$root/bloody-java" --stats "$v" -Xms16m -Xmx128m -XX:ActiveProcessorCount=2 \
        -Duser.home="$work" -cp "$classpath" org.apache.tools.ant.Main -f build.xml > build.log 2>&1 ||
        ! grep -Fxq 'BUILD SUCCESSFUL' build.log ||
        ! grep -q 'checksum 66649344' build.log ||
        ! grep -Eq '^BLOODY_JAVA .*metadata=[1-9][0-9]*/' build.log ||
        ! grep -Eq '\[java\] BLOODY_JAVA .*pressure=[1-9][0-9]*/' build.log; then
        tail -n 25 build.log >&2
        exit 1
    fi
    "$home/bin/javap" -J-XX:ActiveProcessorCount=2 -verbose -classpath 'memory tour.jar' MemoryTour > class.txt
    grep -Eq "major version: $((44 + v))$" class.txt
    printf 'PASS JDK %s  Ant build, class version %d and Blood in both VMs\n' "$v" "$((44 + v))"
done
