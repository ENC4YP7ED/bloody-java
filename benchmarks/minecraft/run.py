#!/usr/bin/env python3
"""Compare the five Bloody Java images to matching Temurin JDKs on vanilla servers."""
import argparse
from datetime import datetime, timezone
import hashlib
import itertools
import json
import os
from pathlib import Path
import platform
import random
import shutil
import subprocess
import tempfile
import time

from metrics import measure, require
from server import execute, MODES, verify_eula
from workload import BLOCKS, SEED, STANDS, TICKS, WARMUP, SPRINT

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
JDKS = (8, 11, 16, 21, 25)
CASES = [(v, "1.16.5") for v in JDKS] + [(16, "1.17.1"), (21, "1.21.11"), (25, "26.4.1")]
MINIMUM = {"1.16.5": 8, "1.17.1": 16, "1.21.11": 21, "26.4.1": 25}
EXPECTED = {8: "1.8.0_514-b01", 11: "11.0.33.1+1", 16: "16.0.2+7",
            21: "21.0.13.1+2", 25: "25.0.5.1+2"}
STOCK_VENDOR = {8: "Temurin", 11: "Eclipse Adoptium", 16: "Eclipse Foundation",
                21: "Eclipse Adoptium", 25: "Eclipse Adoptium"}
IGNORE = shutil.ignore_patterns("console.log", "probe.tsv", "logs", "eula.txt", "times.json",
                                "server.properties", "crash-reports", "session.lock")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def folder_hash(path):
    entries = list(path.rglob("*"))
    files = sorted(p for p in entries if p.is_file())
    require(files and not any(p.is_symlink() for p in entries), "Invalid world snapshot")
    listing = "\n".join(f"{digest(p)}  {p.relative_to(path)}" for p in files)
    return hashlib.sha256(listing.encode()).hexdigest()


def emit(path, value):
    """Only publish a complete file. Never mix a rerun with existing results."""
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        json.dump(value, out, sort_keys=True, indent=2)
        out.write("\n")
    try:
        os.link(out.name, path)
    finally:
        os.unlink(out.name)


def build_probe(home, work):
    with tempfile.TemporaryDirectory(dir=work) as folder:
        root = Path(folder)
        subprocess.run([home / "bin/javac", "-J-XX:ActiveProcessorCount=2", "-proc:none",
                        "-d", root, HERE / "TickProbe.java"], check=True, timeout=90)
        (root / "manifest").write_text("Premain-Class: TickProbe\n")
        subprocess.run([home / "bin/jar", "-J-XX:ActiveProcessorCount=2", "cfm",
                        root / "probe.jar", "manifest", "TickProbe.class"],
                       cwd=root, check=True, timeout=90)
        os.replace(root / "probe.jar", work / "probe.jar")


def plan(cases, mode_names, seed):
    # All permutations balance position and immediate predecessor within one
    # case. Rotate case order between rounds to spread changes in host load.
    rng = random.Random(seed)
    orders = {}
    for case in cases:
        choices = list(itertools.permutations(mode_names))
        rng.shuffle(choices)
        orders[case] = choices
    for block in range(len(choices)):
        shuffled = list(cases)
        rng.shuffle(shuffled)
        for case in shuffled:
            for index, mode in enumerate(orders[case][block]):
                yield (block + 1, *case, index + 1, mode)


def check_runtime(result, major, mode):
    base = EXPECTED[major]
    if mode == "bloody":
        # The 8u build system places the suffix ahead of the build number.
        runtime = base.replace("-b", "-BloodyJava-b") if major == 8 else base + "-BloodyJava"
        vendor = "Olivia"
    else:
        runtime = base + ("-LTS" if major in (21, 25) else "")
        vendor = STOCK_VENDOR[major]
    require(result["vendor"] == vendor and result["java_version"] == runtime,
            f"Wrong VM for JDK {major} {mode}: {result['java_version']} by {result['vendor']}")


