#!/usr/bin/env python3
"""Check 6 GiB virtual reservations on hosts that can accommodate them."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import tempfile

from integrity import digest
from verify import ROOT, VERSIONS, parse, require


def exercise(images, versions, work):
    env = os.environ.copy()
    for key in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "JDK_ALTERNATE_VM",
                "BLOODY_JAVA_STATS", "BLOODY_JAVA_COMPONENTS", "CLASSPATH"):
        env.pop(key, None)
    javac = images / f"jdk-{min(versions)}" / "bin/javac"
    subprocess.run([javac, "-J-XX:ActiveProcessorCount=2", "-J-Xmx128m", "-proc:none",
                    "-d", work, ROOT / "tests/large/HeapRange.java", ROOT / "examples/MemoryTour.java"],
                   env=env, cwd=work, timeout=100, check=True)
    env["BLOODY_JAVA_STATS"] = "1"
    records = []
    for version in versions:
        image = images / f"jdk-{version}"
        vm = image / ("jre/lib/amd64/server" if version == 8 else "lib/server") / "libjvm.so"
        checksum = digest(vm)
        for flag, mode in (("+", "true"), ("-", "false")):
            cmd = [image / "bin/java", "-XX:ActiveProcessorCount=2", "-Xms32m", "-Xmx6g",
                   f"-XX:{flag}UseCompressedOops", "-XX:NativeMemoryTracking=summary",
                   "-cp", work, "HeapRange", mode]
            p = subprocess.run(cmd, capture_output=True, env=env, cwd=work, timeout=70, text=True)
            result = re.search(r"PASS max=(\d+) start=(\d+) end=(\d+)", p.stdout)
            require(p.returncode == 0 and result and "checksum 66649344" in p.stdout,
                    f"JDK {version}, compressed oops {mode}: {p.stdout[-800:]} {p.stderr[-1200:]}")
            counters = parse(p.stderr)
            require(counters["map"][1] >= 6 * 1024**3 and counters["concurrent"][0] > 65000,
                    "Missing virtual memory or object activity")
            records.append({"version": version, "compressed_oops": mode == "true",
                            "libjvm_sha256": checksum, "map_calls_bytes": counters["map"],
                            "heap_bytes": dict(zip(("max", "start", "end"), map(int, result.groups())))})
            print(f"JDK {version}  compressed={mode}  {result.group(0)}", flush=True)
    return records


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("versions", nargs="*", type=int)
    parser.add_argument("--root", type=Path, default=ROOT / "dist")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    versions = args.versions or VERSIONS
    if len(set(versions)) != len(versions) or any(v not in VERSIONS for v in versions):
        parser.error("Choose distinct releases from 8, 11, 16, 21 and 25")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory(prefix="bj-range-") as directory:
        records = exercise(args.root.resolve(), versions, Path(directory))
    if args.report:
        args.report.write_text(json.dumps(records, indent=2) + "\n")
