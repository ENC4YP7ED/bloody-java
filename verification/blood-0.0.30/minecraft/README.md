# Minecraft server benchmark

Bloody Java 0.2.0 with Blood 0.0.30 · 2027-01-01 UTC · 144 timed launches · 8 separate allocator checks

[Method and reproduction](../../../benchmarks/minecraft/) · [All timed runs](trials.csv) · [Measurements and VM identities](samples.json)

## Average server tick time in milliseconds

Lower is better. The server targets 20 ticks per second, leaving a 50 ms budget per tick. The two runtime columns show the median of six run means. Each paired change compares Bloody Java to the indicated control within a block, then takes the median of those six percentages. The range gives the lowest and highest paired change. It is descriptive, with no claim of statistical significance.

| Java | Server | Temurin | Bloody | Paired change | Range | Bloody better |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 8 | 1.16.5 | 1.50 | 6.50 | +333.8% | +217.8% to +368.8% | 0/6 |
| 11 | 1.16.5 | 1.68 | 6.47 | +295.1% | +224.4% to +329.1% | 0/6 |
| 16 | 1.16.5 | 1.66 | 5.00 | +211.2% | +152.1% to +314.5% | 0/6 |
| 21 | 1.16.5 | 1.53 | 4.14 | +167.3% | +155.2% to +193.5% | 0/6 |
| 25 | 1.16.5 | 1.52 | 4.04 | +176.5% | +152.0% to +207.8% | 0/6 |
| 16 | 1.17.1 | 2.73 | 11.63 | +325.6% | +302.7% to +466.0% | 0/6 |
| 21 | 1.21.11 | 1.89 | 4.56 | +144.1% | +126.1% to +188.5% | 0/6 |
| 25 | 26.4.1 | 1.76 | 4.32 | +141.9% | -69.2% to +174.4% | 1/6 |

## Resident memory in MiB

Lower means less resident process memory. Each run contributes its median RSS during the measured window.

| Java | Server | Temurin | Bloody | Paired change | Range | Bloody better |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 8 | 1.16.5 | 1,073.28 | 727.59 | -32.7% | -33.0% to -31.7% | 6/6 |
| 11 | 1.16.5 | 1,427.73 | 707.29 | -50.0% | -51.3% to -45.3% | 6/6 |
| 16 | 1.16.5 | 1,464.72 | 699.04 | -52.2% | -52.8% to -50.3% | 6/6 |
| 21 | 1.16.5 | 1,396.34 | 701.86 | -49.8% | -52.1% to -45.0% | 6/6 |
| 25 | 1.16.5 | 1,361.36 | 721.75 | -47.8% | -49.6% to -43.8% | 6/6 |
| 16 | 1.17.1 | 1,971.16 | 1,168.42 | -41.0% | -43.2% to -38.9% | 6/6 |
| 21 | 1.21.11 | 938.98 | 649.29 | -30.8% | -33.5% to -25.1% | 6/6 |
| 25 | 26.4.1 | 1,035.03 | 706.56 | -31.8% | -32.1% to -30.9% | 6/6 |

## Matching the GC and allocation settings

Matched uses the same Temurin executable as the default control, with Serial GC enabled and TLABs disabled. Values below are average milliseconds per tick. This comparison still includes differences in compiled code and build configuration.

| Java | Server | Matched | Bloody | Paired change | Range | Bloody better |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 8 | 1.16.5 | 6.82 | 6.50 | -7.8% | -23.1% to +21.7% | 4/6 |
| 11 | 1.16.5 | 6.92 | 6.47 | -4.6% | -16.5% to -2.1% | 6/6 |
| 16 | 1.16.5 | 5.56 | 5.00 | -4.4% | -23.4% to +21.2% | 4/6 |
| 21 | 1.16.5 | 4.56 | 4.14 | -14.2% | -15.9% to +1.1% | 5/6 |
| 25 | 1.16.5 | 5.05 | 4.04 | -20.1% | -25.2% to -11.5% | 6/6 |
| 16 | 1.17.1 | 11.99 | 11.63 | -3.0% | -18.1% to +12.5% | 4/6 |
| 21 | 1.21.11 | 4.55 | 4.56 | +4.1% | -11.1% to +25.4% | 2/6 |
| 25 | 26.4.1 | 3.62 | 4.32 | +15.7% | -0.8% to +43.7% | 1/6 |