def vm_id(home, major, bloody):
    lib = "jre/lib/amd64/server" if major == 8 else "lib/server"
    vm = digest(home / lib / "libjvm.so")
    executable = digest(home / "bin/java")
    ident = {"jvm_sha256": vm, "java_sha256": executable}
    if bloody:
        receipt = json.loads((home / "bloody.json").read_text())
        require(receipt["version"] == major and vm == receipt["libjvm_sha256"],
                "Image does not match its own receipt")
        require(receipt["blood_release"] == "0.0.30", "Unexpected Blood release")
        versions = (PROJECT / "versions.lock").read_text().splitlines()
        pin, = (line.split()[2] for line in versions if line.split()[:1] == [str(major)])
        require(receipt["openjdk_commit"] == pin, "Unexpected OpenJDK source")
        ident.update(blood=receipt["blood_release"], commit=receipt["openjdk_commit"],
                     manifest=digest(home / "bloody.sha256"))
    else:
        require(not (home / "bloody.json").exists(), "Expected an unmodified comparison VM")
    return ident


def cpu_times(cpus):
    lines = Path("/proc/stat").read_text().splitlines()
    result = {}
    for line in lines:
        label, *values = line.split()
        if label.startswith("cpu") and label[3:].isdigit() and int(label[3:]) in cpus:
            fields = list(map(int, values[:8]))
            result[int(label[3:])] = (sum(fields), fields[3] + fields[4])
    require(len(result) == len(cpus), "CPU set unavailable")
    return result


def busy(before, after):
    total = sum(after[c][0] - before[c][0] for c in before)
    idle = sum(after[c][1] - before[c][1] for c in before)
    return round(100 * (1 - idle / total), 2)


def temperature():
    values = []
    for label in Path("/sys/class/hwmon").glob("*/temp*_label"):
        if label.read_text().startswith(("Package id", "Tctl", "Tdie")):
            values.append(int(label.with_name(label.name.replace("label", "input")).read_text()) / 1000)
    return max(values) if values else None


class HeatMonitor:
    """Keep the original timing intact. Abort the attempt instead of pausing the JVM."""
    def __init__(self):
        self.samples = []

    def __call__(self, elapsed_ns):
        value = temperature()
        if value is None:
            return
        self.samples.append([elapsed_ns, value])
        if value >= 98 or (len(self.samples) >= 3 and min(v for _, v in self.samples[-3:]) >= 92):
            raise RuntimeError(f"Stopped for CPU temperature {value} C")


def wait_ready(args):
    deadline = time.monotonic() + args.wait
    while True:
        if shutil.disk_usage(args.work).free < args.reserve_gib * 2**30:
            raise RuntimeError("Not enough disk space for a server trial")
        start = cpu_times(args.cpus)
        time.sleep(2)
        utilization = busy(start, cpu_times(args.cpus))
        temp = temperature()
        if utilization <= args.max_busy and (temp is None or temp <= args.max_start_c):
            return {"preflight_busy_pct": utilization, "preflight_c": temp}
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Host busy or hot: {utilization}%, {temp} C")
        time.sleep(3)


def prepare(args, stocks, versions):
    root = args.work
    for version in versions:
        dest = root / "snapshots" / version
        if dest.exists():
            continue
        wait_ready(args)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            run = Path(tmp)
            execute(run, stocks[MINIMUM[version]], root / "servers" / (version + ".jar"),
                    args.eula, root / "probe.jar", version, "stock", args.cpus, prepare=True,
                    observe=HeatMonitor())
            log = (run / "console.log").read_text(errors="replace")
            require("BJ_SPAWNED" in log and "Stopping server" in log and
                    (run / "world/level.dat").is_file(), "No validated world")
            staging = run.parent / (run.name + "-snapshot")
            try:
                shutil.copytree(run, staging, ignore=IGNORE)
                staging.rename(dest)
            finally:
                if staging.exists():
                    shutil.rmtree(staging)
        print(f"Prepared {version} snapshot {folder_hash(dest)[:16]}", flush=True)


