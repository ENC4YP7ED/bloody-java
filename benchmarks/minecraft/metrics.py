"""Validate and summarize a complete 20 Hz vanilla server trial."""
import math
import re
import statistics

from workload import TICKS


def require(ok, message):
    if not ok:
        raise ValueError(message)


def p95(items):
    return sorted(items)[math.ceil(len(items) * 0.95) - 1]


def measure(run, t, mode, diagnostics=False):
    """The Java and Linux monotonic clocks use CLOCK_MONOTONIC on this platform."""
    lines = (run / "probe.tsv").read_text().splitlines()
    info = lines[0].split("\t")
    require(info[0] == "VM" and len(info) == 8, "VM probe did not initialize")
    _, runtime, vendor, gc, tlab, cpus, serial, heap = info
    require(int(cpus) == 4 and int(heap) == 2**31, "Mismatched CPU count or heap")
    if mode in ("serial", "bloody"):
        require(tlab == "false" and serial == "true", "Expected Serial GC without TLABs")
    else:
        require(tlab == "true", "Unexpected TLAB configuration for stock VM")
    logs = (run / "console.log").read_text(errors="replace")
    for marker in ["BJ_WARM_BEGIN", "BJ_WARM_PASS", "BJ_MEASURE_BEGIN", "BJ_MEASURE_PASS"]:
        require(logs.count(marker) == 1, f"Missing or repeated {marker}")
    require(logs.count("BJ_END") == (3 if "sprint_start" in t else 2) and "BJ_BAD_" not in logs.split("BJ_WARM_BEGIN", 1)[1],
            "Workload was incomplete")
    require("TickProbe failed:" not in logs and "Stopping server" in logs, "Unclean shutdown")
    blood = re.findall(r"^BLOODY_JAVA .*?concurrent=(\d+)/(\d+)", logs, re.M)
    if diagnostics:
        require(mode == "bloody" and len(blood) == 1 and int(blood[0][0]) > 0,
                "No Blood reservations on a proof run")
    else:
        require("BLOODY_JAVA " not in logs, "Allocation counters enabled on a timed run")
    samples = [[int(v) for v in row.split("\t")] for row in lines if row[:1].isdigit()]
    require(len(samples) > 2, "No samples")
    start, stop = t["measure_start"], t["measure_end"]
    # Do not let warmup, autosaving at shutdown or a partial polling interval
    # become tick samples. The ring contains the last 100 durations in ns.
    active = [s for s in samples if start <= s[0] <= stop]
    require(len(active) >= 70 and active[0][0] - start < 1e9 and stop - active[-1][0] < 1e9,
            "Incomplete clock coverage")
    require(all(len(s) == 107 for s in active), "Expected a 100-entry server tick buffer")
    ticks = []
    counts = [0]
    for prev, cur in zip(active, active[1:]):
        require(0 < cur[0] - prev[0] < 2e9, "Probe stalled during measurement")
        fresh = [value for before, value in zip(prev[7:], cur[7:]) if value != before and value > 0]
        require(len(fresh) < 100, "Overwrote tick ring before next sample")
        ticks.extend(fresh)
        counts.append(len(fresh))
    sprint = None
    if "sprint_start" in t:
        require(logs.count("BJ_SPRINT_PASS") == 1, "Sprint workload failed")
        reports = re.findall(r"Sprint completed with ([0-9.]+) ticks per second, or ([0-9.]+) ms per tick", logs)
        require(len(reports) == 1, "Missing or ambiguous sprint report")
        sprint = list(map(float, reports[0]))
    phases = {k: v - t["spawn"] for k, v in t.items()}
    counters = [[row[0] - start, *row[1:7], n] for row, n in zip(active, counts)]
    return {"java_version": runtime, "vendor": vendor, "collector": gc,
            "tlab": tlab == "true", "serial": serial == "true", "heap_bytes": int(heap),
            "cores": int(cpus), "blood_concurrent": int(blood[0][0]) if blood else 0,
            "blood_bytes": int(blood[0][1]) if blood else 0,
            "metrics": summarize(phases, counters, ticks, sprint),
            "phase_ns": phases, "samples": counters, "ticks_ns": ticks, "sprint": sprint}


def summarize(t, active, ticks, sprint):
    """Recompute every trial metric from the published samples and phase markers."""
    duration = (t["measure_end"] - t["measure_start"]) / 1e9
    require(len(active) >= 70 and 0 <= active[0][0] < 1e9
            and 0 <= t["measure_end"] - t["measure_start"] - active[-1][0] < 1e9,
            "Incomplete clock coverage")
    require(all(len(s) == 8 and 0 <= s[7] < 100 and 0 < s[4] <= s[5] for s in active),
            "Invalid process sample")
    require(all(0 < b[0] - a[0] < 2e9 for a, b in zip(active, active[1:])), "Probe stalled")
    require(all(isinstance(x, int) and x > 0 for x in ticks)
            and sum(s[7] for s in active) == len(ticks), "Invalid tick samples")
    require(0 <= t["spawn"] < t["ready"] <= t["populated"] <= t["measure_start"],
            "Invalid launch timestamps")

    require(TICKS - 25 <= len(ticks) <= TICKS + 3, f"Invalid number of measured ticks: {len(ticks)}")
    require(duration >= TICKS / 20 - 1, "Server ran faster than 20 TPS")
    left, right = active[0], active[-1]
    poll_seconds = (right[0] - left[0]) / 1e9
    require(all(right[i] >= left[i] for i in [1, 2, 3]), "Negative process counter")
    elapsed_ticks = [x / 1e6 for x in ticks]
    metrics = {
        "startup_s": (t["ready"] - t["spawn"]) / 1e9,
        "populated_s": (t["populated"] - t["spawn"]) / 1e9,
        "work_s": duration,
        "tps": TICKS / duration,
        "mean_mspt": statistics.fmean(elapsed_ticks),
        "median_mspt": statistics.median(elapsed_ticks),
        "p95_mspt": p95(elapsed_ticks),
        "over_50ms": sum(x > 50 for x in elapsed_ticks),
        "cpu_s": (right[1] - left[1]) / 1e9,
        "cpu_cores": (right[1] - left[1]) / 1e9 / poll_seconds,
        "poll_s": poll_seconds,
        "gc_count": right[2] - left[2],
        "gc_ms": right[3] - left[3],
        "rss_mib": statistics.median(s[4] for s in active) / 1024,
        "peak_rss_mib": right[5] / 1024,
        "heap_mib": statistics.median(s[6] for s in active) / 2**20,
        "sample_ticks": len(ticks),
    }
    require(("sprint_start" in t) == (sprint is not None), "Inconsistent sprint markers")
    if sprint is not None:
        metrics["sprint_tps"], metrics["sprint_mspt"] = sprint
        metrics["sprint_s"] = (t["sprint_end"] - t["sprint_start"]) / 1e9
        require(metrics["sprint_s"] > 0 and metrics["sprint_tps"] > 0, "Invalid sprint timing")
    require(metrics["rss_mib"] > 0 and metrics["cpu_cores"] > 0, "Missing OS metrics")
    return {k: round(v, 6) for k, v in metrics.items()}