With those JVM options held constant, the table below compares median process RSS in MiB. Lower values mean less resident memory.

| Java | Server | Matched | Bloody | Paired change | Range | Bloody better |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 8 | 1.16.5 | 722.30 | 727.59 | +0.4% | -1.6% to +1.5% | 3/6 |
| 11 | 1.16.5 | 706.55 | 707.29 | +0.2% | -1.0% to +0.5% | 2/6 |
| 16 | 1.16.5 | 682.42 | 699.04 | +2.8% | -0.3% to +4.1% | 1/6 |
| 21 | 1.16.5 | 708.53 | 701.86 | -0.6% | -2.2% to +0.4% | 5/6 |
| 25 | 1.16.5 | 698.03 | 721.75 | +3.1% | -1.2% to +6.2% | 1/6 |
| 16 | 1.17.1 | 1,179.24 | 1,168.42 | -0.6% | -2.4% to +2.5% | 4/6 |
| 21 | 1.21.11 | 649.59 | 649.29 | -0.2% | -1.1% to +1.6% | 4/6 |
| 25 | 26.4.1 | 698.04 | 706.56 | +0.9% | -1.7% to +2.0% | 1/6 |

## Uncapped throughput

After the 20 Hz sample, supported servers ran the same work for 2,000 ticks using the built-in sprint command. Numbers are the server's reported ticks per second. Higher is better.

| Java | Server | Temurin | Bloody | Paired change | Range | Bloody better |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 21 | 1.21.11 | 688.50 | 243.50 | -64.5% | -71.7% to -62.3% | 0/6 |
| 25 | 26.4.1 | 819.00 | 249.50 | -68.6% | -74.8% to -61.5% | 0/6 |

| Java | Server | Matched | Bloody | Paired change | Range | Bloody better |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 21 | 1.21.11 | 267.50 | 243.50 | -8.6% | -27.7% to -0.8% | 0/6 |
| 25 | 26.4.1 | 309.50 | 249.50 | -16.4% | -34.0% to +0.3% | 1/6 |

## Individual ticks over budget

Of 85,648 sampled ticks, 6 exceeded the 50 ms budget in 2 launches.

| Run | Java | Server | VM | Ticks over 50 ms | Max ms | TPS |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 121 | 25 | 26.4.1 | Temurin | 5 | 6,733.99 | 16.37 |
| 142 | 21 | 1.21.11 | Bloody | 1 | 75.44 | 20.00 |

## Tick latency and startup

