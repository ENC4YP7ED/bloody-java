#!/usr/bin/env python3
"""Verify and summarize the optional consecutive-window diagnostic."""
import argparse
import csv
import io
import json
from pathlib import Path
from statistics import median
import tempfile

from analysis import NAMES, read, report_metrics, validate
from long_run import WINDOWS, check_windows, order
from metrics import require
from report import table
from run import CASES, HERE, MODES, digest


def load_runs(path):
    if path.is_file():
        return json.loads(path.read_text())
    return sorted((json.loads(p.read_bytes()) for p in path.glob("jdk-*.json")), key=lambda r: r["start_utc"])


def check_runs(data, rows):
    cfg = data["configuration"]
    sampler, observer = digest(HERE / "long_run.py"), digest(HERE / "thread_cpu.py")
    key = data["trials"][0]["configuration"]
    previous = data["trials"][-1]["start_utc"]
    seen = {}
    require(rows and len({row["probe"] for row in rows}) == 1, "Missing or inconsistent probe")
    for row in rows:
        case = (row["jdk"], row["minecraft"])
        require(case in CASES and row["configuration"] == key and row["sampler"] == sampler
                and row["observer"] == observer and row["scored"] is False, "Mismatched long run")
        require(previous < row["start_utc"], "Unordered or reused process")
        previous = row["start_utc"]
        require(0 <= row["preflight_busy_pct"] <= cfg["max_busy_pct"]
                and (row["preflight_c"] is None or row["preflight_c"] <= cfg["max_start_c"]),
                "Long run exceeded preflight limits")
        require(set(row["sibling_cpus"]).isdisjoint(cfg["cpus"]), "Sibling list includes primary CPU")
        check_windows(row)
        for sample in row["windows"]:
            host = sample["host"]
            require(0 <= host["busy_pct"] <= 100 and (0 <= host["sibling_busy_pct"] <= 100
                    if row["sibling_cpus"] else host["sibling_busy_pct"] is None), "Invalid host load")
            events = host["core_events"]
            require(events is None or (len(events) == 4 and all(k >= 0 for k in events)),
                    "Invalid core counters")
        seen.setdefault(case, []).append(row["mode"])
    require(all(tuple(modes) == order(case) for case, modes in seen.items()), "Missing or mixed modes")
    return [c for c in CASES if c in seen]


def tail_metrics(window):
    """Keep only whole polling intervals in the last ten seconds of this window."""
    phase = window["phase_ns"]
    cutoff = phase["measure_end"] - phase["measure_start"] - 10_000_000_000
    polls = window["samples"]
    start = next(i for i, p in enumerate(polls) if p[0] >= cutoff)
    first, last = polls[start], polls[-1]
    dt = last[0] - first[0]
    # Each poll's count belongs to the interval *ending* at that poll.
    skip = sum(p[-1] for p in polls[:start+1])
    ticks = window["ticks_ns"][skip:]
    require(7e9 <= dt <= 10e9 and ticks, "Incomplete final interval")
    return dict(last_10s_cpu=round((last[1] - first[1]) / dt, 4), last_10s_ticks=len(ticks),
                last_10s_mspt=round(sum(ticks) / len(ticks) / 1e6, 6), last_10s_coverage_s=dt / 1e9)


def flat_csv(rows):
    output = io.StringIO()
    writer = None
    for row in rows:
        common = {k: row[k] for k in ("jdk", "minecraft", "mode", "start_utc")}
        for n, window in enumerate(row["windows"], 1):
            usage, host = window["linux"], window["host"]
            counts = host["core_events"]
            top = max(usage["thread_ticks"], key=usage["thread_ticks"].get)
            record = dict(**common, window=n, since_warmup_s=round(
                (window["phase_ns"]["measure_start"] - window["phase_ns"]["warm_end"]) / 1e9, 3),
                linux_cores=usage["cores"], leading_thread=top,
                thread_share_pct=round(100 * usage["thread_ticks"][top] / usage["process_ticks"], 2),
                busy_pct=host["busy_pct"], sibling_busy_pct=host["sibling_busy_pct"],
                core_events=None if counts is None else sum(counts), **tail_metrics(window), **report_metrics(window))
            if writer is None:
                writer = csv.DictWriter(output, list(record), lineterminator="\n")
                writer.writeheader()
            writer.writerow(record)
    return output.getvalue()


def visual(rows):
    records = []
    for row in rows:
        record = {k: row[k] for k in ("jdk", "minecraft", "mode")}
        record["tail"] = tail_metrics(row["windows"][-1])
        record["windows"] = [
            dict(mean_mspt=w["metrics"]["mean_mspt"], p95_mspt=w["metrics"]["p95_mspt"],
                 rss_mib=w["metrics"]["rss_mib"], cores=w["linux"]["cores"], **w["host"])
            for w in row["windows"]
        ]
        records.append(record)
    return {"runs": records, "csv": flat_csv(rows)}


