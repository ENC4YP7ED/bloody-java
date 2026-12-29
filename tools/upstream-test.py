#!/usr/bin/env python3
"""Run selected upstream main programs directly, without the jtreg harness."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import tempfile

from integrate import PINS
from verify import ROOT, require


def exercise(version, tree, image, work):
    pin = PINS[version]
    directory = "jdk/test/java" if version == 8 else "test/jdk/java"
    flags = {
        "Basic": [],
        "EnqueuePollRace": ["-Xmx10M"],
        "PhantomReferentClearing": [],
        "ReferenceEnqueue": [],
        "ReferenceEnqueuePending": [],
        "DirectBufferAllocTest": ["-XX:MaxDirectMemorySize=128m"] +
                                 ([] if version == 8 else ["-XX:-ExplicitGCInvokesConcurrent"]),
    }
    env = os.environ.copy()
    for key in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "JDK_ALTERNATE_VM",
                "BLOODY_JAVA_STATS", "BLOODY_JAVA_COMPONENTS", "CLASSPATH"):
        env.pop(key, None)
    env.update(JAVA_HOME=str(image), PATH=str(image / "bin") + ":" + env["PATH"], LC_ALL="C")
    receipt = {"version": version, "openjdk_commit": pin, "tests": {}}
    vm = image / ("jre/lib/amd64/server" if version == 8 else "lib/server") / "libjvm.so"
    receipt["libjvm_sha256"] = hashlib.sha256(vm.read_bytes()).hexdigest()
    files = []
    for name in flags:
        subdir = "nio/Buffer" if name == "DirectBufferAllocTest" else "lang/ref"
        rel = f"{directory}/{subdir}/{name}.java"
        source = subprocess.check_output(["git", "-C", tree, "show", f"{pin}:{rel}"])
        path = work / f"{name}.java"
        path.write_bytes(source)
        files.append(path)
        receipt["tests"][name] = {"source": rel, "sha256": hashlib.sha256(source).hexdigest()}
    subprocess.run([image / "bin/javac", "-J-XX:ActiveProcessorCount=2", "-J-Xmx256m", "-proc:none",
                    "-d", work, *files], cwd=work, env=env, timeout=100, check=True)
    env["BLOODY_JAVA_STATS"] = "1"
    for name, options in flags.items():
        args = ["-XX:ActiveProcessorCount=2", *options]
        if not any(o.startswith("-Xmx") for o in args):
            args.append("-Xmx64m")
        p = subprocess.run([image / "bin/java", *args, "-cp", work, name],
                           cwd=work, env=env, timeout=120, text=True, errors="replace",
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        require(p.returncode == 0 and re.search(r"^BLOODY_JAVA .*concurrent=[1-9]\d*/", p.stdout, re.M),
                f"{name} exited with {p.returncode}\n" + p.stdout[-1800:])
        receipt["tests"][name].update(options=args, exit_status=p.returncode)
        print(f"PASS JDK {version}  {name}", flush=True)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", type=int, choices=PINS)
    parser.add_argument("tree", type=Path, help="Local openjdk/jdkNu checkout with the locked commit")
    parser.add_argument("--home", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    image = args.home or ROOT / "dist" / f"jdk-{args.version}"
    with tempfile.TemporaryDirectory(prefix="bj-upstream-") as work:
        result = exercise(args.version, args.tree.resolve(), image.resolve(), Path(work))
    if args.report:
        args.report.write_text(json.dumps(result, indent=2) + "\n")
