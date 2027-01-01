"""Read, check and summarize complete Minecraft comparisons."""
import csv
import hashlib
import io
import json
from pathlib import Path
from statistics import median

from metrics import require, summarize
from run import CASES, HERE, MODES, PROJECT, case_key, check_runtime, digest, plan
from workload import SEED, TICKS, PACKS, STANDS, BLOCKS, WARMUP, SPRINT

NAMES = {"stock": "Temurin", "serial": "Matched", "bloody": "Bloody"}
HEADLINE = ["mean_mspt", "p95_mspt", "rss_mib", "startup_s", "cpu_s", "sprint_tps"]


def read(path):
    if path.is_file():
        return json.loads(path.read_text())
    def records(kind):
        files = sorted(path.glob(f"{kind}-*.json"))
        require(all(p.name == f"{kind}-{n:03}.json" for n, p in enumerate(files, 1)),
                f"Missing or unexpected {kind} file")
        return [json.loads(p.read_text()) for p in files]
    return {"configuration": json.loads((path / "configuration.json").read_text()),
            "proofs": records("proof"), "trials": records("trial")}


def check_record(row, seq, job, key, proof):
    block, jdk, mc, position, mode = job
    require(row["configuration"] == key and row["sequence"] == seq
            and (row["block"], row["jdk"], row["minecraft"], row["position"], row["mode"]) == job,
            f"Trial identity mismatch at {seq}")
    check_runtime(row, jdk, mode)
    require(row["cores"] == 4 and row["heap_bytes"] == 2**31 and row["collector"],
            "Unexpected VM sizing or missing collector")
    require(row["tlab"] == (mode == "stock") and row["serial"] == (mode != "stock"),
            "Unexpected TLAB or collector settings")
    require(all((row[k] > 0 if proof else row[k] == 0) for k in ("blood_concurrent", "blood_bytes")),
            "Missing proof or counters enabled in a scored trial")
    require((row["sprint"] is not None) == isinstance(PACKS[mc], list), "Missing or unexpected sprint")
    t = row["phase_ns"]
    require(t["populated"] <= t["warm_start"] < t["warm_end"] <= t["measure_start"]
            < t["measure_end"] < t["stopped"], "Nonmonotonic phase timestamps")
    if row["sprint"] is not None:
        require(t["measure_end"] <= t["sprint_start"] < t["sprint_end"] < t["stopped"],
                "Unexpected sprint timing")
    require(row["metrics"] == summarize(t, row["samples"], row["ticks_ns"], row["sprint"]),
            f"Metrics differ from the samples in run {seq}")


def validate(data, checks=None):
    config = data["configuration"]
    key = hashlib.sha256((json.dumps(config, sort_keys=True, indent=2) + "\n").encode()).hexdigest()
    cases = [case for case in CASES if case_key(case) in config["cases"]]
    require(cases and list(map(case_key, cases)) == config["cases"], "Unexpected case list")
    require((config["stands"], config["blocks_per_tick"], config["ticks"], config["seed"],
             config["warmup"], config["sprint_ticks"]) == (STANDS, BLOCKS, TICKS, SEED, WARMUP, SPRINT),
            "Workload parameters differ")
    require(config["max_heap_mib"] == 2048 and config["initial_heap_mib"] == 1024
            and config["mode_flags"] == MODES and config["timed_allocation_counters"] is False,
            "Unexpected launch options")
    for name in ("run.py", "TickProbe.java", "servers.json", "metrics.py", "workload.py", "server.py"):
        require(config["harness"][name] == digest(HERE / name), "Changed harness: " + name)
    require(config["toolchain_lock"] == digest(PROJECT / "toolchains.lock"), "Toolchain lock changed")
    locks = json.loads((HERE / "servers.json").read_text())
    for jdk, mc in cases:
        require(config["server_sha256"][mc] == locks[mc]["sha256"], "Unexpected server")
        pair = config["jvms"][str(jdk)]
        require(pair["bloody"]["jvm_sha256"] != pair["stock"]["jvm_sha256"]
                and pair["bloody"]["blood"] == "0.0.30", "Unexpected Java pair")
    if checks is not None:
        records = {r["version"]: r for r in json.loads(checks.read_text())}
        require(set(records) == {j for j, _ in cases}, "Check report does not cover the same JDKs")
        for jdk, receipt in records.items():
            ident = config["jvms"][str(jdk)]["bloody"]
            for field, attr in [("jvm_sha256", "libjvm_sha256"), ("commit", "openjdk_commit"),
                                ("manifest", "manifest_sha256"), ("blood", "blood_release")]:
                require(ident[field] == receipt[attr], f"Unverified JDK {jdk} {field}")
    expected = list(plan(cases, tuple(MODES), SEED))
    proofs = [(0, j, m, 0, "bloody") for j, m in cases]
    for label, sequence in [("proofs", proofs), ("trials", expected)]:
        rows = data[label]
        require(len(rows) == len(sequence), f"Need {len(sequence)} {label}, found {len(rows)}")
        for n, (row, job) in enumerate(zip(rows, sequence), 1):
            check_record(row, n, job, key, label == "proofs")
            require(row["preflight_busy_pct"] <= config["max_busy_pct"]
                    and (row["preflight_c"] is None or row["preflight_c"] <= config["max_start_c"]),
                    "Host preflight limit exceeded")
    return cases


