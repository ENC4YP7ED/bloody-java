#!/usr/bin/env python3
"""Generate a checked Markdown report, flat CSV and optional offline visual comparison."""
import argparse
import json
from pathlib import Path
import tempfile

from analysis import NAMES, read, validate, group, trial_csv
from metrics import require
from run import HERE, MODES


def fmt(x, digits=2):
    return f"{x:,.{digits}f}"


def pct(x):
    return "0.0%" if abs(x) < 0.05 else f"{x:+.1f}%"


def dashboard(data, groups, long_data=None):
    config = data["configuration"]
    compact = {
        "groups": groups, "trials": len(data["trials"]), "proofs": len(data["proofs"]),
        "date": min(r["start_utc"] for r in data["trials"])[:10],
        "samples": sum(len(r["ticks_ns"]) for r in data["trials"]),
        "cpu": config["cpu"], "csv": trial_csv(data["trials"]),
        "rows": [dict(block=r["block"], jdk=r["jdk"], minecraft=r["minecraft"], mode=r["mode"],
                      metrics=r["metrics"], longest_ns=max(r["ticks_ns"]), runtime=NAMES[r["mode"]])
                 for r in data["trials"]],
    }
    if long_data is not None:
        compact["long"] = long_data
    template = (HERE / "dashboard.html").read_text()
    require(template.count("/*RESULTS*/") == 1, "Invalid report template")
    encoded = json.dumps(compact, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    return template.replace("/*RESULTS*/", encoded)


def table(head, rows, left=2):
    lines = [head, ["---"] * left + ["---:"] * (len(head) - left), *rows]
    return "\n".join("| " + " | ".join(map(str, row)) + " |" for row in lines)


def paired(groups, metric, ref):
    rows = []
    for case in groups:
        if metric not in case["values"][ref]:
            continue
        p = case["paired"][ref][metric]
        a = case["values"][ref][metric]
        b = case["values"]["bloody"][metric]
        rows.append([case["jdk"], case["minecraft"], fmt(a), fmt(b), pct(p["median"]),
                     f'{pct(p["min"])} to {pct(p["max"])}', f'{p["better"]}/6'])
    return table(["Java", "Server", NAMES[ref], "Bloody", "Paired change", "Range", "Bloody better"], rows)


def markdown(data, groups):
    config, runs = data["configuration"], data["trials"]
    ranges = [len(t["ticks_ns"]) for t in runs]
    first = min(t["start_utc"] for t in runs)[:10]
    last = max(t["start_utc"] for t in runs)[:10]
    when = first if first == last else f"{first} through {last}"
    cpu = config["cpu"]
    missed = [r for r in runs if r["metrics"]["over_50ms"]]
    misses = sum(r["metrics"]["over_50ms"] for r in missed)
    budget = f"Of {sum(ranges):,} sampled ticks, {misses:,} exceeded the 50 ms budget in {len(missed)} launches."
    if missed:
        budget += "\n\n" + table(
            ["Run", "Java", "Server", "VM", "Ticks over 50 ms", "Max ms", "TPS"],
            [[r["sequence"], r["jdk"], r["minecraft"], NAMES[r["mode"]], r["metrics"]["over_50ms"],
              fmt(max(r["ticks_ns"]) / 1e6), fmt(r["metrics"]["tps"])] for r in missed], 4)
    tables = []
    for title, descriptions in [
        ("Tick latency and startup", [("startup_s", "Ready s", 2), ("populated_s", "Loaded s", 2),
                                      ("tps", "TPS", 2), ("mean_mspt", "Mean ms", 2),
                                      ("median_mspt", "Median ms", 2), ("p95_mspt", "p95 ms", 2),
                                      ("over_50ms", "Over 50 ms", 1)]),
        ("Memory, CPU and collection", [("rss_mib", "RSS MiB", 1),
                                       ("max_sampled_rss_mib", "Max sampled MiB", 1),
                                       ("last_hwm_mib", "Final VmHWM MiB", 1),
                                       ("heap_mib", "Heap MiB", 1), ("cpu_s", "CPU s", 2),
                                       ("gc_count", "GC count", 1), ("gc_ms", "GC ms", 1)])]:
        rows = []
        for g in groups:
            for m in MODES:
                r = g["values"][m]
                rows.append([g["jdk"], g["minecraft"], NAMES[m], *[fmt(r[k], d) for k, _, d in descriptions]])
        tables.append("## " + title + "\n\n" + table(
            ["Java", "Server", "VM"] + [d[1] for d in descriptions], rows, 3))
    sprint = ""
    if any("sprint_tps" in c["values"]["stock"] for c in groups):
        sprint = f"""
## Uncapped throughput

After the 20 Hz sample, supported servers ran the same work for {config["sprint_ticks"]:,} ticks using the built-in sprint command. Numbers are the server's reported ticks per second. Higher is better.

{paired(groups, "sprint_tps", "stock")}

{paired(groups, "sprint_tps", "serial")}
"""
    return f"""# Minecraft server benchmark

Bloody Java 0.2.0 with Blood 0.0.30 · {when} UTC · {len(runs)} timed launches · {len(data["proofs"])} separate allocator checks

[Method and reproduction](../../../benchmarks/minecraft/) · [All timed runs](trials.csv) · [Measurements and VM identities](samples.json)

## Average server tick time in milliseconds

Lower is better. The server targets 20 ticks per second, leaving a 50 ms budget per tick. The two runtime columns show the median of six run means. Each paired change compares Bloody Java to the indicated control within a block, then takes the median of those six percentages. The range gives the lowest and highest paired change. It is descriptive, with no claim of statistical significance.

{paired(groups, "mean_mspt", "stock")}

## Resident memory in MiB

Lower means less resident process memory. Each run contributes its median RSS during the measured window.

{paired(groups, "rss_mib", "stock")}

## Matching the GC and allocation settings

Matched uses the same Temurin executable as the default control, with Serial GC enabled and TLABs disabled. Values below are average milliseconds per tick. This comparison still includes differences in compiled code and build configuration.

{paired(groups, "mean_mspt", "serial")}

With those JVM options held constant, the table below compares median process RSS in MiB. Lower values mean less resident memory.

{paired(groups, "rss_mib", "serial")}
{sprint}
## Individual ticks over budget

{budget}

{tables[0]}

Each cell is the median across six runs. Ready ends at the server's Done message. Loaded ends at the first successful saved entity count. TPS uses the interval between console markers, so small values over 20 reflect marker timing. The last column counts observed ticks above budget per run. Of {config["ticks"]} workload ticks per run, the probe captured {min(ranges)}–{max(ranges)} individual durations and {sum(ranges):,} in total. Partial polling intervals at the edges are excluded.

{tables[1]}

RSS is the median resident memory during measurement. Max sampled is the largest observed RSS within that window. Final VmHWM is Linux's last high-water reading, which includes startup and can fall below an earlier sample. Each column summarizes the six runs by its median. Heap is used Java heap. CPU seconds sum all JVM threads. GC time is the change in the sum of the collector MXBean times, which can include overlapping work. It does not measure individual stop-the-world pauses.

## Test conditions

- {cpu}, {config["os"]} {config["arch"]}, kernel {config["kernel"]}. All runs used the same four logical CPUs ({", ".join(map(str, config["cpus"]))}) and a 1–2 GiB heap. The host was shared.
- Cold JVM starts with restored worlds on a warm filesystem. Each run completed {config["warmup"]} warmup ticks, then {config["ticks"]} timed ticks with {config["stands"]} tagged armor stands and {config["blocks_per_tick"]:,} block changes per tick. No players joined. These results cover this workload and host.
- There were six blocks per pairing with all six possible launch orders. Every scored JVM ran without Blood event counters. A separate counter-enabled run confirmed Blood activity for every pairing. Minecraft and stock JDK binaries are excluded from this repository.
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Results directory or published samples.json")
    parser.add_argument("--checks", type=Path, help="Cross-check each Bloody VM against ./check --report")
    parser.add_argument("--long", type=Path, help="Include the separate six-window diagnostic in the HTML")
    parser.add_argument("--output", type=Path, help="Write all reports to a new directory")
    args = parser.parse_args()
    data = read(args.input)
    cases = validate(data, args.checks)
    groups = group(data, cases)
    long_data = None
    if args.long:
        from long_report import check_runs, load_runs, visual
        rows = load_runs(args.long)
        require(check_runs(data, rows) == cases, "Need long runs for each pairing")
        long_data = visual(rows)
    print(f"Verified {len(data['proofs'])} proofs and {len(data['trials'])} trials")
    if args.output is None:
        print(paired(groups, "mean_mspt", "stock"))
        return
    target = args.output.resolve()
    require(not target.exists(), "Use a new report directory")
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        dest = Path(tmp) / "comparison"
        dest.mkdir()
        (dest / "README.md").write_text(markdown(data, groups))
        (dest / "samples.json").write_text(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n")
        (dest / "trials.csv").write_text(trial_csv(data["trials"]))
        (dest / "benchmark.html").write_text(dashboard(data, groups, long_data))
        dest.rename(target)


if __name__ == "__main__":
    main()
