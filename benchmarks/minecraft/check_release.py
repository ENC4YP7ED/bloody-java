#!/usr/bin/env python3
"""Reproduce the 0.2.0 report and cross-check its supporting records offline."""
import argparse
import hashlib
import json
from pathlib import Path

from analysis import check_record, group, read, trial_csv, validate
from long_report import check_runs, flat_csv, load_runs, long_markdown, visual
from metrics import require
from report import dashboard, markdown
from run import CASES, HERE, PROJECT, check_runtime, digest
from sensitivity import render
from thread_cpu import VARIANTS


def load(path):
    return json.loads(path.read_bytes())


def same(path, text):
    require(path.read_bytes() == text.encode(), "Different report: " + path.name)


def check_inputs(folder, cfg):
    pins = {k: sha for k, _, sha, _ in (line.split() for line in
            (PROJECT / "toolchains.lock").read_text().splitlines() if line and not line.startswith("#"))}
    build = load(folder / "build.json")
    require(build["compiler_archive_sha256"] == pins["blood"], "Wrong compiler archive")
    for name, sha in build["files"].items():
        path = (PROJECT / name).resolve()
        require(path.is_relative_to(PROJECT) and digest(path) == sha, "Changed build input: " + name)
    stock = load(folder / "stock.json")
    require(stock.keys() == cfg["jvms"].keys(), "Different Temurin matrix")
    for jdk, pair in cfg["jvms"].items():
        require(stock[jdk] == dict(pair["stock"], archive_sha256=pins[jdk]), "Wrong Temurin " + jdk)


def job(row):
    return tuple(row[k] for k in ("block", "jdk", "minecraft", "position", "mode"))


def check_limits(row, cfg):
    require(0 <= row["preflight_busy_pct"] <= cfg["max_busy_pct"]
            and row["preflight_c"] <= cfg["max_start_c"], "Preflight exceeded")
    samples = [v for _, v in row["temperatures"]]
    require(samples and max(samples) < 98 and all(min(samples[i:i+3]) < 92
            for i in range(len(samples) - 2)), "Thermal stop in completed run")


def check_host(host, data):
    cfg = data["configuration"]
    require(host["primary_cpus"] == cfg["cpus"], "Different host CPU set")
    for kind in ("trials", "proofs"):
        for obs, row in zip(host[kind], data[kind], strict=True):
            check_limits(row, cfg)
            require(host["configuration"] == row["configuration"]
                    and all(obs[k] == row[k] for k in ("sequence", "start_utc"))
                    and obs["max_gap_s"] < 2 and obs["measured_s"] >= 25, "Host coverage mismatch")
            for counter in ("package_events", "selected_core_events"):
                require(sum(e[counter] for e in obs["event_windows"]) == obs[counter],
                        "Inconsistent thermal counters")
            times = row["phase_ns"]
            for event in obs["event_windows"]:
                phases = [p for p in ("measure", "sprint") if p + "_start" in times
                          and event["from_ns"] < times[p + "_end"] and event["to_ns"] > times[p + "_start"]]
                require(phases == event["possible_scored_phases"], "Wrong thermal event window")
    for retry in host["incomplete_attempts"]:
        original = data[retry["kind"] + "s"][retry["sequence"] - 1]
        require(all(original[k] == retry[k] for k in ("sequence", "jdk", "minecraft", "mode", "block")),
                "Different job on retry")


def check_interrupted(folder, data):
    old = load(folder / "samples.json")
    cfg = old["configuration"]
    require(cfg["cpus"] != data["configuration"]["cpus"] and cfg == dict(
        data["configuration"], cpus=cfg["cpus"], physical_cores=cfg["physical_cores"]),
        "Earlier experiment differs beyond CPU assignment")
    key = hashlib.sha256((json.dumps(cfg, indent=2, sort_keys=True) + "\n").encode()).hexdigest()
    require(len(old["proofs"]) == len(data["proofs"]) and 0 < len(old["trials"]) < len(data["trials"]),
            "Expected an interrupted plan")
    for kind in ("proofs", "trials"):
        for n, row in enumerate(old[kind], 1):
            check_record(row, n, job(data[kind][n-1]), key, kind == "proofs")
            check_limits(row, cfg)
            require(row["start_utc"] < data["proofs"][0]["start_utc"], "Unrelated early run")
    same(folder / "trials.csv", trial_csv(old["trials"]))
    same(folder / "SHA256SUMS", "".join(f"{digest(folder / name)}  {name}\n"
                                      for name in ("samples.json", "trials.csv", "README.md")))
    print(len(old["trials"]), "interrupted trials checked separately")