def compare(rows):
    """Medians describe a mode. Paired percentage changes use adjacent launches in each block."""
    modes = {k: sorted((r for r in rows if r["mode"] == k), key=lambda r: r["block"]) for k in MODES}
    for group in modes.values():
        require([r["block"] for r in group] == list(range(1, 7)), "Expected six matched blocks")
    metrics = list(rows[0]["metrics"])
    results = {m: {k: median(r["metrics"][k] for r in group) for k in metrics}
               for m, group in modes.items()}
    paired = {"stock": {}, "serial": {}}
    for ref, summary in paired.items():
        for k in HEADLINE:
            if k not in metrics:
                continue
            changes = [100 * (b["metrics"][k] / a["metrics"][k] - 1)
                       for a, b in zip(modes[ref], modes["bloody"])]
            better = sum(x > 0 if k == "sprint_tps" else x < 0 for x in changes)
            summary[k] = {"median": median(changes), "min": min(changes), "max": max(changes),
                          "better": better, "changes": changes}
    return {"jdk": rows[0]["jdk"], "minecraft": rows[0]["minecraft"],
            "values": results, "paired": paired}


def report_metrics(row):
    # The frozen probe stores the final VmHWM as peak_rss_mib. It can be
    # smaller than a previous VmRSS reading. Keep the two quantities distinct.
    metrics = dict(row["metrics"])
    metrics["last_hwm_mib"] = metrics.pop("peak_rss_mib")
    metrics["max_sampled_rss_mib"] = round(max(s[4] for s in row["samples"]) / 1024, 6)
    return metrics


def group(data, cases):
    rows = [dict(r, metrics=report_metrics(r)) for r in data["trials"]]
    return [compare([r for r in rows if (r["jdk"], r["minecraft"]) == case]) for case in cases]


def trial_csv(rows):
    rows = [dict(r, metrics=report_metrics(r)) for r in rows]
    fields = ["sequence", "block", "position", "jdk", "minecraft", "mode", "java_version", "vendor",
              "collector", "tlab", "serial", "start_utc", "preflight_busy_pct", "preflight_c", "busy_pct",
              "finish_c", "configuration"]
    metrics = sorted({k for row in rows for k in row["metrics"]})
    output = io.StringIO()
    writer = csv.DictWriter(output, [*fields, "peak_c", *metrics], lineterminator="\n")
    writer.writeheader()
    for r in rows:
        writer.writerow({**{k: r[k] for k in fields}, **r["metrics"],
                         "peak_c": max((v for _, v in r["temperatures"]), default=None)})
    return output.getvalue()