def validate_world(path):
    import gzip
    # Minecraft 26.4 moved the settings out of level.dat.
    level = path / "world/level.dat"
    extra = path / "world/data/minecraft/world_gen_settings.dat"
    data = gzip.decompress((extra if extra.exists() else level).read_bytes())
    for label in [b"minecraft:flat", b"minecraft:bedrock", b"minecraft:dirt",
                  b"minecraft:grass_block", SEED.to_bytes(8, "big")]:
        require(label in data, f"Expected flat world seed/layer unavailable: {label}")
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        from workload import write
        version = path.name
        write(Path(tmp), version)
        require(folder_hash(Path(tmp) / "datapacks") == folder_hash(path / "world/datapacks"),
                "Snapshot data pack differs from workload.py")


def case_key(case):
    major, version = case
    return f"jdk-{major}-mc-{version}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eula", type=Path, required=True, help="Pre-existing accepted EULA file")
    parser.add_argument("--work", type=Path, required=True, help="Directory created by fetch.py")
    parser.add_argument("--images", type=Path, default=PROJECT / "dist")
    parser.add_argument("--cpus", type=int, nargs=4, default=sorted(os.sched_getaffinity(0))[:4])
    parser.add_argument("--wait", type=int, default=1200, help="Maximum preflight wait per run")
    parser.add_argument("--max-start-c", type=int, default=76)
    parser.add_argument("--max-busy", type=int, default=20)
    parser.add_argument("--reserve-gib", type=int, default=5)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--proof-only", action="store_true", help="Run the counter checks and stop before timing")
    parser.add_argument("--cases", nargs="+", choices=list(map(case_key, CASES)))
    args = parser.parse_args()
    args.work = args.work.resolve(strict=True)
    args.eula = args.eula.resolve(strict=True)
    verify_eula(args.eula)
    require(len(set(args.cpus)) == 4 and set(args.cpus) <= os.sched_getaffinity(0), "Choose four available CPUs")
    require(args.reserve_gib >= 3 and 0 <= args.max_busy <= 100 and args.wait > 0, "Invalid budget")
    require(not (args.proof_only and args.prepare_only), "Choose one stop point")
    require(shutil.which("bwrap") and shutil.which("taskset"), "Need bubblewrap and taskset")
    cases = [case for case in CASES if args.cases is None or case_key(case) in args.cases]
    versions = sorted({version for _, version in cases})
    work = args.work
    stock = {v: work / "stock" / f"jdk-{v}" for v in JDKS}
    bloody = {v: args.images / f"jdk-{v}" for v in JDKS}
    (work / "snapshots").mkdir(exist_ok=True)
    lock = json.loads((HERE / "servers.json").read_text())
    for v in versions:
        file = work / "servers" / (v + ".jar")
        require(file.stat().st_size == lock[v]["size"] and digest(file) == lock[v]["sha256"],
                f"Server archive mismatch: {v}")
    build_probe(stock[8], work)
    prepare(args, stock, versions)
    for v in versions:
        validate_world(work / "snapshots" / v)
    if args.prepare_only:
        return

    identities = {}
    for major in sorted(set(v for v, _ in cases)):
        identities[str(major)] = {
            "stock": vm_id(stock[major], major, False),
            "bloody": vm_id(bloody[major], major, True),
        }
    snapshots = {v: folder_hash(work / "snapshots" / v) for v in versions}
    results = work / "results"
    results.mkdir(exist_ok=True)
    order = list(plan(cases, tuple(MODES), SEED))
    configuration = {
        "os": platform.system(), "arch": platform.machine(), "kernel": platform.release(),
        "cpu": next(v.split(":", 1)[1].strip() for v in Path("/proc/cpuinfo").read_text().splitlines()
                    if v.startswith("model name")),
        "physical_cores": [int(Path(f"/sys/devices/system/cpu/cpu{c}/topology/core_id").read_text())
                           for c in args.cpus],
        "cpus": args.cpus, "max_busy_pct": args.max_busy, "max_start_c": args.max_start_c,
        "max_heap_mib": 2048, "initial_heap_mib": 1024, "jvms": identities,
        "timed_allocation_counters": False, "mode_flags": MODES,
        "toolchain_lock": digest(PROJECT / "toolchains.lock"),
        "cases": list(map(case_key, cases)), "seed": SEED, "stands": STANDS,
        "warmup": WARMUP, "ticks": TICKS, "sprint_ticks": SPRINT, "blocks_per_tick": BLOCKS, "snapshots": snapshots,
        "server_sha256": {v: lock[v]["sha256"] for v in versions},
        "harness": {p.name: digest(p) for p in sorted(HERE.iterdir())
                    if p.name in ("TickProbe.java", "run.py", "server.py", "workload.py", "metrics.py", "servers.json")},
    }
    manifest = results / "configuration.json"
    if manifest.exists():
        require(json.loads(manifest.read_text()) == configuration, "Refusing to mix different experiments")
    else:
        emit(manifest, configuration)
    config_hash = digest(manifest)
    # Event counters add two atomic updates on the allocation path. Use them
    # to verify each VM/server combination once, outside the measured plan.
    proofs = [(0, major, version, 0, "bloody") for major, version in cases]
    jobs = [(True, proofs)] + ([] if args.proof_only else [(False, order)])
    for diagnostic, series in jobs:
        for seq, job in enumerate(series, 1):
            trial(diagnostic, seq, job, len(series), args, results, stock, bloody, configuration, config_hash)
    print("Completed", len(proofs), "proofs and", 0 if args.proof_only else len(order),
          "timed server launches", flush=True)