| Java | Server | VM | Ready s | Loaded s | TPS | Mean ms | Median ms | p95 ms | Over 50 ms |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 1.16.5 | Temurin | 7.43 | 7.50 | 20.00 | 1.50 | 1.40 | 2.13 | 0.0 |
| 8 | 1.16.5 | Matched | 10.19 | 10.26 | 20.00 | 6.82 | 6.77 | 9.12 | 0.0 |
| 8 | 1.16.5 | Bloody | 11.31 | 11.37 | 20.00 | 6.50 | 6.16 | 8.82 | 0.0 |
| 11 | 1.16.5 | Temurin | 8.11 | 8.16 | 20.00 | 1.68 | 1.54 | 2.30 | 0.0 |
| 11 | 1.16.5 | Matched | 10.99 | 11.04 | 20.00 | 6.92 | 6.84 | 8.35 | 0.0 |
| 11 | 1.16.5 | Bloody | 12.18 | 12.26 | 20.00 | 6.47 | 6.21 | 8.12 | 0.0 |
| 16 | 1.16.5 | Temurin | 8.08 | 8.13 | 20.00 | 1.66 | 1.49 | 2.34 | 0.0 |
| 16 | 1.16.5 | Matched | 11.06 | 11.10 | 20.00 | 5.56 | 5.41 | 7.06 | 0.0 |
| 16 | 1.16.5 | Bloody | 11.41 | 11.46 | 20.00 | 5.00 | 4.67 | 7.01 | 0.0 |
| 21 | 1.16.5 | Temurin | 7.45 | 7.51 | 20.00 | 1.53 | 1.43 | 2.11 | 0.0 |
| 21 | 1.16.5 | Matched | 10.65 | 10.71 | 20.00 | 4.56 | 4.31 | 6.19 | 0.0 |
| 21 | 1.16.5 | Bloody | 11.12 | 11.19 | 20.00 | 4.14 | 3.84 | 5.93 | 0.0 |
| 25 | 1.16.5 | Temurin | 7.11 | 7.17 | 20.00 | 1.52 | 1.41 | 2.09 | 0.0 |
| 25 | 1.16.5 | Matched | 11.06 | 11.10 | 20.00 | 5.05 | 4.88 | 6.99 | 0.0 |
| 25 | 1.16.5 | Bloody | 10.84 | 10.91 | 20.00 | 4.04 | 3.78 | 5.71 | 0.0 |
| 16 | 1.17.1 | Temurin | 9.01 | 9.07 | 20.00 | 2.73 | 2.37 | 4.25 | 0.0 |
| 16 | 1.17.1 | Matched | 12.70 | 12.76 | 20.00 | 11.99 | 12.42 | 15.90 | 0.0 |
| 16 | 1.17.1 | Bloody | 14.21 | 14.27 | 20.00 | 11.63 | 11.13 | 14.23 | 0.0 |
| 21 | 1.21.11 | Temurin | 5.49 | 5.80 | 20.00 | 1.89 | 1.72 | 2.64 | 0.0 |
| 21 | 1.21.11 | Matched | 7.13 | 7.44 | 20.00 | 4.55 | 3.87 | 6.78 | 0.0 |
| 21 | 1.21.11 | Bloody | 7.78 | 8.13 | 20.00 | 4.56 | 4.29 | 5.53 | 0.0 |
| 25 | 26.4.1 | Temurin | 6.37 | 6.79 | 20.00 | 1.76 | 1.58 | 2.19 | 0.0 |
| 25 | 26.4.1 | Matched | 8.33 | 8.64 | 20.00 | 3.62 | 3.40 | 5.19 | 0.0 |
| 25 | 26.4.1 | Bloody | 8.47 | 8.82 | 20.00 | 4.32 | 3.97 | 5.74 | 0.0 |

Each cell is the median across six runs. Ready ends at the server's Done message. Loaded ends at the first successful saved entity count. TPS uses the interval between console markers, so small values over 20 reflect marker timing. The last column counts observed ticks above budget per run. Of 600 workload ticks per run, the probe captured 590–598 individual durations and 85,648 in total. Partial polling intervals at the edges are excluded.

## Memory, CPU and collection

