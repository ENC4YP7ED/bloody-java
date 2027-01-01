#!/usr/bin/env python3
"""Observe six consecutive windows per JVM, separately from the fresh-process scores."""
import argparse
from datetime import datetime, timezone
from itertools import permutations
import json
import os
from pathlib import Path
import shutil
import tempfile
import time

from analysis import read, validate
from metrics import require, summarize
from run import (CASES, HERE, PROJECT, HeatMonitor, busy, case_key, check_runtime, cpu_times,
                 digest, emit, folder_hash, vm_id, wait_ready)
from server import MODES, Server, sandbox, verify_eula
from thread_cpu import combine, find_vm, snapshot
from workload import settings

WINDOWS = 6


def order(case):
    orders = list(permutations(MODES))
    return orders[CASES.index(case) % len(orders)]


def siblings(cpus):
    mask = 0
    for cpu in cpus:
        path = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings")
        mask |= int(path.read_text().replace(",", ""), 16)
    return [i for i in range(mask.bit_length()) if i not in cpus and mask & (1 << i)]


def host_reading(cpus):
    counts = []
    for cpu in cpus:
        path = Path(f"/sys/devices/system/cpu/cpu{cpu}/thermal_throttle/core_throttle_count")
        try:
            counts.append(int(path.read_text()))
        except OSError:
            counts = None
            break
    return cpu_times(cpus), counts


def host_delta(before, after):
    (first, low), (last, high) = before, after
    events = None
    if low is not None and high is not None:
        events = [b - a for a, b in zip(low, high, strict=True)]
        require(min(events) >= 0, "Core counter reset")
    return dict(busy_pct=busy(first, last), core_events=events)


def decode_window(rows, times, start, end):
    """Reconstruct only changes between complete JMX polls in this window."""
    inside = [row for row in rows if start <= row[0] <= end]
    require(len(inside) >= 70 and all(len(row) == 107 for row in inside), "Missing tick ring")
    ticks, samples = [], []
    for i, current in enumerate(inside):
        n = len(ticks)
        if i:
            ticks.extend(t for t, old in zip(current[7:], inside[i-1][7:]) if t > 0 and t != old)
        samples.append([current[0] - start, *current[1:7], len(ticks) - n])
    phases = {k: v - times["spawn"] for k, v in dict(times, measure_start=start, measure_end=end).items()}
    return dict(phase_ns=phases, samples=samples, ticks_ns=ticks,
                metrics=summarize(phases, samples, ticks, None))


def check_windows(row):
    check_runtime(row, row["jdk"], row["mode"])
    require(row["mode"] in MODES and row["serial"] is (row["mode"] != "stock")
            and row["tlab"] is (row["mode"] == "stock") and row["collector"]
            and row["heap_bytes"] == 2**31 and row["cpus"] == 4, "Unexpected VM settings")
    require(len(row["windows"]) == WINDOWS, "Incomplete long run")
    previous, counters = None, None
    for window in row["windows"]:
        phase = window["phase_ns"]
        require(phase["populated"] <= phase["warm_start"] < phase["warm_end"]
                <= phase["measure_start"] < phase["measure_end"] < phase["stopped"], "Invalid timing")
        if previous is not None:
            require(0 < phase["measure_start"] - previous["measure_end"] < 2e9,
                    "Windows overlapped or had a long break")
            for name in ("spawn", "ready", "populated", "warm_start", "warm_end", "stopped"):
                require(phase[name] == previous[name], "Different JVM launch")
        previous = phase
        metrics = summarize(phase, window["samples"], window["ticks_ns"], None)
        require(metrics == window["metrics"], "Window metrics differ from samples")
        if counters:
            require(all(window["samples"][0][k] >= counters[k] for k in (1, 2, 3)),
                    "Process counters restarted")
        counters = window["samples"][-1]
        usage = window["linux"]
        require(usage["seconds"] >= 25 and usage["observations"] >= 26 and usage["thread_ticks"]
                and all(n > 0 for n in usage["thread_ticks"].values()), "Short thread observation")
        cores = usage["process_ticks"] / usage["clock_ticks_per_second"] / usage["seconds"]
        require(round(cores, 4) == usage["cores"] and 0 < cores <= 4.1
                and abs(cores - metrics["cpu_cores"]) <= 0.4, "Process CPU counters disagree")