def long_markdown(rows, cases):
    scores, load, tails, siblings = [], [], [], []
    durations = over = 0
    for jdk, server in cases:
        for mode in MODES:
            row, = [r for r in rows if (r["jdk"], r["minecraft"], r["mode"]) == (jdk, server, mode)]
            windows = row["windows"]
            series = [w["metrics"] for w in windows]
            durations += sum(m["sample_ticks"] for m in series)
            over += sum(m["over_50ms"] for m in series)
            first = series[0]
            late = {k: median(m[k] for m in series[-3:]) for k in ("mean_mspt", "p95_mspt", "rss_mib")}
            name = [jdk, server, NAMES[mode]]
            scores.append([*name, f'{first["mean_mspt"]:.2f}', f'{late["mean_mspt"]:.2f}',
                           f'{late["p95_mspt"]:.2f}', f'{first["rss_mib"]:.0f}', f'{late["rss_mib"]:.0f}'])
            load.append([*name, *(f'{w["linux"]["cores"]:.2f}' for w in windows)])
            siblings.append([*name, *[f'{w["host"]["sibling_busy_pct"]:.1f}%'
                             if w["host"]["sibling_busy_pct"] is not None else "—" for w in windows]])
            tail = tail_metrics(windows[-1])
            tails.append([*name, f'{tail["last_10s_cpu"]:.2f}', f'{tail["last_10s_mspt"]:.2f}',
                          tail["last_10s_ticks"], f'{tail["last_10s_coverage_s"]:.2f}'])
    timing = table(["Java", "Server", "VM", "First ms", "Late ms", "Late p95 ms", "First MiB", "Late MiB"],
                   scores, left=3)
    cpu = table(["Java", "Server", "VM", *[str(n) for n in range(1, WINDOWS + 1)]], load, left=3)
    sharing = table(["Java", "Server", "VM", *[str(n) for n in range(1, WINDOWS + 1)]], siblings, left=3)
    last = table(["Java", "Server", "VM", "CPUs", "Mean ms", "Ticks", "Coverage s"], tails, left=3)
    return f"""# Three minutes in one server process

This follow-up checks whether work shortly after startup persists. The [main comparison](../minecraft/) uses fresh processes. Here each combination runs **once** for six consecutive windows of 600 ticks after a single 200-tick warmup. Each window must pass the same scoreboard checks. The process, world and heap stay live between windows. No uncapped sprint runs here.

The {len(rows)} launches produced {len(rows) * WINDOWS} windows and {durations:,} sampled tick durations, with {over:,} samples above 50 ms. The windows are correlated observations of one process. They do not enter the six-round benchmark. The [CSV](windows.csv) contains each window, CPU load and the highest-usage thread group. The [raw observations](samples.json) include tick durations, process and thread counters, and thermal readings.

## Tick time and resident memory

First is the first 30-second window. Late is the median across windows four to six, about 90 to 180 seconds after warmup. Tick time is the mean in each window and p95 is its 95th percentile. Memory is process RSS. Matched is the same Temurin executable with Serial GC enabled and thread-local allocation buffers disabled.

{timing}

## Average logical CPUs used in each window

{cpu}

## Host activity in each window

These are busy percentages for the sibling hardware threads on the physical cores used by the server. Other activity can change tick times even when the JVM uses little CPU. Compare the load before interpreting a change in timing. A dash means there were no sibling threads to measure.

{sharing}

## Final ten seconds

A 30-second average can hide a load change near the end. This shorter view uses only complete polling intervals within the last ten seconds of window six. It uses the JVM process CPU counter and individual tick samples between those polls. These are brief observations. A low value alone cannot establish that startup work is finished.

{last}

## Measurement details

The [runner](../../../benchmarks/minecraft/long_run.py) uses the same server archives, restored snapshots, JVMs, probe, heap limits and affinity as the main study. It rotates launch order across pairings. Linux process CPU time divided by wall time gives the values above. Each window also records process CPU time from the JVM over a slightly longer polling interval. The results must agree within 0.4 logical CPUs.

Linux thread names can be truncated and identical names are grouped. Host CPU utilization includes other processes. Core events count increases in the throttle counters for the four selected cores bracketing the workload, when available. They cannot identify which task was affected. See the [five-configuration diagnostic](../thread-cpu.md) for a separate check on the role of the JVM options.
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Long-run directory or samples.json")
    parser.add_argument("--baseline", type=Path, required=True, help="Scored directory or samples.json")
    parser.add_argument("--checks", type=Path)
    parser.add_argument("--output", type=Path, help="Publish results to a new directory")
    args = parser.parse_args()
    data = read(args.baseline)
    original = validate(data, args.checks)
    rows = load_runs(args.input)
    cases = check_runs(data, rows)
    require(set(cases) <= set(original), "Long runs without scored controls")
    report = long_markdown(rows, cases)
    if not args.output:
        print(report, end="")
        return
    require(not args.output.exists(), "Use a fresh output directory")
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        out = Path(tmp) / "long"
        out.mkdir()
        (out / "README.md").write_text(report)
        (out / "windows.csv").write_text(flat_csv(rows))
        (out / "samples.json").write_text(json.dumps(rows, sort_keys=True, separators=(",", ":")) + "\n")
        out.rename(args.output)
    print(len(rows), "long runs verified")


if __name__ == "__main__":
    main()
