#!/usr/bin/env python3
"""Separate Java 25 diagnostic. Keep thread sampling out of the scored runs."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
import time

from analysis import read, validate
from metrics import require
from run import (HeatMonitor, PROJECT, check_runtime, digest, emit, folder_hash,
                 vm_id, wait_ready)
from server import execute, MODES, verify_eula


# label, flags, expected (Serial GC, TLABs). Run this in its own process.
VARIANTS = {
    "stock": ([], False, True),
    "serial_tlab": (["-XX:+UseSerialGC"], True, True),
    "no_tlab": (["-XX:-UseTLAB"], False, False),
    "serial": (["-XX:+UseSerialGC", "-XX:-UseTLAB"], True, False),
    "bloody": ([], True, False),
}


def parse_stat(text):
    """Fields 14, 15 and 22 follow a parenthesized name which can contain ')'."""
    pid, rest = text.split(" (", 1)
    name, fields = rest.rsplit(") ", 1)
    values = fields.split()
    return (int(pid), int(values[19])), name, int(values[11]) + int(values[12])


def find_vm(parent, work, executable):
    # Follow the benchmark runner's own bubblewrap children only.
    pending = [parent]
    while pending:
        pid = pending.pop()
        proc = Path("/proc") / str(pid)
        try:
            if (proc / "exe").samefile(executable) and (proc / "cwd").samefile(work):
                return proc
            children = (proc / "task" / str(pid) / "children").read_text().split()
            pending.extend(map(int, children))
        except (FileNotFoundError, ProcessLookupError):
            continue
    raise RuntimeError("Cannot locate the isolated server JVM")


def snapshot(proc):
    threads = {}
    for path in (proc / "task").iterdir():
        try:
            key, name, ticks = parse_stat((path / "stat").read_text())
        except (FileNotFoundError, ProcessLookupError):
            continue
        threads[key] = (name, ticks)
    return time.monotonic_ns(), parse_stat((proc / "stat").read_text())[2], threads


def combine(samples):
    hz = os.sysconf("SC_CLK_TCK")
    total = Counter()
    for before, after in zip(samples, samples[1:]):
        dt = after[0] - before[0]
        require(0 < dt < 2_000_000_000, "Thread sampling gap")
        for key in before[2].keys() & after[2].keys():
            name, ticks = after[2][key]
            delta = ticks - before[2][key][1]
            require(delta >= 0, "Negative CPU ticks")
            total[name] += delta
    span = (samples[-1][0] - samples[0][0]) / 1e9
    cpu = samples[-1][1] - samples[0][1]
    require(span > 0 and cpu > 0, "No CPU time measured")
    return dict(seconds=span, observations=len(samples), clock_ticks_per_second=hz,
                process_ticks=cpu, thread_ticks={k: v for k, v in total.items() if v},
                cores=round(cpu / hz / span, 4))


class Observer:
    def __init__(self, work, home):
        self.work = work
        self.executable = home / "bin/java"
        self.heat = HeatMonitor()
        self.samples = []
        self.proc = None

    def __call__(self, elapsed):
        self.heat(elapsed)
        log = (self.work / "console.log").read_bytes()
        if b"BJ_MEASURE_BEGIN" in log and b"BJ_MEASURE_PASS" not in log:
            if self.proc is None:
                self.proc = find_vm(os.getpid(), self.work, self.executable)
            self.samples.append(snapshot(self.proc))

    def results(self, times):
        inside = [s for s in self.samples if times["measure_start"] <= s[0] <= times["measure_end"]]
        require(len(inside) >= 26 and inside[-1][0] - inside[0][0] >= 25e9, "Short observation")
        return combine(inside)


def verify_run(folder, mode, version, times):
    log = (folder / "console.log").read_text(errors="replace")
    markers = ["BJ_WARM_BEGIN", "BJ_WARM_PASS", "BJ_MEASURE_BEGIN", "BJ_MEASURE_PASS"]
    if version == "26.4.1":
        markers += ["BJ_SPRINT_PASS", "Sprint completed with"]
    require(all(log.count(m) == 1 for m in markers) and "Stopping server" in log
            and "BLOODY_JAVA " not in log and "TickProbe failed:" not in log
            and "BJ_BAD_" not in log.split("BJ_WARM_BEGIN")[-1], "Incomplete server workload")
    require(times["measure_end"] - times["measure_start"] >= 29e9, "Short workload")
    with (folder / "probe.tsv").open() as probe:
        marker, runtime, vendor, gc, tlab, cpus, serial, heap = probe.readline().strip().split("\t")
        counters = [line.split("\t", 2) for line in probe if line[:1].isdigit()]
    active = [(int(t), int(cpu)) for t, cpu, _ in counters
              if times["measure_start"] <= int(t) <= times["measure_end"]]
    require(len(active) >= 70 and active[-1][0] - active[0][0] >= 27e9, "Incomplete process samples")
    probe_cores = (active[-1][1] - active[0][1]) / (active[-1][0] - active[0][0])
    require(0 < probe_cores < 4.1, "Invalid process CPU time")
    check_runtime(dict(java_version=runtime, vendor=vendor), 25, mode)
    _, expect_gc, expect_tlab = VARIANTS[mode]
    require(marker == "VM" and int(cpus) == 4 and int(heap) == 2**31
            and serial == str(expect_gc).lower() and tlab == str(expect_tlab).lower()
            and (expect_gc or "G1" in gc), "Unexpected diagnostic flags")
    return dict(java_version=runtime, vendor=vendor, collector=gc, tlab=expect_tlab,
                probe_cores=round(probe_cores, 4),
                serial=expect_gc, flags=VARIANTS[mode][0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eula", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--images", type=Path, default=PROJECT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reserve-gib", type=int, default=5)
    parser.add_argument("--wait", type=int, default=1200)
    args = parser.parse_args()
    verify_eula(args.eula)
    data = read(args.work / "results")
    cases = validate(data)
    versions = ["1.16.5", "26.4.1"]
    require(all((25, v) in cases for v in versions), "Complete both Java 25 comparisons first")
    config = data["configuration"]
    args.cpus = config["cpus"]
    args.max_busy = config["max_busy_pct"]
    args.max_start_c = config["max_start_c"]
    require(len(set(args.cpus)) == 4 and set(args.cpus) <= os.sched_getaffinity(0)
            and args.reserve_gib >= 3 and args.wait > 0, "Invalid CPU or disk settings")
    require(args.output.resolve() != (args.work / "results").resolve(), "Use a separate output")
    args.output.mkdir(exist_ok=True)
    probe = args.work / "probe.jar"
    identity = dict(configuration=data["trials"][0]["configuration"], probe=digest(probe),
                    sampler=digest(Path(__file__)))
    for version in versions:
        jar = args.work / "servers" / (version + ".jar")
        seed = args.work / "snapshots" / version
        require(digest(jar) == config["server_sha256"][version], "Different server")
        for mode, (flags, _, _) in VARIANTS.items():
            vm = "bloody" if mode == "bloody" else "stock"
            home = (args.images if vm == "bloody" else args.work / "stock") / "jdk-25"
            require(vm_id(home, 25, vm == "bloody") == config["jvms"]["25"][vm], "Different VM")
            output = args.output / f"{version}-{mode}.json"
            key = dict(**identity, version=version, mode=mode)
            if output.exists():
                old = json.loads(output.read_text())
                require(all(old[k] == v for k, v in key.items()), "Different diagnostic")
                continue
            print("Waiting", version, mode, flush=True)
            with tempfile.TemporaryDirectory(dir=args.work) as path:
                work = Path(path)
                shutil.copytree(seed, work, dirs_exist_ok=True)
                require(folder_hash(work) == config["snapshots"][version], "Different snapshot")
                settings = wait_ready(args)
                observer = Observer(work, home)
                # Only this separate process can add extra flag combinations.
                require(MODES.setdefault(mode, flags) == flags, "Unexpected mode definition")
                start = datetime.now(timezone.utc).isoformat(timespec="seconds")
                print("Running", version, mode, start, flush=True)
                times = execute(work, home, jar, args.eula, probe, version, mode, args.cpus,
                                observe=observer)
                runtime = verify_run(work, mode, version, times)
                usage = observer.results(times)
                require(abs(usage["cores"] - runtime["probe_cores"]) <= 0.4,
                        "Process and probe differ by more than 0.4 CPU cores")
                emit(output, dict(**key, **settings, **runtime, **usage, start_utc=start,
                                  temperatures=observer.heat.samples))
                print("PASS", version, mode, usage["cores"], "cores", flush=True)


if __name__ == "__main__":
    main()
