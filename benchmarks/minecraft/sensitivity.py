#!/usr/bin/env python3
"""Recompute paired medians with one complete block removed at a time."""
import argparse
import json
from pathlib import Path
from statistics import median

from analysis import group, read, validate, NAMES
from metrics import require
from report import pct, table
from run import MODES


def bounds(changes):
    require(len(changes) == 6, "Expected six paired changes")
    medians = [median(changes[:i] + changes[i + 1:]) for i in range(6)]
    return min(medians), max(medians)


def load_table(data, cases, host):
    require(host["primary_cpus"] == data["configuration"]["cpus"], "Different CPU set")
    loads = {(j, mc): {m: [] for m in MODES} for j, mc in cases}
    for row, obs in zip(data["trials"], host["trials"], strict=True):
        require(host["configuration"] == row["configuration"]
                and all(row[k] == obs[k] for k in ("sequence", "start_utc")),
                "Unmatched host observation")
        busy = obs["sibling_busy_pct"]
        require(0 <= busy <= 100, "Invalid sibling load")
        loads[row["jdk"], row["minecraft"]][row["mode"]].append(busy)
    rows = []
    for case, modes in loads.items():
        require(all(len(load) == 6 for load in modes.values()), "Missing host data")
        rows.append([*case, *(f"{median(modes[m]):.1f}%" for m in MODES)])
    return table(["Java", "Server", *(NAMES[m] for m in MODES)], rows)


def thermal_table(data, groups, host):
    """Drop a whole matched block if any of its launches overlaps a counter change."""
    excluded = {}
    for row, obs in zip(data["trials"], host["trials"], strict=True):
        for event in obs["event_windows"]:
            for phase in event["possible_scored_phases"]:
                require(phase in ("measure", "sprint"), "Unknown thermal event phase")
                key = (row["jdk"], row["minecraft"], phase)
                excluded.setdefault(key, set()).add(row["block"])
    rows = []
    for case in groups:
        for metric, phase, label in (("mean_mspt", "measure", "Tick time"),
                                     ("rss_mib", "measure", "RSS"),
                                     ("sprint_tps", "sprint", "Sprint")):
            removed = excluded.get((case["jdk"], case["minecraft"], phase))
            if not removed:
                continue
            result = [case["jdk"], case["minecraft"], ", ".join(map(str, sorted(removed))), label]
            for name in ("stock", "serial"):
                p = case["paired"][name][metric]
                rest = [v for i, v in enumerate(p["changes"], 1) if i not in removed]
                result.extend([pct(p["median"]), pct(median(rest)) if rest else "—"])
            rows.append(result)
    if not rows:
        return "No phase overlapped a recorded thermal counter increase."
    return table(["Java", "Server", "Omit", "Metric", "Stock, all", "Stock, kept",
                  "Matched, all", "Matched, kept"], rows, left=4)


def render(data, cases, host=None):
    groups = group(data, cases)
    text = ["""# How much does one round matter?

Each round pairs Bloody Java with both controls. **All six** is the median of the six paired percentage changes used in the main report. **Five at a time** shows the lowest and highest medians after leaving out each round in turn. **Direction holds** means the five-round results are either all positive or all negative before rounding.

Lower tick times and resident memory are better. Higher sprint throughput is better. These ranges describe sensitivity to individual rounds. They are not confidence intervals. Small differences can still reflect noise, and the same systematic bias could affect every round. All trials remain in the main results."""]
    for key, title in [("mean_mspt", "Average tick time"), ("rss_mib", "Resident memory"),
                       ("sprint_tps", "Uncapped sprint throughput")]:
        rows = []
        for case in groups:
            for name, metrics in case["paired"].items():
                if key not in metrics:
                    continue
                p = metrics[key]
                low, high = bounds(p["changes"])
                rows.append([case["jdk"], case["minecraft"], NAMES[name], pct(p["median"]),
                             f"{pct(low)} to {pct(high)}", "Yes" if low > 0 or high < 0 else "No"])
        if rows:
            text.extend(["## " + title, table(["Java", "Server", "Control", "All six",
                                               "Five at a time", "Direction holds"], rows, left=3)])
    if host is not None:
        text.extend(["## Activity on sibling CPU threads",
                     "These are medians of the busy percentages on the other hardware threads of the four physical cores during measured ticks. Other work can compete for resources. No score was adjusted or excluded according to this measurement.",
                     load_table(data, cases, host)])
        if all("event_windows" in obs for obs in host["trials"]):
            text.extend(["## Possible thermal throttling",
                         "For this check only, omit all three runs in a round if a thermal counter increase could overlap any one of them. The normal and sprint phases are checked separately. Only affected pairings and metrics are shown. Each column gives the paired median change for Bloody Java against the named control. Counter timing alone cannot establish that the JVM was throttled.",
                         thermal_table(data, groups, host)])
    return "\n\n".join(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", type=Path)
    parser.add_argument("--checks", type=Path)
    parser.add_argument("--host", type=Path, help="Optional host.json with aligned observations")
    args = parser.parse_args()
    data = read(args.samples)
    cases = validate(data, args.checks)
    host = json.loads(args.host.read_text()) if args.host else None
    print(render(data, cases, host))
