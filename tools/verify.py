#!/usr/bin/env python3
"""Exercise the selected JDK images with their own compiler, jar and Java launcher."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
from statistics import median
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = (8, 11, 16, 21, 25)
FIELDS = ("serial concurrent miss reset survivor promote plan trace move clear "
          "pressure malloc realloc free map protect unmap advise tenure young old trim "
          "metadata code arena").split()


def require(value, message):
    if not value:
        raise RuntimeError(message)


def parse(text, prefix="BLOODY_JAVA "):
    lines = [line[len(prefix):] for line in text.splitlines() if line.startswith(prefix)]
    require(len(lines) == 1, "Expected exactly one Blood report, got " + text[-2000:])
    result = {}
    for pair in lines[0].split():
        name, values = pair.split("=")
        calls, total = map(int, values.split("/"))
        require(name not in result and calls >= 0 and total >= 0, "Invalid counter " + pair)
        result[name] = (calls, total)
    require(list(result) == FIELDS, "Unexpected report format: " + lines[0])
    return result


def verify_module_natives(home, binaries):
    # jlink consumes the binaries embedded in the modules. A correct installed
    # VM alone cannot establish that a reduced runtime gets the same code.
    seen = set()
    for path in sorted((home / "jmods").glob("*.jmod")):
        with zipfile.ZipFile(path) as module:
            for entry in module.infolist():
                name = entry.filename
                if not name.startswith(("bin/", "lib/")):
                    continue
                with module.open(entry) as stream:
                    if stream.read(4) != b"\x7fELF":
                        continue
                require(name in binaries and name not in seen,
                        f"Unexpected or duplicate module binary: {path.name} {name}")
                with module.open(entry) as archived, (home / name).open("rb") as installed:
                    require(hashlib.file_digest(archived, "sha256").digest() ==
                            hashlib.file_digest(installed, "sha256").digest(),
                            f"Module binary differs from installed copy: {path.name} {name}")
                seen.add(name)
    require(seen == binaries, f"Native binaries missing from modules: {sorted(binaries - seen)}")
    return len(seen)


def verify_regions(run, receipt):
    # Identical class bytes, with a distinct loader and compiled body for
    # every instance. Only the payload is compiled, reducing startup noise.
    readings = []
    for count in (4, 68):
        stats, text = run(f"PASS regions {count}", "-Xms32m", "-Xmx128m", "-Xbatch",
                          "-XX:-TieredCompilation", "-XX:CompileThreshold=100",
                          "-XX:+PrintCompilation", "-XX:CompileCommand=compileonly,RegionPayload.applyAsInt",
                          "RegionProbe", count)
        compiled = re.findall(r"\sRegionPayload::applyAsInt .*bytes", text)
        require(len(compiled) >= count, f"Only {len(compiled)} of {count} payloads compiled")
        readings.append(stats)
    regions = {}
    for name in ("metadata", "code", "arena"):
        calls, size = (b - a for a, b in zip(readings[0][name], readings[1][name]))
        require(calls >= 32 and size >= 2048, f"{name} suballocation bypass: {calls}/{size}")
        regions[name] = [calls, size]
    receipt["extra_64_classes"] = regions
    run("PASS metaspace recovery", "-Xms32m", "-Xmx128m", "-XX:+ClassUnloading",
        "-XX:MaxMetaspaceSize=24m", "RegionProbe", "exhaust")
    receipt["metaspace_recovery"] = True


def verify_direct(run, receipt):
    # Shutdown counters include native JVM startup and teardown. Identical
    # Java 11 invocations varied by 115,804 bytes. Hold the Java pool to an
    # exact count and use a payload larger than twice that measured noise.
    block = 256 * 1024
    small, large = 8, 264
    expected = (large - small) * block
    samples = []
    for _ in range(3):
        readings = []
        for count in (small, large):
            stats, _ = run(f"PASS direct count={count} capacity={count * block}",
                           "-Xint", "-Xms32m", "-Xmx48m", "-XX:MaxDirectMemorySize=80m",
                           "NativeCount", count, block)
            readings.append(stats["malloc"])
        samples.append([b - a for a, b in zip(*readings)])
    delta = [median(column) for column in zip(*samples)]
    require(all(calls >= 240 and abs(n - expected) < block for calls, n in samples) and
            abs(delta[1] - expected) < block // 2,
            f"Direct allocation mismatch, expected +{expected} bytes, observed {samples}")
    receipt["direct_delta"] = delta
    receipt["direct_probe"] = {"counts": [small, large], "bytes_per_buffer": block,
                               "exact_pool_capacity_delta": expected, "samples": samples}


def verify(version, home, scratch):
    home = home.resolve()
    vm = home / ("jre/lib/amd64/server" if version == 8 else "lib/server") / "libjvm.so"
    receipt = {"version": version, "libjvm_sha256": hashlib.sha256(vm.read_bytes()).hexdigest()}
    # Check every shipped ELF, including launchers and non-*.so helpers.
    # This proves linkage. The Java probes independently check executed paths.
    elf = []
    skipped = []
    for path in home.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        with path.open("rb") as f:
            if f.read(4) != b"\x7fELF":
                continue
            elf.append(str(path.relative_to(home)))
            marker = b"BLOODY_JAVA%s" if path == vm else b"BLOODY_COMPONENT %s%s"
            if marker not in f.read():
                skipped.append(str(path.relative_to(home)))
    require(elf and not skipped, f"JDK native libraries missing Blood: {skipped}")
    receipt["native_binaries"] = len(elf)
    if version != 8:
        receipt["matching_module_binaries"] = verify_module_natives(home, set(elf))
    env = os.environ.copy()
    for key in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "JDK_ALTERNATE_VM",
                "BLOODY_JAVA_STATS", "BLOODY_JAVA_COMPONENTS", "CLASSPATH"):
        env.pop(key, None)
    env.update(JAVA_HOME=str(home), LC_ALL="C", PATH=str(home / "bin") + ":" + env["PATH"])

    def invoke(tool, *args, stats=False, reject=False):
        command = [str(home / "bin" / tool), *map(str, args)]
        local = dict(env)
        if stats:
            local["BLOODY_JAVA_STATS"] = "1"
        p = subprocess.run(command, cwd=scratch, env=local, timeout=100, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, errors="replace")
        complaint = " ".join(command) + "\n" + p.stdout[-3500:]
        if reject:
            require(0 < p.returncode < 128 and "BLOODY_JAVA " not in p.stdout, complaint)
        else:
            require(p.returncode == 0, complaint)
        require("WARNING in native method" not in p.stdout, complaint)
        if not stats:
            require("BLOODY_JAVA " not in p.stdout, "Unexpected output without opt-in")
        return p.stdout

    cpu = "-XX:ActiveProcessorCount=2"
    version_text = invoke("java", cpu, "-version")
    require("BloodyJava" in version_text or "Bloody-Java" in version_text,
            "Missing build identity: " + version_text)
    receipt["runtime"] = version_text.strip().splitlines()[-3:]
    if version != 8:
        result = invoke("jimage", "-J" + cpu, "-J-Xmx256m", "verify", home / "lib/modules")
        require("jimage:" in result and "ERROR" not in result, result[-1800:])
        receipt["jimage_verified"] = True
    sources = [p for p in (ROOT / "tests").glob("*.java")
               if (version >= 21 or p.name != "VirtualStacks.java") and
               (version >= 25 or p.name != "ForeignArena.java")]
    classes = scratch / "compiled classes"
    classes.mkdir()
    invoke("javac", "-J" + cpu, "-J-Xmx256m", "-d", classes, *sorted(sources))
    jar = scratch / "a path with spaces.jar"
    invoke("jar", "-J" + cpu, "cfe", jar, "AllocationCount", "-C", classes, ".")
    conflicts = ("-UseSerialGC", "+UseTLAB", "+UseG1GC", "+UseParallelGC", "+UseParallelOldGC",
                 "+UseConcMarkSweepGC", "+UseParNewGC", "+UseShenandoahGC", "+UseZGC", "+UseEpsilonGC")
    for option in conflicts:
        failed = invoke("java", cpu, "-XX:+UnlockExperimentalVMOptions", "-XX:" + option,
                        "-version", reject=True, stats=True)
        expected = ["Bloody Java requires the serial collector.", f"Option -XX:{option} not supported",
                    f"Unrecognized VM option '{option[1:]}'"]
        if option == "-UseSerialGC":
            expected.append("Garbage collector not selected (default collector explicitly disabled)")
        if option == "+UseTLAB":
            expected = ["Bloody Java requires -XX:-UseTLAB."]
        require(any(reason in failed for reason in expected), "Unrelated option failure: " + failed)
    receipt["conflicting_options_rejected"] = True
    receipt["rejected_flags"] = ["-XX:" + flag for flag in conflicts]
    explicit = invoke("java", cpu, "-XX:+UseSerialGC", "-XX:-UseTLAB", "-version", stats=True)
    require(parse(explicit)["concurrent"][0] > 0, "Explicit Serial GC startup missed Blood")
    receipt["explicit_serial_startup"] = True

    def run(check, *args):
        text = invoke("java", cpu, "-cp", classes, *args, stats=True)
        require(check in text, f"Missing {check}: " + text[-1200:])
        return parse(text), text

    compiled = ["-Xbatch", "-XX:CompileThreshold=100", "-XX:+PrintCompilation"]
    for mode, flags in (("interpreter", ["-Xint"]), ("jit", compiled),
                        ("c1", compiled + ["-XX:TieredStopAtLevel=1"]),
                        ("c2", compiled + ["-XX:-TieredCompilation"])):
        reads = []
        for count in (50000, 150000):
            stats, text = run("PASS count", "-Xms128m", "-Xmx128m", "-Xmn80m", *flags, "-jar", jar, count)
            if mode != "interpreter":
                require("AllocationCount::main" in text, f"{mode} allocation loop was not compiled")
            require(stats["pressure"][0] == 0, "Count probe must run without a collection")
            reads.append(stats["concurrent"])
        delta = [b - a for a, b in zip(*reads)]
        # Startup can vary by a handful of allocations, especially with CDS.
        # Bounds are much smaller than one object per iteration.
        require(199900 <= delta[0] <= 200100 and 6300000 <= delta[1] <= 8100000,
                f"{mode}: expected 200000 extra allocations, observed {delta}")
        receipt[mode + "_delta"] = delta

    verify_regions(run, receipt)
    verify_direct(run, receipt)

    resize = []
    for count in (2, 18):
        stats, _ = run("PASS resize", "-Xint", "-Xms24m", "-Xmx48m", "NativeResize", count)
        resize.append(stats["realloc"])
    delta = [b - a for a, b in zip(*resize)]
    require(32 <= delta[0] and 33554432 <= delta[1] < 34000000, f"Native resize bypass: {delta}")
    receipt["realloc_delta"] = delta
    if version >= 25:
        stats, _ = run("PASS foreign arena", "-Xint", "-Xms24m", "-Xmx48m", "ForeignArena")
        require(stats["malloc"][1] >= 16 * 1024 ** 2, "Native arena allocations were not counted")
        receipt["foreign_arenas"] = 16

    env["BLOODY_JAVA_COMPONENTS"] = "1"
    _, mapped = run("PASS mapped file and direct slices released", "-Xmx48m", "MappedFile")
    del env["BLOODY_JAVA_COMPONENTS"]
    nio = parse(mapped, "BLOODY_COMPONENT libnio.so ")
    require(nio["map"] == nio["unmap"] == (1, 2097152),
            f"Unbalanced NIO mapping or release: {nio}")
    for component in ("java", "libjava.so", "libjli.so"):
        parse(mapped, f"BLOODY_COMPONENT {component} ")
    receipt["nio_map"] = nio["map"]
    receipt["nio_unmap"] = nio["unmap"]
    receipt["direct_and_mapped_views_released"] = True

    gc = ["-Xms32m", "-Xmx48m", "-Xmn12m", "-XX:MaxTenuringThreshold=2",
          "-XX:+UnlockDiagnosticVMOptions", "-XX:+VerifyBeforeGC", "-XX:+VerifyAfterGC"]
    modes = {"verified": ["-XX:NativeMemoryTracking=summary", "-Xcheck:jni"],
             "wide": ["-XX:-UseCompressedOops", "-XX:ObjectAlignmentInBytes=16"]}
    if version == 25:
        modes["compact_headers"] = ["-XX:+UseCompactObjectHeaders"]
    for mode, flags in modes.items():
        stats, text = run(f"PASS heap java={'1.8' if version == 8 else version}",
                          *gc, *flags, "BloodyProbe", version)
        for key in ("serial", "concurrent", "miss", "reset", "survivor", "plan", "trace",
                    "move", "clear", "pressure", "malloc", "realloc", "free", "map", "protect", "tenure"):
            require(stats[key][0] > 0, f"Inactive {key}: {stats}")
        require(stats["concurrent"][1] > 2 * 48 * 1024 ** 2, "Insufficient reclamation pressure")
        receipt[mode] = {"collections": int(re.search(r"collections=(\d+)", text).group(1)),
                         "counters": stats}

    # 8u's serial collector reads MaxTenuringThreshold directly. AlwaysTenure
    # alone has different semantics in its parallel and serial collectors.
    for mode in ("immediate", "survivors"):
        policy = (["-XX:MaxTenuringThreshold=0", "-XX:PretenureSizeThreshold=8192"]
                  if mode == "immediate" else ["-XX:MaxTenuringThreshold=15"])
        if mode == "survivors" and version <= 11:
            policy += ["-XX:+UnlockExperimentalVMOptions", "-XX:SurvivorAlignmentInBytes=32"]
        stats, text = run("PASS automatic GC", "-Xms24m", "-Xmx32m", "-Xmn6m",
                          "-XX:+DisableExplicitGC", "-XX:+UnlockDiagnosticVMOptions",
                          "-XX:+VerifyBeforeGC", "-XX:+VerifyAfterGC", *policy, "AutomaticGc")
        require(stats["pressure"][0] >= 4, "No automatic allocation pressure")
        require((stats["survivor"][0] == 0) == (mode == "immediate"), f"Wrong {mode} policy")
        require(stats["promote"][0] > 0, "No promotion decisions")
        receipt[mode] = {key: stats[key][0] for key in ("survivor", "promote", "pressure")}
    stats, text = run("PASS resize heap", "-Xms16m", "-Xmx128m", "-XX:NewRatio=2",
                      "-XX:MinHeapFreeRatio=20", "-XX:MaxHeapFreeRatio=40",
                      "-XX:+UnlockDiagnosticVMOptions", "-XX:+VerifyBeforeGC",
                      "-XX:+VerifyAfterGC", "HeapElasticity")
    require(stats["old"][0] > 0 and stats["young"][0] > 0, "Inactive generation sizing")
    sizes = re.search(r"initial=(\d+) peak=(\d+) end=(\d+)", text)
    receipt["committed_heap"] = dict(zip(("initial", "peak", "end"), map(int, sizes.groups())))
    receipt["size_decisions"] = {name: stats[name][0] for name in ("young", "old")}
    run("PASS reference queues", "-Xint", *gc, "ReferenceLifetimes")
    receipt["reference_queues"] = True
    for kind in ("heap", "direct"):
        run("PASS recovery " + kind, "-Xms16m", "-Xmx24m", "-XX:MaxDirectMemorySize=8m",
            "Exhaustion", kind)
        receipt[kind + "_recovery"] = True
    receipt["soft_cache_cleared"] = True
    if version >= 21:
        stats, _ = run("PASS virtual stacks 256", *gc, "VirtualStacks")
        require(stats["move"][0] and stats["trace"][0], "Virtual stacks never moved through GC")
        receipt["virtual_threads"] = 256
    for _ in range(3):
        require(parse(invoke("java", cpu, "-Xmx32m", "-version", stats=True))["concurrent"][0],
                "No heap startup activity")
    receipt["clean_restarts"] = 3
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("versions", nargs="*", type=int)
    parser.add_argument("--root", type=Path, default=ROOT / "dist")
    parser.add_argument("--image", type=Path, help="Single unpacked JDK to check before publication")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    versions = args.versions or VERSIONS
    if (len(set(versions)) != len(versions) or any(v not in VERSIONS for v in versions)
            or (args.image and len(versions) != 1)):
        parser.error("Choose 8, 11, 16, 21 or 25. --image requires one release.")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    reports = []
    for v in versions:
        with tempfile.TemporaryDirectory(prefix=f"bj-{v}-") as tmp:
            info = verify(v, args.image or args.root / f"jdk-{v}", Path(tmp))
        reports.append(info)
        print(f"PASS {v}   objects (int/JIT) {info['interpreter_delta'][0]}/{info['jit_delta'][0]}"
              f"   direct +{info['direct_delta'][1]} B   collections {info['verified']['collections']}"
              "   heap, direct and metadata OOM recovered", flush=True)
    if args.report:
        args.report.write_text(json.dumps(reports, indent=2) + "\n")


if __name__ == "__main__":
    main()
