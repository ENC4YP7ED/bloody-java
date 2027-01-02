# Ticks over 50 ms and separate repeats

## Minecraft 26.4.1 on Java 25

In the sixth round of Minecraft 26.4.1 on Java 25, stock Temurin reported one tick of 6.73 seconds. The 600-tick phase lasted 36.65 seconds and averaged 16.37 TPS. Five observed ticks took over 50 ms. The median tick in that launch was 1.59 ms. A high average and a low p95 can coexist when a handful of ticks dominate the total.

The probe continued to poll during the stall. The GC counter increased by 1,202 ms across the measurement window, including 1,155 ms in a later interval. There was no recorded thermal counter increase for this launch. The cause of the long tick is unknown. The selected CPUs were 28.2% busy across the Temurin launch and 87.8% busy across Bloody Java’s launch, including the JVM itself.

All three scores remain in the main report. With the full six rounds, Bloody Java's paired change against stock is +141.9% for tick time and -68.6% for sprint throughput. Omitting the entire sixth round for comparison gives +152.8% and -68.9%. The direction is the same.

## Minecraft 1.21.11 on Java 21

Bloody Java recorded a 75.44 ms tick in trial 142. This was its only tick over budget in this launch. It averaged 20.00 TPS. The six-round paired changes against stock are +144.1% for tick time and -64.5% for sprint throughput. Omitting the sixth round gives +142.7% and -64.4%.

## Separate repeats

All six fresh processes held 20 TPS. None of their 3,572 sampled ticks took more than 50 ms. The longest was 46.51 ms. One earlier attempt to repeat trial 122 stopped at 100 °C. Its replacement began from a fresh copy of the snapshot after the host cooled down.

After all 144 scored launches, I repeated each three-run comparison containing a tick over 50 ms. Both repeats used the original order, server, VM hashes, probe, CPU affinity, launch options, preflight checks and world snapshot. The [repeat records](repeat.json) use the original sequence numbers to identify their counterparts in [the main data](minecraft/samples.json). None of these additional launches is included in the medians.

| Server | Run | Runtime | Mean ms | p95 ms | Max ms | Over 50 ms | TPS | Sprint TPS | CPU busy |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 26.4.1 | Scored | Temurin | 16.25 | 2.56 | 6,733.99 | 5 | 16.37 | 584 | 28.2% |
| 26.4.1 | Repeat | Temurin | 2.34 | 3.22 | 43.55 | 0 | 20.00 | 477 | 45.8% |
| 26.4.1 | Scored | Matched | 4.20 | 6.43 | 10.65 | 0 | 20.00 | 233 | 54.9% |
| 26.4.1 | Repeat | Matched | 3.57 | 5.20 | 10.88 | 0 | 20.00 | 264 | 25.1% |
| 26.4.1 | Scored | Bloody | 5.00 | 7.64 | 15.36 | 0 | 20.01 | 225 | 87.8% |
| 26.4.1 | Repeat | Bloody | 4.16 | 5.27 | 10.18 | 0 | 20.00 | 277 | 21.3% |
| 1.21.11 | Scored | Bloody | 5.73 | 8.83 | 75.44 | 1 | 20.00 | 196 | 39.2% |
| 1.21.11 | Repeat | Bloody | 4.24 | 6.21 | 46.51 | 0 | 20.00 | 267 | 22.5% |
| 1.21.11 | Scored | Matched | 4.57 | 7.20 | 41.39 | 0 | 20.00 | 271 | 30.1% |
| 1.21.11 | Repeat | Matched | 3.94 | 5.35 | 27.91 | 0 | 20.00 | 307 | 20.8% |
| 1.21.11 | Scored | Temurin | 1.99 | 2.91 | 19.48 | 0 | 20.00 | 692 | 21.7% |
| 1.21.11 | Repeat | Temurin | 1.88 | 2.74 | 18.81 | 0 | 20.00 | 777 | 18.1% |

Tick times cover the normal workload. CPU busy is the utilization of the four selected logical CPUs during the whole launch, including the JVM and other jobs. The sprint is a separate phase. One repeat per comparison checks for a recurrence under another host load. It cannot identify a root cause.
