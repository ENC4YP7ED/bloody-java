# Comparing vanilla Minecraft servers on three JVM configurations

This Linux x86-64 harness measures the time the server spends doing work, including ticks that exceed the 50 ms budget. It also measures process memory and CPU time. A server keeping up with the normal 20 TPS cap can still have very different tick times on two JVMs.

| Vanilla server | JDKs | Purpose |
| --- | --- | --- |
| 1.16.5 | 8, 11, 16, 21, 25 | One server binary and one restored world across all five JDKs |
| 1.17.1 | 16 | A second workload for Java 16 |
| 1.21.11 | 21 | A modern workload with an additional uncapped sprint |
| 26.4.1 | 25 | A modern workload with an additional uncapped sprint |

Each case uses the same server archive, snapshot, processor affinity and JVM probe across three modes.

- **Temurin** uses a pinned Eclipse Temurin build with its normal collector and allocation settings.
- **Matched** uses that exact executable with `-XX:+UseSerialGC -XX:-UseTLAB`.
- **Bloody Java** uses the corresponding OpenJDK release rebuilt with Blood 0.0.30. It requires Serial GC with TLABs off.

The matched control helps separate the cost of the settings from other JVM differences. Comparing a distribution to a custom build still includes differences in compilers and build configuration. This test cannot attribute the entire gap to a particular Blood function.

## Verify the published comparison

From the root of the 0.2.0 checkout or unpacked kit, run this with Python 3.12 or later. No network access, Minecraft files or Java installation are needed.

```bash
python3 benchmarks/minecraft/check_release.py
```

The verifier recomputes the [trial metrics and reports](../../verification/blood-0.0.30/minecraft/), checks the source, stock and custom VM identities against the included records, and matches each host observation to a launch. It checks the interrupted plan, separate repeats and thread diagnostics independently. It can also compare the recorded VM identities to a new five-JDK report with `--checks path/to/checks.json`. This checks the internal consistency of the records. Use the release checksums to verify the downloads.

## Reproduce

