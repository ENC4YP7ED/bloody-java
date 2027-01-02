# CPU use on Java 25

These [ten diagnostic launches](thread-cpu.json) ran after the full [Minecraft comparison](minecraft/). They investigate CPU consumption on the oldest and newest server versions in the comparison. Each row represents one fresh JVM with the same four logical CPUs, heap settings, world snapshot and workload as the corresponding benchmark. Each server runs through the four combinations of garbage collector and thread-local allocation buffers on Temurin and then Bloody Java. The order is fixed. These launches do not contribute to any of the scores.

| Server | JDK 25 | GC | TLABs | Linux CPUs | JVM CPUs | Highest CPU shares |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 1.16.5 | Temurin | G1 | On | 0.07 | 0.11 | `Server thread` 76% · `C2 CompilerThre` 18% · `C1 CompilerThre` 2% |
| 1.16.5 | Temurin | Serial | On | 0.27 | 0.33 | `Worker-Bootstra` 75% · `Server thread` 19% · `C2 CompilerThre` 5% |
| 1.16.5 | Temurin | G1 | Off | 3.13 | 3.13 | `Worker-Bootstra` 95% · `Server thread` 4% · `C2 CompilerThre` 1% |
| 1.16.5 | Temurin | Serial | Off | 3.14 | 3.14 | `Worker-Bootstra` 95% · `Server thread` 4% · `C2 CompilerThre` 1% |
| 1.16.5 | Bloody | Serial | Off | 3.10 | 3.10 | `Worker-Bootstra` 96% · `Server thread` 3% · `C2 CompilerThre` 0% |
| 26.4.1 | Temurin | G1 | On | 0.05 | 0.05 | `Server thread` 62% · `C2 CompilerThre` 15% · `C1 CompilerThre` 5% |
| 26.4.1 | Temurin | Serial | On | 0.05 | 0.05 | `Server thread` 72% · `C2 CompilerThre` 17% · `C1 CompilerThre` 5% |
| 26.4.1 | Temurin | G1 | Off | 0.09 | 0.09 | `Server thread` 78% · `C2 CompilerThre` 10% · `C1 CompilerThre` 2% |
| 26.4.1 | Temurin | Serial | Off | 0.08 | 0.08 | `Server thread` 84% · `C2 CompilerThre` 11% · `C1 CompilerThre` 3% |
| 26.4.1 | Bloody | Serial | Off | 0.10 | 0.10 | `Server thread` 86% · `C2 CompilerThre` 8% · `C1 CompilerThre` 3% |

## What changed

On Minecraft 1.16.5, changing only the collector while keeping TLABs on gave 0.07 CPUs with G1 and 0.27 with Serial. With TLABs off, Temurin used about 3.14 CPUs with either collector. Bloody Java used 3.10. In all three runs with TLABs off, the group named `Worker-Bootstra` accounted for 95–96% of process CPU time. The same high usage therefore occurred on the unmodified JVM as well.

On 26.4.1 every configuration used 0.10 logical CPUs or less. A [three-minute follow-up](long/) checks how long the early activity lasts. These process averages are specific to the workload and measurement period.

A value of 1.00 means one logical CPU was busy on average. Linux counts process CPU time across the sample window. The Java probe polls more often, so its slightly longer window can give a different value. Both cover only the normal 20 TPS phase. The [observer](../../benchmarks/minecraft/thread_cpu.py) reads kernel counters without changing the JVM. The thread columns show the largest three shares of process CPU time, grouped by the short thread names reported by Linux. Thread names can be truncated and short-lived threads can be missed. Each share uses the process total as its denominator.

See the [reproduction steps](../../benchmarks/minecraft/#optional-cpu-diagnostic) and the separate [six-round measurements](minecraft/trials.csv) for the repeated modes. These diagnostic runs can identify where CPU time was spent. They cannot establish why a thread was active or predict its behavior on a long-running multiplayer server.