def repeats_needed(data):
    # Repeat whole blocks in launch order, including both controls.
    def key(r):
        return r["jdk"], r["minecraft"], r["block"]
    late = {key(r) for r in data["trials"] if r["metrics"]["over_50ms"]}
    return [r["sequence"] for r in data["trials"] if key(r) in late]


def check_repeats(extra, data):
    numbers = repeats_needed(data)
    require(extra["scored"] is False and extra["repeated_sequences"] == numbers,
            "Wrong comparison repeated")
    previous = data["trials"][-1]["start_utc"]
    for n, row in zip(numbers, extra["trials"], strict=True):
        original = data["trials"][n-1]
        check_record(row, n, job(original), original["configuration"], False)
        check_limits(row, data["configuration"])
        require(row["start_utc"] > previous, "Repeat out of order or reused")
        previous = row["start_utc"]
    print(len(numbers), "unscored repeats checked")
    return previous


def check_cpu(rows, data, previous):
    sampler = digest(HERE / "thread_cpu.py")
    key = data["trials"][0]["configuration"]
    expected = [(server, mode) for server in ("1.16.5", "26.4.1") for mode in VARIANTS]
    require(len({r["probe"] for r in rows}) == 1, "Different CPU probes")
    for row, (server, mode) in zip(rows, expected, strict=True):
        flags, serial, tlab = VARIANTS[mode]
        require(row["version"] == server and row["mode"] == mode and row["configuration"] == key
                and row["start_utc"] > previous and row["sampler"] == sampler,
                "Different CPU diagnostic or changed order")
        previous = row["start_utc"]
        check_runtime(row, 25, mode)
        check_limits(row, data["configuration"])
        require(row["flags"] == flags and row["serial"] is serial and row["tlab"] is tlab
                and (serial or "G1" in row["collector"]), "Unexpected CPU diagnostic options")
        require(row["seconds"] >= 25 and row["observations"] >= 26 and row["clock_ticks_per_second"] > 0
                and row["thread_ticks"] and all(n > 0 for n in row["thread_ticks"].values()),
                "Incomplete thread counters")
        cores = row["process_ticks"] / row["clock_ticks_per_second"] / row["seconds"]
        require(0 < cores <= 4.1 and row["cores"] == round(cores, 4)
                and 0 < row["probe_cores"] <= 4.1 and abs(row["cores"] - row["probe_cores"]) <= 0.4,
                "Process CPU times disagree")
    print(len(rows), "thread diagnostics checked")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checks", type=Path, help="Also check VM identities against a fresh ./check report")
    args = parser.parse_args()
    folder = PROJECT / "verification/blood-0.0.30"
    mc = folder / "minecraft"
    data = read(mc / "samples.json")
    cases = validate(data, folder / "checks.json")
    require(cases == CASES, "Incomplete release matrix")
    if args.checks:
        validate(data, args.checks)
    check_inputs(folder, data["configuration"])
    host = load(folder / "host.json")
    check_host(host, data)
    groups = group(data, cases)
    same(mc / "README.md", markdown(data, groups))
    same(mc / "trials.csv", trial_csv(data["trials"]))
    same(folder / "sensitivity.md", render(data, cases, host) + "\n")
    print(len(data["proofs"]), "proofs and", len(data["trials"]), "timed launches checked")
    check_interrupted(folder / "interrupted", data)
    end = check_repeats(load(folder / "repeat.json"), data)
    cpu = load(folder / "thread-cpu.json")
    check_cpu(cpu, data, end)
    extra = folder / "long"
    rows = load_runs(extra / "samples.json")
    require(check_runs(data, rows) == cases and rows[0]["start_utc"] > cpu[-1]["start_utc"],
            "Long runs missing or out of sequence")
    for row in rows:
        check_limits(row, data["configuration"])
        require(row["probe"] == cpu[0]["probe"] and row["sibling_cpus"] == host["sibling_cpus"],
                "Different probe or CPU siblings")
    same(extra / "README.md", long_markdown(rows, cases))
    same(extra / "windows.csv", flat_csv(rows))
    same(mc / "benchmark.html", dashboard(data, groups, visual(rows)))
    print(len(rows), "long runs checked")


if __name__ == "__main__":
    main()