def run_windows(work, home, jar, probe, args, jdk, version, mode):
    settings(work / "server.properties", version)
    heat = HeatMonitor()
    samples, intervals = [], []
    process = None
    paired = siblings(args.cpus)

    def observe(elapsed):
        heat(elapsed)
        if process is not None:
            samples.append(snapshot(process))

    command = sandbox(home, jar, args.eula, probe, work, mode, args.cpus)
    server = Server(work, command, observe)
    times = dict(spawn=server.before)

    def run_phase(name):
        server.send("function bj:" + name)
        start = server.wait("BJ_" + name.upper() + "_BEGIN", 20)
        end = server.wait("BJ_" + name.upper() + "_PASS", 150)
        server.wait("BJ_END", 15)
        return start, end

    try:
        times["ready"] = server.wait(r"Done \([0-9.]+s\)!", 240)
        deadline = time.monotonic() + 30
        while True:
            server.send("function bj:count")
            times["populated"] = server.wait("BJ_SPAWNED|BJ_BAD_ENTITY_COUNT", 10, loading=True)
            if "BJ_SPAWNED" in server.last[-1]:
                break
            require(time.monotonic() < deadline, "World population did not load")
            time.sleep(0.25)
        times["warm_start"], times["warm_end"] = run_phase("warm")
        process = find_vm(os.getpid(), work, home / "bin/java")
        for n in range(1, WINDOWS + 1):
            before = host_reading(args.cpus)
            other = cpu_times(paired) if paired else None
            start, end = run_phase("measure")
            host = host_delta(before, host_reading(args.cpus))
            host["sibling_busy_pct"] = busy(other, cpu_times(paired)) if paired else None
            usage = combine([s for s in samples if start <= s[0] <= end])
            intervals.append((start, end, usage, host))
            print("Window", n, "of", WINDOWS, jdk, version, mode, usage["cores"], "CPUs", flush=True)
        process = None
        server.send("stop")
        times["stopped"] = server.wait(None, 90)
    finally:
        server.close()
    log = (work / "console.log").read_text(errors="replace")
    counts = dict(BJ_WARM_BEGIN=1, BJ_WARM_PASS=1, BJ_MEASURE_BEGIN=WINDOWS,
                  BJ_MEASURE_PASS=WINDOWS, BJ_END=WINDOWS + 1)
    require(all(log.count(k) == v for k, v in counts.items()) and "Stopping server" in log
            and "BLOODY_JAVA " not in log and "TickProbe failed:" not in log
            and "BJ_BAD_" not in log.split("BJ_WARM_BEGIN")[-1], "Incomplete window or unsafe state")
    with (work / "probe.tsv").open() as source:
        marker, runtime, vendor, gc, tlab, cpus, serial, heap = source.readline().strip().split("\t")
        rows = [list(map(int, line.split("\t"))) for line in source if line[:1].isdigit()]
    require(marker == "VM" and gc and tlab in ("true", "false") and serial in ("true", "false"),
            "Invalid probe header")
    windows = [dict(decode_window(rows, times, a, b), linux=usage, host=host)
               for a, b, usage, host in intervals]
    return dict(java_version=runtime, vendor=vendor, collector=gc, cpus=int(cpus), serial=serial == "true",
                tlab=tlab == "true", heap_bytes=int(heap), sibling_cpus=paired,
                temperatures=heat.samples, windows=windows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eula", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--images", type=Path, default=PROJECT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reserve-gib", type=int, default=5)
    parser.add_argument("--wait", type=int, default=1200)
    parser.add_argument("--cases", nargs="+", choices=list(map(case_key, CASES)),
                        default=[case_key(c) for c in CASES if c[0] == 25])
    args = parser.parse_args()
    verify_eula(args.eula)
    data = read(args.work / "results")
    cases = validate(data)
    cfg = data["configuration"]
    args.cpus = cfg["cpus"]
    args.max_busy = cfg["max_busy_pct"]
    args.max_start_c = cfg["max_start_c"]
    require(len(set(args.cpus)) == 4 and set(args.cpus) <= os.sched_getaffinity(0)
            and args.reserve_gib >= 3 and args.wait > 0, "Invalid CPU or disk settings")
    require(set(args.cases) <= set(map(case_key, cases)) and len(args.cases) == len(set(args.cases)),
            "Missing baseline or repeated case")
    require(args.output.resolve() != (args.work / "results").resolve(), "Use a separate output")
    args.output.mkdir(exist_ok=True)
    probe = args.work / "probe.jar"
    identity = dict(configuration=data["trials"][0]["configuration"], probe=digest(probe),
                    sampler=digest(Path(__file__)), observer=digest(HERE / "thread_cpu.py"), scored=False)
    for label in args.cases:
        jdk, version = next(c for c in cases if case_key(c) == label)
        jar = args.work / "servers" / (version + ".jar")
        seed = args.work / "snapshots" / version
        require(digest(jar) == cfg["server_sha256"][version], "Different server")
        for mode in order((jdk, version)):
            vm = "bloody" if mode == "bloody" else "stock"
            home = (args.images if vm == "bloody" else args.work / "stock") / f"jdk-{jdk}"
            require(vm_id(home, jdk, vm == "bloody") == cfg["jvms"][str(jdk)][vm], "Different VM")
            output = args.output / f"{label}-{mode}.json"
            key = dict(**identity, jdk=jdk, minecraft=version, mode=mode)
            if output.exists():
                old = json.loads(output.read_text())
                require(all(old[k] == v for k, v in key.items()), "Different long run")
                check_windows(old)
                continue
            print("Waiting", label, mode, flush=True)
            with tempfile.TemporaryDirectory(dir=args.work) as path:
                work = Path(path)
                shutil.copytree(seed, work, dirs_exist_ok=True)
                require(folder_hash(work) == cfg["snapshots"][version], "Different snapshot")
                preflight = wait_ready(args)
                start = datetime.now(timezone.utc).isoformat(timespec="seconds")
                print("Running", label, mode, start, flush=True)
                result = run_windows(work, home, jar, probe, args, jdk, version, mode)
                row = dict(**key, **preflight, start_utc=start, **result)
                check_windows(row)
                emit(output, row)
                print("PASS", label, mode, flush=True)


if __name__ == "__main__":
    main()