Use the repository root or the root of the unpacked runtime kit. The harness requires Linux with unprivileged bubblewrap namespaces, taskset, curl, a readable CPU topology in sysfs, Python 3.12+ and all five Bloody Java images. Supply a path to an existing accepted [Minecraft EULA](https://www.minecraft.net/en-us/eula) file. The harness mounts it read-only. It has no option to accept the terms. No Minecraft binary, game save, account or EULA file is included.

Choose an empty workspace on a volume with at least 8 GiB available, plus space for the Bloody Java images. Use four available physical cores, ideally without activity on their sibling threads. The commands below use logical CPU IDs 2, 3, 4 and 5. Check the mapping with `lscpu -e=CPU,CORE,SOCKET` and adjust the IDs as needed.

```bash
export EULA=/path/to/accepted/eula.txt
export WORK=/path/to/new/benchmark-work
python3 benchmarks/minecraft/test_benchmark.py
python3 benchmarks/minecraft/fetch.py --work "$WORK" --eula "$EULA"
python3 benchmarks/minecraft/run.py --work "$WORK" --images "$PWD/dist" \
  --eula "$EULA" --cpus 2 3 4 5
python3 benchmarks/minecraft/report.py "$WORK/results" --output "$WORK/report"
```

[fetch.py](fetch.py) downloads the original dedicated servers from Mojang using [the server pins](servers.json) and the Temurin archives from [toolchains.lock](../../toolchains.lock). It verifies sizes and SHA-256 digests before use. The servers run one at a time in a private network namespace on loopback. There is no network path for logins. The game directory is temporary and each JDK, server archive, probe and EULA is mounted read-only. The launcher clears the child environment before setting the benchmark options.

The full plan runs eight separate allocator proofs and 144 timed launches. Allow several hours. Use `--prepare-only` to stop after the four snapshots or `--proof-only` to stop after the eight allocator checks. For just one comparison, add e.g. `--cases jdk-25-mc-26.4.1` to the run command in a fresh workspace. Repeat the same command after an interruption. Completed records are created once. The runner refuses to mix results when the plan, world, harness, server, host configuration or VM identities change. An aborted trial leaves a diagnostic log and probe file in the workspace when available.

The output directory contains a Markdown report, a standalone `benchmark.html`, a CSV with one row per timed run and a compact `samples.json` containing raw samples, launch order, machine details, checksums and the separate proofs. To recheck the published data without launching a server, pass `samples.json` to [report.py](report.py). Use `--checks /path/to/checks.json` to verify every measured Bloody VM against a five-image `./check --report` run. The report generator validates the plan and recomputes the per-run metrics. It refuses to summarize a partial plan. Retain the report and remove the private workspace when finished with the snapshots and downloads.

To see whether a single round changes a comparison, run the following from the repository root. The optional host file adds a table of CPU activity on sibling threads during measured ticks. Omit that option for a new run without a separate host observer.

```bash
evidence=verification/blood-0.0.30
python3 benchmarks/minecraft/sensitivity.py "$evidence/minecraft/samples.json" \
  --checks "$evidence/checks.json" --host "$evidence/host.json"
```

The analysis recomputes the paired median six times, each time removing a different round. A range that crosses zero means one round can change the direction of the result. The main scores always use all six rounds.

## Workload and timing

Every run starts a fresh JVM with `-Xms1G -Xmx2G -XX:ActiveProcessorCount=4` on the same CPUs. The game uses a fixed-seed flat world, peaceful difficulty, view and simulation distances of six, and four force-loaded chunks. The first launch for each server version creates the snapshot with the lowest selected compatible Temurin major for that version. Each trial copies and hashes the snapshot before launching. Worlds may differ between independent preparations, for example in entity UUIDs. Within one experiment the initial files for a server version are identical.

1. Wait for the console's Done marker. Separately, poll the world for exactly 128 saved armor stands before starting the workload. On newer servers the entities can finish loading after Done.
2. Run 200 warmup ticks, then 600 measured ticks. Vanilla data-pack functions alternate 1,024 blocks between dirt and stone and rotate the 128 stands each tick. Server-side scoreboards require exactly 614,400 changed blocks and 76,800 visits to tagged entities in the measured phase. Any mismatch fails the run.
3. On 1.21.11 and 26.4.1 only, repeat the work with a 2,000-tick [sprint](https://feedback.minecraft.net/hc/en-us/articles/21968446892173-Minecraft-Java-Edition-1-20-3). Require both the workload pass marker and the server's own sprint report. Then stop cleanly.
4. Repeat all three modes in six blocks, once per permutation. Case order is shuffled in each block using the recorded seed. Each JVM appears in every position twice. The allocator proofs run before all scored runs. The proof JVM enables `BLOODY_JAVA_STATS=1` and must report successful concurrent reservations. Enabling these counters adds atomic updates, so the timed runs require them to be off.

By default, the runner waits until the selected CPUs average at most 20% busy over two seconds and the package temperature, if available, is at most 76 °C. High heat during a run aborts that attempt. Trials are never paused to cool. Preflight utilization, whole-run CPU utilization on the selected cores and temperature readings are retained. The host can still have background work.

## Raw measurements

[TickProbe.java](TickProbe.java) is the same Java 8 agent in every JVM. It runs in-process, uses platform management interfaces and makes no bytecode changes. No remote management port is opened. Every 250 ms it reads the vanilla [server JMX](https://www.minecraft.net/en-us/article/nether-update-java) `tickTimes` ring, JVM collection counters, process CPU time, heap usage and Linux RSS.

- **Tick time** uses changed slots from the 100-entry ring between consecutive polls wholly inside the measured interval. The output lists durations in nanoseconds within each batch, in slot order. Equal durations in a reused slot can be missed. Edge intervals, warmup and sprint ticks are excluded. Fewer than 575 or more than 603 observed durations, gaps of two seconds or more, and ring overwrites fail the trial. A separate scoreboard checks all 600 ticks. The p95 is the nearest-rank 95th percentile.
- **Process counters** use the first and last included polls. Sample columns are nanoseconds since the measurement marker, process CPU nanoseconds, cumulative collection count and milliseconds, RSS and high-water RSS in KiB, heap bytes used, and the number of fresh tick durations. The high-water mark includes startup. GC milliseconds sum changes in collector times and can include overlapping activity.
- **Timing** uses Linux monotonic time and the JVM's nanosecond clock on this platform. Phase offsets are relative to process launch. The normal TPS estimate uses console markers and can slightly exceed 20 due to marker timing. The uncapped result comes from the game itself.
- **Comparisons** use medians of six run-level metrics. Paired changes use the median of the six within-block percentage changes. The min–max range and direction count show variation across blocks. No inference about statistical significance is made.

The raw field `peak_rss_mib` records the last Linux `VmHWM` reading, including startup. The CSV names it `last_hwm_mib` to distinguish it from `max_sampled_rss_mib`, the maximum of the measured `VmRSS` samples. The final high-water reading was sometimes slightly lower than a previous RSS sample on this host. The main comparison uses median RSS.

This is a fixed, zero-player workload on a real dedicated server. It does not measure multiplayer capacity, network latency, mod or plugin behavior, first-time world generation or long-uptime stability.

## Optional CPU diagnostic

After the full comparison, [thread_cpu.py](thread_cpu.py) can help identify which threads account for a difference in CPU time. It launches Minecraft 1.16.5 and 26.4.1 on Java 25 with the same snapshots and CPU limits. Each version runs once on each of four Temurin configurations (G1 or Serial GC, with or without TLABs) and once on Bloody Java. These ten extra launches have a fixed order. They are exploratory and excluded from the scored results.

```bash
python3 benchmarks/minecraft/thread_cpu.py --work "$WORK" --images "$PWD/dist" \
  --eula "$EULA" --output "$WORK/thread-cpu"
```

The observer follows only its own child processes and matches both the JVM executable and the game directory. At roughly one-second intervals within the measured phase, it reads the Linux user and system CPU time counters for the process and each live thread. Divide the change in ticks by the system clock ticks per second and the elapsed seconds to obtain the average number of logical CPUs used. The Java probe checks the process total over a slightly longer window. An absolute disagreement above 0.4 CPUs fails the diagnostic.

Thread totals use differences between adjacent observations of the same thread ID and start time. Names can be truncated and identical names are combined. Short-lived threads and the time just before a thread exits can be missed. Scheduling, compilation and the small difference between sampling windows can all affect these figures. Each completed launch writes one JSON file. Rerunning the same command after an interruption keeps completed diagnostics.

## Consecutive windows in one process

The [longer diagnostic](long_run.py) repeats the 600-tick task six times in a single JVM for each pairing and mode. It uses the same worlds, JVM options and probe as the main study. It warms up once for 200 ticks and reads per-thread CPU counters throughout the next three minutes. Each window must pass the same scoreboard checks. It omits the final sprint. The launch order varies by pairing. These windows share a JVM and are excluded from the six independent launches per mode above.

Run this after the scored plan. Omitting `--cases` selects the two Java 25 pairings. The following command includes all eight pairings in the release order.

```bash
python3 benchmarks/minecraft/long_run.py --work "$WORK" --images "$PWD/dist" \
  --eula "$EULA" --output "$WORK/long" --cases \
  jdk-25-mc-1.16.5 jdk-25-mc-26.4.1 jdk-8-mc-1.16.5 jdk-11-mc-1.16.5 \
  jdk-16-mc-1.16.5 jdk-21-mc-1.16.5 jdk-16-mc-1.17.1 jdk-21-mc-1.21.11
python3 benchmarks/minecraft/long_report.py "$WORK/long" \
  --baseline "$WORK/results" --output "$WORK/long-summary"
```

The [published measurements](../../verification/blood-0.0.30/long/) include an individual record for each process, the per-window summaries and a table of how process CPU use changed. Linux core throttle counters are read immediately before and after each window. They include any other jobs on those cores. The observer separately reports the load of sibling hardware threads.

To generate one offline dashboard with both experiments, supply the matching long runs for every case in the scored plan. Keep the two CSV files separate. The main export has one row per fresh JVM. The time series export contains one row per window and six rows per long-running JVM.

```bash
python3 benchmarks/minecraft/report.py "$WORK/results" --long "$WORK/long" \
  --output "$WORK/combined"
```