def trial(diagnostic, seq, job, size, args, results, stock, bloody, configuration, config_hash):
    block, major, version, position, mode = job
    work = args.work
    kind = "proof" if diagnostic else "trial"
    output = results / f"{kind}-{seq:03}.json"
    title = f"{kind} {seq}/{size} JDK {major} MC {version} {mode} block {block}"
    if output.exists():
        previous = json.loads(output.read_text())
        require(previous["configuration"] == config_hash and previous["sequence"] == seq
                and previous["mode"] == mode and previous["jdk"] == major and previous["block"] == block
                and previous["position"] == position and (previous["blood_concurrent"] > 0) == diagnostic
                and previous["minecraft"] == version, "Different prior result")
        return
    print("BEGIN", title, flush=True)
    seed = work / "snapshots" / version
    home = (bloody if mode == "bloody" else stock)[major]
    jar = work / "servers" / (version + ".jar")
    key = "bloody" if mode == "bloody" else "stock"
    require(vm_id(home, major, mode == "bloody") == configuration["jvms"][str(major)][key],
            "Runtime changed between trials")
    require(digest(jar) == configuration["server_sha256"][version], "Server changed between trials")
    with tempfile.TemporaryDirectory(dir=work, prefix="trial-") as directory:
        run = Path(directory)
        shutil.copytree(seed, run, dirs_exist_ok=True)
        require(folder_hash(run) == configuration["snapshots"][version], "World changed during trial setup")
        preflight = wait_ready(args)
        start = datetime.now(timezone.utc).isoformat(timespec="seconds")
        initial = cpu_times(args.cpus)
        heat = HeatMonitor()
        try:
            times = execute(run, home, jar, args.eula, work / "probe.jar", version, mode,
                            args.cpus, diagnostics=diagnostic, observe=heat)
            load = busy(initial, cpu_times(args.cpus))
            temp = temperature()
            result = measure(run, times, mode, diagnostics=diagnostic)
            check_runtime(result, major, mode)
        except Exception:
            for source in ["probe.tsv", "console.log"]:
                if (run / source).exists():
                    shutil.copyfile(run / source, work / ("last-failure-" + source))
            raise
        result.update(configuration=config_hash, sequence=seq, block=block, position=position,
                      jdk=major, minecraft=version, mode=mode, start_utc=start, busy_pct=load,
                      finish_c=temp, temperatures=heat.samples, **preflight)
        emit(output, result)
        m = result["metrics"]
        print("PASS", title, "mspt", m["mean_mspt"], "p95", m["p95_mspt"], "RSS", m["rss_mib"],
              "ticks", m["sample_ticks"], flush=True)


if __name__ == "__main__":
    main()
