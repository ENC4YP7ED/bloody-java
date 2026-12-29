#!/usr/bin/env bash
# Keep the application's working directory and argument vector independent of
# the install path. Run one unchanged Java 8 JAR on every selected image.
set -euo pipefail
ulimit -c 0
root=$(cd "$(dirname "$0")/.." && pwd)
launcher="$root/bloody-java"
work=$(mktemp -d "${TMPDIR:-/tmp}/bloody-launcher.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
cd "$work"
unset JDK_JAVA_OPTIONS _JAVA_OPTIONS JAVA_TOOL_OPTIONS JDK_ALTERNATE_VM BLOODY_JAVA_STATS BLOODY_JAVA_COMPONENTS CLASSPATH
if (($# == 0)); then set -- 8 11 16 21 25; fi
if [[ $1 == 8 ]]; then
    "$launcher" 8 --tool javac -J-XX:ActiveProcessorCount=2 -d . "$root/examples/MemoryTour.java"
else
    "$launcher" "$1" --tool javac -J-XX:ActiveProcessorCount=2 --release 8 -Xlint:-options -d . "$root/examples/MemoryTour.java"
fi
"$launcher" "$1" --tool jar -J-XX:ActiveProcessorCount=2 cfe "Memory Tour.jar" MemoryTour MemoryTour.class
for version in "$@"; do
    home=$("$launcher" "$version" --home)
    (cd "$home"; sha256sum --quiet -c bloody.sha256)
    args=(-XX:ActiveProcessorCount=2 -Xmx32m -jar "Memory Tour.jar" 'two words * -Xmx7m')
    "$launcher" --stats "$version" "${args[@]}" > app.out 2> stats.txt
    grep -Fxq 'argument=two words * -Xmx7m' app.out
    grep -Eq '^BLOODY_JAVA .*trace=[1-9][0-9]*/' stats.txt
    grep -Eq 'checksum 66649344$' app.out
    tail -n 1 app.out
    # 8u requires the diagnostic unlock before SharedArchiveFile. Never
    # overwrite the installed JDK's archive when testing an explicit dump.
    archive="$work/shared classes $version.jsa"
    cds=(-XX:+UnlockDiagnosticVMOptions "-XX:SharedArchiveFile=$archive")
    if ! "$launcher" "$version" -XX:ActiveProcessorCount=2 -Xmx96m "${cds[@]}" -Xshare:dump > dump.log 2>&1 ||
        [[ ! -s "$archive" ]]; then
        tail -n 20 dump.log >&2
        exit 1
    fi
    for mode in on off; do
        "$launcher" --stats "$version" "${cds[@]}" -Xshare:$mode "${args[@]}" > shared.out 2> shared.stats
        grep -Eq 'checksum 66649344$' shared.out
        grep -Eq '^BLOODY_JAVA .*metadata=[1-9][0-9]*/' shared.stats
    done
    rm -- "$archive"
    rc=0
    "$launcher" "$version" "${args[@]}" 37 > /dev/null 2> quiet.txt || rc=$?
    [[ $rc == 37 && ! -s quiet.txt ]]
    "$launcher" --stats "$version" --demo > demo.out 2> demo.stats
    grep -Eq 'checksum 66649344$' demo.out
    [[ $(grep -c '^BLOODY_JAVA ' demo.stats) == 1 ]]
    "$launcher" "$version" --demo > table.out
    grep -Eq 'checksum 66649344$' table.out
    grep -Eq 'Atomic reservations +[1-9][0-9]{4,} ' table.out
    grep -Eq 'Class metadata +[1-9][0-9]* ' table.out
    grep -Eq 'Code cache requests +[1-9][0-9]* ' table.out
    grep -Eq 'VM arenas +[1-9][0-9]* ' table.out
    "$launcher" --stats=all "$version" -XX:ActiveProcessorCount=2 -version > /dev/null 2> all.stats
    grep -q '^BLOODY_COMPONENT java ' all.stats
    grep -q '^BLOODY_JAVA ' all.stats
    if [[ $version == 8 ]]; then
        runtime="$home/jre"
    else
        runtime="$work/runtime $version"
        "$launcher" "$version" --tool jlink -J-XX:ActiveProcessorCount=2 -J-Xmx384m \
            --module-path "$home/jmods" --add-modules java.base,java.management \
            --no-header-files --no-man-pages --output "$runtime"
    fi
    BLOODY_JAVA_STATS=1 "$runtime/bin/java" "${args[@]}" > reduced.out 2> reduced.stats
    grep -Eq 'checksum 66649344$' reduced.out
    grep -Eq '^BLOODY_JAVA .*trace=[1-9][0-9]*/' reduced.stats
done
if "$launcher" 17 -version > /dev/null 2>&1; then exit 1; fi
if "$launcher" "$1" --tool ../java > /dev/null 2>&1; then exit 1; fi
echo 'PASS JAR, CDS on/off, demo, JRE/jlink, image digests, arguments, diagnostics and process status'
