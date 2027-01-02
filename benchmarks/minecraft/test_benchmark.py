"""End-to-end data checks without needing a Minecraft download."""
import itertools
import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from analysis import compare, check_record, validate, group, report_metrics, trial_csv
from check_release import check_host, check_limits, check_repeats, repeats_needed
from long_run import WINDOWS, check_windows, decode_window, host_delta, order
from long_report import flat_csv, long_markdown, tail_metrics, visual
from metrics import measure
from report import dashboard, markdown
from sensitivity import bounds, render, thermal_table
from thread_cpu import parse_stat, combine, verify_run
from run import CASES, MODES, plan, check_runtime, HeatMonitor, digest, HERE, PROJECT
from server import verify_eula
from workload import SEED, TICKS, STANDS, BLOCKS, WARMUP, SPRINT, write


class ReleaseTests(unittest.TestCase):
    def test_long_run_uses_all_orders_and_counts_events(self):
        self.assertEqual({order(case) for case in CASES}, set(itertools.permutations(MODES)))
        first, last = {3: (100, 40)}, {3: (200, 70)}
        self.assertEqual(host_delta((first, [2]), (last, [3])), dict(busy_pct=70, core_events=[1]))
        self.assertIsNone(host_delta((first, None), (last, None))["core_events"])
        with self.assertRaisesRegex(ValueError, "counter reset"):
            host_delta((first, [2]), (last, [0]))

    def test_thermal_filter_omits_whole_round_once(self):
        trial = dict(jdk=25, minecraft="26.4.1", block=4)
        event = dict(possible_scored_phases=["measure"])
        obs = dict(event_windows=[event])
        values = dict(median=3.5, changes=[1, 2, 3, 4, 5, 6])
        controls = {mode: dict(mean_mspt=values, rss_mib=values) for mode in ("stock", "serial")}
        summary = thermal_table(dict(trials=[trial, trial]), [dict(trial, paired=controls)],
                                dict(trials=[obs, obs]))
        self.assertIn("| 4 | Tick time | +3.5% | +3.0% |", summary)
        self.assertEqual(summary.count("| 4 | RSS |"), 1)
        self.assertNotIn("Sprint", summary)

    def test_repeat_entire_block_with_two_controls(self):
        # JDKs can share the same server and a JDK can cover two servers.
        cases = [(8, "1.16.5"), (25, "1.16.5"), (25, "26.4.1")]
        rows = [dict(block=block, jdk=jdk, minecraft=mc, position=pos, mode=mode,
                     sequence=n, metrics=dict(over_50ms=int(n in (1, 2, 8))))
                for n, (block, jdk, mc, pos, mode) in enumerate(plan(cases, tuple(MODES), SEED), 1)]
        data = {"trials": rows}
        self.assertEqual(repeats_needed(data), [1, 2, 3, 7, 8, 9])
        for selected in ([1, 2, 8], [1, 2, 3, 7, 8, 8]):
            with self.assertRaisesRegex(ValueError, "Wrong comparison"):
                check_repeats(dict(scored=False, repeated_sequences=selected), data)

    def test_preflight_and_thermal_limits(self):
        cfg = dict(max_busy_pct=15, max_start_c=73)
        row = dict(preflight_busy_pct=15, preflight_c=73, temperatures=[[0, 94], [1, 95], [2, 91]])
        check_limits(row, cfg)
        for change in (dict(preflight_busy_pct=15.1), dict(preflight_c=74), dict(temperatures=[]),
                       dict(temperatures=[[0, 98]]), dict(temperatures=[[0, 92], [1, 92], [2, 92]])):
            with self.assertRaises(ValueError):
                check_limits(dict(row, **change), cfg)

    def test_thermal_window_cannot_be_ignored(self):
        event = dict(from_ns=1, to_ns=12, possible_scored_phases=[], package_events=1, selected_core_events=0)
        meta = dict(sequence=1, start_utc="t")
        obs = dict(meta, max_gap_s=1, measured_s=29, package_events=1, selected_core_events=0,
                   event_windows=[event])
        host = dict(primary_cpus=[1], configuration="key", trials=[obs], proofs=[], incomplete_attempts=[])
        row = dict(meta, configuration="key", preflight_c=70, preflight_busy_pct=0, temperatures=[[0, 70]],
                   phase_ns=dict(measure_start=10, measure_end=100))
        data = dict(configuration=dict(cpus=[1], max_busy_pct=15, max_start_c=73), trials=[row], proofs=[])
        with self.assertRaisesRegex(ValueError, "thermal event"):
            check_host(host, data)
        event["possible_scored_phases"] = ["measure"]
        check_host(host, data)
        obs["sequence"] = 2
        with self.assertRaisesRegex(ValueError, "coverage"):
            check_host(host, data)


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_orders(self):
        orders = list(plan(CASES, tuple(MODES), SEED))
        self.assertEqual(len(orders), len(CASES) * 18)
        self.assertEqual(orders, list(plan(CASES, tuple(MODES), SEED)))
        for v, mc in CASES:
            permutations = []
            for block in range(1, 7):
                group = [(p, mode) for b, j, m, p, mode in orders if (j, m, b) == (v, mc, block)]
                self.assertEqual([p for p, _ in group], [1, 2, 3])
                permutations.append(tuple(m for _, m in group))
            self.assertCountEqual(permutations, itertools.permutations(MODES))

    def test_round_sensitivity(self):
        self.assertEqual(bounds([2, 1, 7, 3, 5, 6]), (3, 5))
        self.assertEqual(bounds([-3, -2, -1, 2, 3, 100]), (-1, 2))
        self.assertEqual(bounds([0] * 6), (0, 0))
        with self.assertRaises(ValueError):
            bounds([1] * 5)

    def test_linux_cpu_ticks(self):
        stat = "15 (a) thread) R " + "0 " * 10 + "31 53 " + "0 " * 6 + "9523 0"
        self.assertEqual(parse_stat(stat), ((15, 9523), "a) thread", 84))
        # A thread ID can be reused after a thread exits. Never join these samples.
        a = (0, 100, {(1, 0): ("main", 1), (2, 0): ("old", 20)})
        b = (10**9, 111, {(1, 0): ("main", 4), (2, 5): ("new", 1)})
        c = (2 * 10**9, 125, {(1, 0): ("main", 8), (2, 5): ("new", 10)})
        result = combine([a, b, c])
        self.assertEqual(result["thread_ticks"], {"main": 7, "new": 9})
        self.assertEqual(result["process_ticks"], 25)
        with self.assertRaises(ValueError):
            combine([a, c])

    def test_diagnostic_modes(self):
        log = "BJ_WARM_BEGIN\nBJ_WARM_PASS\nBJ_MEASURE_BEGIN\nBJ_MEASURE_PASS\nStopping server\n"
        (self.root / "console.log").write_text(log)
        times = dict(measure_start=0, measure_end=30 * 10**9)
        probe = self.root / "probe.tsv"
        for mode, tlab, serial in [("stock", "true", "false"), ("serial_tlab", "true", "true"),
                                  ("no_tlab", "false", "false"), ("serial", "false", "true")]:
            gc = "Copy,MarkSweepCompact" if serial == "true" else "G1 Young Generation"
            counters = "".join(f"{i * 250000000}\t{i * 125000000}\t0\n" for i in range(120))
            probe.write_text(f"VM\t25.0.5.1+2-LTS\tEclipse Adoptium\t{gc}\t{tlab}\t4\t{serial}\t2147483648\n"
                             + counters)
            result = verify_run(self.root, mode, "1.16.5", times)
            self.assertEqual(result["tlab"], tlab == "true")
            self.assertEqual(result["probe_cores"], 0.5)
            with self.assertRaises(ValueError):
                verify_run(self.root, "stock" if mode != "stock" else "no_tlab", "1.16.5", times)
            with self.assertRaises(ValueError):
                verify_run(self.root, mode, "26.4.1", times)

    def test_hot_run_cannot_be_scored(self):
        heat = HeatMonitor()
        with patch("run.temperature", side_effect=[None, 92, 82, 92, 93, 92, 98]):
            for i in range(5):
                heat(i * 10**9)
            self.assertEqual(len(heat.samples), 4)
            with self.assertRaises(RuntimeError):
                heat(5 * 10**9)
            with self.assertRaises(RuntimeError):
                HeatMonitor()(0)

    def test_exact_vm(self):
        for major, version, vendor, mode in [
                (8, "1.8.0_514-BloodyJava-b01", "Olivia", "bloody"),
                (8, "1.8.0_514-b01", "Temurin", "stock"),
                (11, "11.0.33.1+1", "Eclipse Adoptium", "serial"),
                (16, "16.0.2+7", "Eclipse Foundation", "stock"),
                (21, "21.0.13.1+2-LTS", "Eclipse Adoptium", "stock"),
                (25, "25.0.5.1+2-BloodyJava", "Olivia", "bloody")]:
            result = dict(java_version=version, vendor=vendor)
            check_runtime(result, major, mode)
            with self.assertRaises(ValueError):
                check_runtime(result, major, "stock" if mode == "bloody" else "bloody")
            with self.assertRaises(ValueError):
                check_runtime(dict(result, java_version=version + "-old"), major, mode)

    def test_existing_eula_required_and_unmodified(self):
        f = self.root / "eula.txt"
        for text in ["#eula=true\neula=false\n", "eula=false", "eula=true?"]:
            f.write_text(text)
            with self.assertRaises(ValueError):
                verify_eula(f)
            self.assertEqual(f.read_text(), text)

    def test_server_packs(self):
        for v in set(mc for _, mc in CASES):
            world = self.root / v
            write(world, v)
            done, = (world / "datapacks").rglob("done.mcfunction")
            self.assertIn("614400", done.read_text())
            self.assertIn("76800", done.read_text())
            self.assertEqual("BJ_SPRINT_PASS" in done.read_text(), v in ("1.21.11", "26.4.1"))
            self.assertFalse((world / "eula.txt").exists())

    def trial(self, stall=False):
        rows = ["VM\t1.8.0_514-b01\tOlivia\tCopy,MarkSweepCompact\tfalse\t4\ttrue\t2147483648"]
        ring = list(range(100))
        for i in range(121):
            for j in range(5):
                ring[(i * 5 + j) % 100] = 1000000 + i * 5 + j
            if stall and 45 < i < 61:
                continue
            rows.append("\t".join(map(str, [10**9 + i * 250000000, i * 10000000,
                                             i // 10, i // 5, 800000, 900000, 1234567, *ring])))
        (self.root / "probe.tsv").write_text("\n".join(rows))
        (self.root / "console.log").write_text(
            "BJ_WARM_BEGIN\nBJ_WARM_PASS\nBJ_END\nBJ_MEASURE_BEGIN\nBJ_MEASURE_PASS\n"
            "BJ_END\nStopping server\nBLOODY_JAVA serial=9/200 concurrent=123/456\n")
        return {"spawn": 0, "ready": 100000000, "populated": 200000000,
                "measure_start": 10**9, "measure_end": 31 * 10**9}

    def test_ring_wrap_and_count(self):
        row = measure(self.root, self.trial(), "bloody", diagnostics=True)
        self.assertEqual(row["metrics"]["sample_ticks"], TICKS)
        self.assertEqual(row["metrics"]["tps"], 20.0)
        self.assertEqual(row["metrics"]["gc_count"], 12)
        self.assertEqual(row["blood_concurrent"], 123)

    def test_long_run_uses_the_same_tick_and_counter_definitions(self):
        times = self.trial()
        scored = measure(self.root, times, "bloody", diagnostics=True)
        polls = [list(map(int, line.split())) for line in (self.root / "probe.tsv").read_text().splitlines()[1:]]
        windows = []
        for i in range(WINDOWS):
            offset = i * 30_050_000_000
            shifted = [[t+offset, cpu+i*1200000000, gc+i*12, ms+i*24, *values]
                       for t, cpu, gc, ms, *values in polls]
            phase = dict(times, warm_start=300000000, warm_end=950000000, stopped=200000000000)
            sample = decode_window(shifted, phase, times["measure_start"] + offset, times["measure_end"] + offset)
            for name in ("ticks_ns", "metrics"):
                self.assertEqual(scored[name], sample[name])
            sample["host"] = dict(busy_pct=30, sibling_busy_pct=10, core_events=[0] * 4)
            sample["linux"] = dict(seconds=28, observations=29, process_ticks=112, clock_ticks_per_second=100,
                                   cores=0.04, thread_ticks={"Server thread": 110})
            windows.append(sample)
        row = dict(mode="stock", jdk=25, java_version="25.0.5.1+2-LTS", vendor="Eclipse Adoptium",
                   cpus=4, serial=False, tlab=True, heap_bytes=2**31, windows=windows, collector="G1")
        check_windows(row)
        runs = [dict(row, mode=m, minecraft="26.4.1", start_utc="fixture") for m in MODES]
        sheets = list(csv.DictReader(flat_csv(runs).splitlines()))
        self.assertEqual(len(sheets), 3 * WINDOWS)
        self.assertEqual(sheets[0]["leading_thread"], "Server thread")
        self.assertEqual(sheets[-1]["core_events"], "0")
        tail = tail_metrics(windows[-1])
        self.assertEqual(tail["last_10s_ticks"], 200)
        self.assertEqual(tail["last_10s_cpu"], 0.04)
        self.assertEqual(tail["last_10s_mspt"], round(sum(scored["ticks_ns"][-200:]) / 2e8, 6))
        self.assertIn("10,800 sampled tick durations", long_markdown(runs, [(25, "26.4.1")]))
        self.assertEqual(len(visual(runs)["runs"][0]["windows"]), WINDOWS)
        self.assertEqual(visual(runs)["csv"], flat_csv(runs))
        with self.assertRaisesRegex(ValueError, "Incomplete long run"):
            check_windows(dict(row, windows=windows[:-1]))
        with self.assertRaisesRegex(ValueError, "overlapped"):
            check_windows(dict(row, windows=[windows[0]] * WINDOWS))
        windows[2]["samples"][0][1] = 0
        with self.assertRaises(ValueError):
            check_windows(row)

    def test_final_high_water_can_be_lower_than_a_sample(self):
        row = dict(samples=[[0, 0, 0, 0, 3072, 3072], [1, 0, 0, 0, 1024, 2560]],
                   metrics=dict(peak_rss_mib=2.5, rss_mib=2))
        self.assertEqual(report_metrics(row), dict(last_hwm_mib=2.5, max_sampled_rss_mib=3, rss_mib=2))
        self.assertEqual(row["metrics"], dict(peak_rss_mib=2.5, rss_mib=2))

    def test_counters_must_be_off_for_timing(self):
        times = self.trial()
        with self.assertRaises(ValueError):
            measure(self.root, times, "bloody")
        f = self.root / "console.log"
        f.write_text(f.read_text().split("BLOODY_JAVA")[0])
        row = measure(self.root, times, "bloody")
        self.assertEqual(row["blood_concurrent"], 0)
        self.assertEqual(sum(r[-1] for r in row["samples"]), len(row["ticks_ns"]))
        with self.assertRaises(ValueError):
            measure(self.root, times, "bloody", diagnostics=True)

    def test_paired_change_is_computed_within_block(self):
        data = []
        for i, t in enumerate([1, 2, 4, 8, 16, 32], 1):
            for mode in MODES:
                # The two group medians are equal, but the median paired ratio
                # is 1.25. Sorting by time instead of block would hide that.
                value = 32 / t if mode == "bloody" else t
                data.append(dict(block=i, jdk=8, minecraft="1.16.5", mode=mode,
                                 metrics=dict(mean_mspt=value, sprint_tps=value)))
        summary = compare(data[::-1])
        self.assertEqual(summary["values"]["stock"]["mean_mspt"], 6)
        self.assertEqual(summary["paired"]["stock"]["mean_mspt"]["median"], 25)
        self.assertEqual(summary["paired"]["serial"]["mean_mspt"]["better"], 3)
        self.assertEqual(summary["paired"]["stock"]["sprint_tps"]["better"], 3)
        with self.assertRaises(ValueError):
            compare(data[1:])

    def test_reject_edited_data_and_wrong_order(self):
        times = self.trial()
        times.update(warm_start=300000000, warm_end=900000000, stopped=32000000000)
        row = measure(self.root, times, "bloody", diagnostics=True)
        row.update(sequence=1, jdk=8, minecraft="1.16.5", configuration="input",
                   block=0, position=0, mode="bloody", java_version="1.8.0_514-BloodyJava-b01")
        job = (0, 8, "1.16.5", 0, "bloody")
        check_record(row, 1, job, "input", True)
        with self.assertRaises(ValueError):
            check_record(row, 2, job, "input", True)
        with self.assertRaises(ValueError):
            check_record(row, 1, job, "changed", True)
        row["ticks_ns"][100] += 8000000
        with self.assertRaises(ValueError):
            check_record(row, 1, job, "input", True)

    def test_complete_comparison_before_reporting(self):
        mc = "1.16.5"
        pin = json.loads((HERE / "servers.json").read_text())[mc]["sha256"]
        names = ["run.py", "TickProbe.java", "servers.json", "metrics.py", "workload.py", "server.py"]
        vm = dict(jvm_sha256="b", manifest="m", commit="c", blood="0.0.30")
        config = dict(cases=["jdk-8-mc-" + mc], stands=STANDS, blocks_per_tick=BLOCKS, ticks=TICKS,
                      warmup=WARMUP, seed=SEED, sprint_ticks=SPRINT, timed_allocation_counters=False,
                      max_heap_mib=2048, initial_heap_mib=1024, mode_flags=MODES, max_start_c=76,
                      max_busy_pct=20, server_sha256={mc: pin}, jvms={"8": dict(stock={"jvm_sha256": "a"}, bloody=vm)},
                      harness={n: digest(HERE / n) for n in names}, cpu="fixture", os="Linux",
                      kernel="test", arch="x86_64", cpus=[2, 3, 4, 5], toolchain_lock=digest(PROJECT / "toolchains.lock"))
        key = hashlib.sha256((json.dumps(config, sort_keys=True, indent=2) + "\n").encode()).hexdigest()
        times = self.trial()
        times.update(warm_start=300000000, warm_end=900000000, stopped=32000000000)
        base = measure(self.root, times, "bloody", diagnostics=True)

        def sample(n, job, proof=False):
            block, major, version, position, mode = job
            bloody = mode == "bloody"
            return dict(base, configuration=key, sequence=n, block=block, position=position,
                        minecraft=version, mode=mode, jdk=major, vendor="Olivia" if bloody else "Temurin",
                        java_version="1.8.0_514-BloodyJava-b01" if bloody else "1.8.0_514-b01",
                        serial=mode != "stock", tlab=mode == "stock", preflight_c=64, preflight_busy_pct=2,
                        start_utc="fixture", temperatures=[], finish_c=70, busy_pct=10,
                        blood_concurrent=123 if proof else 0, blood_bytes=456 if proof else 0)

        cases = [(8, mc)]
        jobs = plan(cases, tuple(MODES), SEED)
        rows = [sample(n, job) for n, job in enumerate(jobs, 1)]
        data = dict(configuration=config, proofs=[sample(1, (0, 8, mc, 0, "bloody"), True)], trials=rows)
        checks = self.root / "checks.json"
        checks.write_text(json.dumps([dict(version=8, libjvm_sha256="b", openjdk_commit="c",
                                           blood_release="0.0.30", manifest_sha256="m")]))
        self.assertEqual(validate(data, checks), cases)
        groups = group(data, cases)
        self.assertNotIn("/*RESULTS*/", dashboard(data, groups))
        summary = markdown(data, groups)
        self.assertIn("18 timed launches", summary)
        self.assertIn("0 exceeded the 50 ms budget", summary)
        # Give each comparison a distinct RSS so repeating the stock table cannot pass.
        memory_rows = [dict(row, metrics=dict(row["metrics"], rss_mib={
            "stock": 768, "serial": 512, "bloody": 384}[row["mode"]])) for row in rows]
        fixture = dict(data, trials=memory_rows)
        matched = markdown(fixture, group(fixture, cases)).split("## Matching the GC", 1)[1]
        self.assertIn("| 8 | 1.16.5 | 512.00 | 384.00 | -25.0% | -25.0% to -25.0% | 6/6 |", matched)
        self.assertNotIn("| 8 | 1.16.5 | 768.00 | 384.00 |", matched)
        self.assertIn('"longest_ns":' + str(max(rows[0]["ticks_ns"])), dashboard(data, groups))
        slow = dict(rows[0], metrics=dict(rows[0]["metrics"], over_50ms=1),
                    ticks_ns=[75_250_000, *rows[0]["ticks_ns"][1:]])
        self.assertIn("| 1 | 75.25 |", markdown(dict(data, trials=[slow, *rows[1:]]), groups))
        self.assertEqual(len(list(csv.DictReader(trial_csv(rows).splitlines()))), 18)
        host = dict(primary_cpus=config["cpus"], configuration=key,
                    trials=[dict(sequence=r["sequence"], start_utc="fixture", sibling_busy_pct=12.5)
                            for r in rows])
        report = render(data, cases, host)
        self.assertIn("0.0% to 0.0% | No", report)
        self.assertNotIn("Uncapped sprint throughput", report)
        self.assertIn("12.5% | 12.5% | 12.5%", report)
        with self.assertRaises(ValueError):
            render(data, cases, dict(host, trials=host["trials"][:-1]))
        for change in (dict(sequence=2), dict(start_utc="later"), dict(sibling_busy_pct=101)):
            observations = [dict(host["trials"][0], **change), *host["trials"][1:]]
            with self.assertRaises(ValueError):
                render(data, cases, dict(host, trials=observations))
        with self.assertRaises(ValueError):
            render(data, cases, dict(host, primary_cpus=[1, 2, 3, 4]))
        for bad in (dict(data, trials=rows[:-1]), dict(data, proofs=[]), dict(data, trials=rows[::-1])):
            with self.assertRaises(ValueError):
                validate(bad, checks)
        checks.write_text(checks.read_text().replace('"b"', '"wrong-vm"'))
        with self.assertRaisesRegex(ValueError, "Unverified JDK"):
            validate(data, checks)

    def test_bad_log_or_configuration(self):
        for filename, line in [("console.log", "BJ_MEASURE_PASS"), ("console.log", "concurrent="),
                               ("probe.tsv", "\tfalse\t4\ttrue\t")]:
            times = self.trial()
            target = self.root / filename
            target.write_text(target.read_text().replace(line, "\ttrue\t4\tfalse\t"))
            with self.assertRaises(ValueError):
                measure(self.root, times, "bloody", diagnostics=True)
        with self.assertRaises(ValueError):
            measure(self.root, self.trial(), "stock")

    def test_partial_and_paused_tick_records(self):
        with self.assertRaises(ValueError):
            measure(self.root, self.trial(stall=True), "bloody", diagnostics=True)
        times = self.trial()
        times["measure_start"] += 8 * 10**9
        with self.assertRaises(ValueError):
            measure(self.root, times, "bloody", diagnostics=True)

    def test_sprint_result_requires_both_evidence_sources(self):
        times = self.trial()
        times.update(sprint_start=32 * 10**9, sprint_end=36 * 10**9)
        with self.assertRaises(ValueError):
            measure(self.root, times, "bloody", diagnostics=True)
        with (self.root / "console.log").open("a") as out:
            out.write("BJ_SPRINT_BEGIN\nBJ_SPRINT_PASS\nBJ_END\n")
        with self.assertRaises(ValueError):
            measure(self.root, times, "bloody", diagnostics=True)
        with (self.root / "console.log").open("a") as out:
            out.write("Sprint completed with 500 ticks per second, or 2.00 ms per tick\n")
        self.assertEqual(measure(self.root, times, "bloody", diagnostics=True)["metrics"]["sprint_tps"], 500)


if __name__ == "__main__":
    unittest.main()