| Java | Server | VM | RSS MiB | Max sampled MiB | Final VmHWM MiB | Heap MiB | CPU s | GC count | GC ms |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 1.16.5 | Temurin | 1,073.3 | 1,080.0 | 1,080.0 | 620.9 | 5.22 | 3.5 | 17.0 |
| 8 | 1.16.5 | Matched | 722.3 | 729.5 | 729.2 | 323.3 | 95.88 | 41.5 | 116.5 |
| 8 | 1.16.5 | Bloody | 727.6 | 729.9 | 729.9 | 334.4 | 95.06 | 37.0 | 116.5 |
| 11 | 1.16.5 | Temurin | 1,427.7 | 1,434.1 | 1,434.1 | 661.0 | 6.21 | 5.0 | 41.5 |
| 11 | 1.16.5 | Matched | 706.6 | 719.3 | 719.1 | 311.7 | 94.46 | 35.0 | 73.5 |
| 11 | 1.16.5 | Bloody | 707.3 | 719.9 | 719.3 | 318.8 | 93.62 | 34.0 | 90.0 |
| 16 | 1.16.5 | Temurin | 1,464.7 | 1,475.4 | 1,475.3 | 517.7 | 4.56 | 3.0 | 26.5 |
| 16 | 1.16.5 | Matched | 682.4 | 693.0 | 693.0 | 312.4 | 93.47 | 35.0 | 66.5 |
| 16 | 1.16.5 | Bloody | 699.0 | 707.7 | 707.5 | 324.4 | 93.40 | 33.5 | 71.5 |
| 21 | 1.16.5 | Temurin | 1,396.3 | 1,401.1 | 1,400.8 | 673.2 | 4.59 | 3.5 | 24.5 |
| 21 | 1.16.5 | Matched | 708.5 | 717.9 | 717.5 | 317.5 | 93.19 | 37.5 | 74.0 |
| 21 | 1.16.5 | Bloody | 701.9 | 711.3 | 711.3 | 315.9 | 92.86 | 36.5 | 82.0 |
| 25 | 1.16.5 | Temurin | 1,361.4 | 1,366.9 | 1,366.9 | 595.8 | 4.88 | 4.0 | 27.5 |
| 25 | 1.16.5 | Matched | 698.0 | 710.6 | 710.2 | 320.1 | 92.69 | 34.5 | 72.5 |
| 25 | 1.16.5 | Bloody | 721.8 | 725.4 | 725.2 | 317.6 | 92.75 | 37.0 | 80.5 |
| 16 | 1.17.1 | Temurin | 1,971.2 | 1,971.2 | 1,974.1 | 1,240.6 | 36.55 | 60.0 | 274.5 |
| 16 | 1.17.1 | Matched | 1,179.2 | 1,179.7 | 1,184.2 | 777.4 | 97.15 | 41.0 | 63.0 |
| 16 | 1.17.1 | Bloody | 1,168.4 | 1,168.8 | 1,168.9 | 772.2 | 96.75 | 33.5 | 85.5 |
| 21 | 1.21.11 | Temurin | 939.0 | 968.9 | 968.9 | 469.3 | 1.67 | 1.0 | 18.0 |
| 21 | 1.21.11 | Matched | 649.6 | 650.1 | 650.1 | 238.7 | 3.16 | 2.5 | 50.0 |
| 21 | 1.21.11 | Bloody | 649.3 | 649.8 | 649.8 | 239.3 | 3.17 | 2.0 | 39.0 |
| 25 | 26.4.1 | Temurin | 1,035.0 | 1,056.3 | 1,056.3 | 401.7 | 1.71 | 2.0 | 55.5 |
| 25 | 26.4.1 | Matched | 698.0 | 698.3 | 698.3 | 268.5 | 2.62 | 2.0 | 9.5 |
| 25 | 26.4.1 | Bloody | 706.6 | 706.9 | 706.9 | 266.6 | 3.01 | 2.0 | 12.5 |

RSS is the median resident memory during measurement. Max sampled is the largest observed RSS within that window. Final VmHWM is Linux's last high-water reading, which includes startup and can fall below an earlier sample. Each column summarizes the six runs by its median. Heap is used Java heap. CPU seconds sum all JVM threads. GC time is the change in the sum of the collector MXBean times, which can include overlapping work. It does not measure individual stop-the-world pauses.

## Test conditions

- Intel(R) Core(TM) i9-10900KF CPU @ 3.70GHz, Linux x86_64, kernel 7.2.6-070206-generic. All runs used the same four logical CPUs (3, 5, 7, 9) and a 1–2 GiB heap. The host was shared.
- Cold JVM starts with restored worlds on a warm filesystem. Each run completed 200 warmup ticks, then 600 timed ticks with 128 tagged armor stands and 1,024 block changes per tick. No players joined. These results cover this workload and host.
- There were six blocks per pairing with all six possible launch orders. Every scored JVM ran without Blood event counters. A separate counter-enabled run confirmed Blood activity for every pairing. Minecraft and stock JDK binaries are excluded from this repository.
