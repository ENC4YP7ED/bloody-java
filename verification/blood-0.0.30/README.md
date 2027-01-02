# Blood 0.0.30 verification

[Vanilla Minecraft comparison](minecraft/README.md) · [Build inputs](build.json) · [Runtime checks](checks.json) · [Native linkage](linkage.json) · [Heap ranges](ranges.json) · [Upstream programs](upstream.json)

The Linux x86-64 builds use [blood 0.0.30 (#b47e811c, store vintage #0a10e4f8)](https://github.com/anomalyco/blood/releases/tag/v0.0.30). All five OpenJDKs were built from the [pinned revisions](https://github.com/ENC4YP7ED/bloody-java/blob/fafc20093ea815e1dfe54af7ea0142086cb60d7a/versions.lock) with their matching Temurin boot JDKs. The [build source](https://github.com/ENC4YP7ED/bloody-java/tree/fafc20093ea815e1dfe54af7ea0142086cb60d7a) predates the benchmark report, source packaging and default output location changes. The last two builds resumed after cooling below 77 °C, with the same 82 °C pause threshold as the earlier builds. That adjustment affected only the build scheduler. The compiler inputs, patches and native implementation are byte-identical to those in the release checkout.

## Object reservations

Each count measures the change in successful Blood reservations after allocating another 100,000 object-and-array pairs. A small difference from 200,000 can arise during JVM startup. The four modes are interpreter, tiered compilation, C1 and C2. The last column is the highest glibc symbol version observed across the whole JDK.

| Java | Native binaries | Interpreter | Tiered | C1 | C2 | glibc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 103 | 200,000 | 200,000 | 200,000 | 200,000 | 2.38 |
| 11 | 72 | 200,002 | 200,001 | 200,002 | 200,004 | 2.38 |
| 16 | 68 | 200,000 | 200,002 | 200,000 | 200,000 | 2.38 |
| 21 | 70 | 200,000 | 200,002 | 200,000 | 200,000 | 2.42 |
| 25 | 71 | 200,000 | 200,002 | 200,000 | 200,000 | 2.38 |

## Additional checks

- The native test confirmed 32,768 unique concurrent reservations. The linkage audit matched all 384 native binaries against the adapter call sites and recorded the VM and image hashes.
- Each JDK passed cached and direct disk reads, archive checks, recovery after heap, direct buffer and Metaspace exhaustion, and an exact direct-buffer pool increase of 64 MiB. The records retain all three process-wide native allocation comparisons.
- Both compressed and uncompressed object pointers passed on each release with a 6 GiB maximum heap setting. The tests check virtual reservation and expansion with a small live set. They do not fill a 6 GiB heap.
- The demo checksum was 66,649,344 across releases. The suite exercised class sharing on and off, reduced runtimes, JNI critical arrays, unloaded classes and an embedded VM. Ant compiled and ran the application with Blood active in both JVMs.
- Six unchanged upstream reference and buffer programs passed per JDK. These 30 executions cover a selected subset of OpenJDK tests. No full jtreg or TCK run was performed.

## Minecraft

[Results and matched controls](minecraft/) · [Effect of leaving one round out](sensitivity.md) · [Host observations](host.json) · [Long ticks and repeats](repeat.md) · [Thread CPU use](thread-cpu.md) · [Consecutive windows](long/)

The [normal Java identities](stock.json) come from the SHA-256-verified Temurin downloads in [toolchains.lock](../../toolchains.lock). Each custom JVM and manifest in the [raw results](minecraft/samples.json) must match [checks.json](checks.json). One allocator proof per pairing ran separately from the six timed launches per mode. The table shows concurrent reservation counts across the entire proof process, including startup, warmup and shutdown. It is an activity check, with no throughput inference.

| Java | Minecraft | Reservations | Sampled ticks in proof |
| --- | --- | ---: | ---: |
| 8 | 1.16.5 | 560,219,271 | 596 |
| 11 | 1.16.5 | 516,523,507 | 597 |
| 16 | 1.16.5 | 575,947,579 | 592 |
| 21 | 1.16.5 | 598,625,399 | 591 |
| 25 | 1.16.5 | 477,717,506 | 596 |
| 16 | 1.17.1 | 629,190,425 | 597 |
| 21 | 1.21.11 | 157,098,233 | 597 |
| 25 | 26.4.1 | 144,985,683 | 596 |

Recompute the reports and check the VM identities from the repository root with Python 3.12 or later. These checks use only the files in the release. They also check the historical CPU assignment, repeats and thread diagnostics separately.

```bash
python3 benchmarks/minecraft/check_release.py
```

Pass `--checks bloody-java-0.2.0-verification.json` to also compare the independently tested, extracted images from the [0.2.0 release](https://github.com/ENC4YP7ED/bloody-java/releases/tag/v0.2.0).

## Additional server checks

After the main experiment, six repeat launches tested the two blocks with outliers. Ten Java 25 runs compared thread usage on two server versions. A further 24 processes ran six consecutive 600-tick windows each, with one warmup per process. These follow-ups are kept separate from the scores. The [longer measurement](long/) includes early and late tick times, CPU use and the final ten seconds for each configuration.

The 24 longer sessions passed all 144 workload checks, covering 86,400 scheduled ticks. Of 85,623 sampled durations, one exceeded 50 ms. It took 61.84 ms in the first window on Bloody Java 25 with 1.16.5. The maximum recorded package temperature in the completed sessions was 95 °C. The four selected cores showed no increase in their throttle counters across any of the measured windows.

Four attempts in the longer series stopped for heat. All used matched Temurin on 1.16.5. Java 25 stopped at 98 and 93 °C, and Java 8 at 94 and 98 °C. Each completed retry used a fresh process, the same saved world and the same preflight limits as the scored launches.

### What changed after the first 30 seconds

On 1.16.5, each Bloody Java process used more than three logical CPUs during the first window. The [thread measurements](thread-cpu.md) also show high CPU usage on stock Java 25 with TLABs disabled, with either G1 or Serial GC. Most of the CPU time in those short runs went to workers grouped under the name `Worker-Bootstra`.

In the final ten seconds of the three-minute test, Bloody Java 8, 21 and 25 on 1.16.5 used less than 0.1 logical CPUs each. Bloody Java 11 and 16 still used more than three. On Java 25, other work occupied 93.45% of sibling CPU time in the final 30-second window for default Temurin, compared with 19.51% for Bloody Java. The final ten seconds alone are too short to establish steady performance.

On 1.17.1 with Java 16, stock Temurin averaged 1.95 ms per tick in the median of the final three windows, matched Temurin 11.57 ms and Bloody Java 13.23 ms. The two processes with TLABs off were both using more than three logical CPUs in the final ten seconds. The order of those two tick times differs from the short runs, where Bloody Java had a 3.0% paired advantage. That small advantage did not persist in this session.

On Java 25 with 26.4.1, the median of windows four through six was 2.26 ms per tick for default Temurin, 3.43 ms for matched Temurin and 3.69 ms for Bloody Java. The corresponding process RSS values were 1,070, 717 and 708 MiB. These three windows share a JVM within each mode. They are a check on the early results and do not enter the six-run summaries.

## Host activity

The [host readings](host.json) cover all eight allocation proofs and all 144 timed launches in the final plan. The four selected logical CPUs were 3, 5, 7 and 9 on separate physical cores with the powersave governor. Preflight required at most 15% busy across those CPUs for two seconds and a package reading of 73 °C or lower. The median start load was 7.8% and the highest was 14.9%. Waiting between runs is excluded from startup. No trial was paused for cooling.

The machine also ran other jobs. A separate observer ran outside the selected cores and their siblings. Once a second it read Linux CPU time counters from `/proc/stat` and thermal throttle counters from sysfs. The longest sampling interval was 1.043 seconds. Activity on the four sibling threads during measured intervals ranged from 4.4% to 67.9%, with a median of 13.5%. The highest sampled package temperature during a timed launch was 97 °C. Across 144 timed launches, 5 recorded an increase in the package throttle counter and 4 recorded an increase on the selected cores.

One example of the variation is Java 8 on Minecraft 1.16.5 in round four. During runs 82–84, sibling utilization was 67.9% for matched Temurin, 11.7% for Bloody Java and 15.2% for stock Temurin. Read any difference from this round in light of that imbalance.

The host record lists each interval with an increase in thermal counters. The endpoints are nanoseconds relative to launch, extended to allow for rounding of the launch time. Counting even possible overlap, the number of affected runs during the 600 timed ticks was 4 (runs 96, 110, 143, 144). During uncapped sprints it was 0. Every complete run is included. The [round sensitivity check](sensitivity.md) shows how the results vary if a single round is removed.

For each sequence number, busy percentages use the change in non-idle time divided by total CPU time, counting I/O wait as idle. The observer used only polling intervals inside the measured phase, covering 27.0–35.0 seconds per launch. Thermal counter deltas bracket each launch with a one-second margin for timestamp rounding. For the last shutdown, the final poll fell inside this margin but 0.40 seconds after the checked result was written. A later reading confirmed that both thermal counters remained unchanged. The record includes the three timestamps as Unix nanoseconds. Background jobs, scheduler activity and CPU frequency changes can affect timings. No measurements were selected according to their scores.

Across the 144 measured phases the scoreboard confirmed 86,400 full ticks. The probe captured 85,648 individual durations, of which 6 exceeded the 50 ms tick budget. The [method](../../benchmarks/minecraft/) explains the sampling boundaries, workload and sprints.

### Interrupted runs

An initial selection of CPUs 2, 3, 4 and 6 became busy before any timed launch. Those three diagnostic runs are excluded. A [second attempt](interrupted/) completed eight diagnostics and 29 trials on CPUs 3, 4, 5 and 9. A concurrent build occupied CPU 4 and the runner could not start trial 30 for 70 minutes. The earlier trials and their raw samples are kept separately and excluded from every published summary. For the full comparison the runner replaced CPU 4 with CPU 7 and repeated the plan from the first diagnostic. The configuration files differ only in their CPU IDs.

### Repeat attempts on the final CPU set

The [host record](host.json) lists each incomplete attempt in order. A preflight timeout happens before a JVM starts. A heat stop terminates the current attempt. Each retry starts a fresh JVM from the same world files with the same options. Only completed attempts enter the tables.

| Type | Sequence | Java | Server | VM | Reason | Last reading |
| --- | ---: | ---: | --- | --- | --- | ---: |
| trial | 7 | 25 | 1.16.5 | Temurin | CPU temperature | 94 °C |
| trial | 9 | 25 | 1.16.5 | Bloody Java | CPU temperature | 99 °C |
| trial | 15 | 21 | 1.16.5 | Temurin | CPU temperature | 92 °C |
| trial | 47 | 16 | 1.16.5 | Bloody Java | CPU temperature | 92 °C |
| trial | 56 | 21 | 1.21.11 | Temurin | CPU temperature | 95 °C |
| trial | 56 | 21 | 1.21.11 | Temurin | CPU temperature | 99 °C |
| trial | 58 | 16 | 1.16.5 | Temurin | CPU temperature | 100 °C |
| trial | 91 | 25 | 26.4.1 | Matched | CPU temperature | 95 °C |
| trial | 97 | 16 | 1.17.1 | Temurin | CPU temperature | 92 °C |
| trial | 107 | 16 | 1.16.5 | Temurin | CPU temperature | 93 °C |
| trial | 107 | 16 | 1.16.5 | Temurin | CPU temperature | 93 °C |
| trial | 107 | 16 | 1.16.5 | Temurin | CPU temperature | 93 °C |
| trial | 111 | 25 | 1.16.5 | Temurin | CPU temperature | 96 °C |
| trial | 111 | 25 | 1.16.5 | Temurin | CPU temperature | 93 °C |
