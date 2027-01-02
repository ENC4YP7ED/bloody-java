# Three minutes in one server process

This follow-up checks whether work shortly after startup persists. The [main comparison](../minecraft/) uses fresh processes. Here each combination runs **once** for six consecutive windows of 600 ticks after a single 200-tick warmup. Each window must pass the same scoreboard checks. The process, world and heap stay live between windows. No uncapped sprint runs here.

The 24 launches produced 144 windows and 85,623 sampled tick durations. Of those, 1 exceeded 50 ms. The windows are correlated observations of one process. They do not enter the six-round benchmark. The [CSV](windows.csv) contains each window, CPU load and the highest-usage thread group. The [raw observations](samples.json) include tick durations, process and thread counters, and thermal readings.

## Tick time and resident memory

First is the first 30-second window. Late is the median across windows four to six, about 90 to 180 seconds after warmup. Tick time is the mean in each window and p95 is its 95th percentile. Memory is process RSS. Matched is the same Temurin executable with Serial GC enabled and thread-local allocation buffers disabled.

| Java | Server | VM | First ms | Late ms | Late p95 ms | First MiB | Late MiB |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 8 | 1.16.5 | Temurin | 1.58 | 1.33 | 1.95 | 1072 | 1085 |
| 8 | 1.16.5 | Matched | 6.61 | 5.38 | 7.77 | 742 | 762 |
| 8 | 1.16.5 | Bloody | 6.83 | 5.94 | 7.44 | 715 | 735 |
| 11 | 1.16.5 | Temurin | 1.52 | 1.42 | 1.63 | 1473 | 1476 |
| 11 | 1.16.5 | Matched | 6.23 | 1.94 | 7.04 | 709 | 729 |
| 11 | 1.16.5 | Bloody | 6.82 | 6.10 | 7.41 | 717 | 722 |
| 16 | 1.16.5 | Temurin | 1.39 | 1.33 | 1.50 | 1422 | 1423 |
| 16 | 1.16.5 | Matched | 5.13 | 4.88 | 5.52 | 693 | 709 |
| 16 | 1.16.5 | Bloody | 4.38 | 4.22 | 4.49 | 698 | 702 |
| 21 | 1.16.5 | Temurin | 1.46 | 1.37 | 1.61 | 1460 | 1479 |
| 21 | 1.16.5 | Matched | 3.85 | 3.76 | 4.08 | 705 | 720 |
| 21 | 1.16.5 | Bloody | 4.01 | 3.77 | 4.10 | 700 | 723 |
| 25 | 1.16.5 | Temurin | 1.49 | 2.90 | 3.98 | 1327 | 1341 |
| 25 | 1.16.5 | Matched | 4.76 | 4.68 | 6.73 | 696 | 710 |
| 25 | 1.16.5 | Bloody | 3.75 | 3.66 | 5.12 | 698 | 708 |
| 16 | 1.17.1 | Temurin | 2.28 | 1.95 | 2.22 | 1965 | 1961 |
| 16 | 1.17.1 | Matched | 11.31 | 11.57 | 14.52 | 1171 | 1178 |
| 16 | 1.17.1 | Bloody | 13.47 | 13.23 | 14.73 | 1158 | 1160 |
| 21 | 1.21.11 | Temurin | 1.83 | 1.67 | 1.93 | 948 | 996 |
| 21 | 1.21.11 | Matched | 3.70 | 3.54 | 4.00 | 647 | 656 |
| 21 | 1.21.11 | Bloody | 3.93 | 3.77 | 4.20 | 650 | 654 |
| 25 | 26.4.1 | Temurin | 1.67 | 2.26 | 2.91 | 1050 | 1070 |
| 25 | 26.4.1 | Matched | 3.33 | 3.43 | 5.16 | 717 | 717 |
| 25 | 26.4.1 | Bloody | 3.89 | 3.69 | 4.21 | 704 | 708 |

## Average logical CPUs used in each window

| Java | Server | VM | 1 | 2 | 3 | 4 | 5 | 6 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 1.16.5 | Temurin | 0.20 | 0.12 | 0.06 | 0.05 | 0.11 | 0.05 |
| 8 | 1.16.5 | Matched | 3.22 | 3.20 | 3.12 | 3.11 | 2.91 | 0.11 |
| 8 | 1.16.5 | Bloody | 3.21 | 3.20 | 3.13 | 3.07 | 3.10 | 1.97 |
| 11 | 1.16.5 | Temurin | 0.08 | 0.06 | 0.06 | 0.05 | 0.07 | 0.07 |
| 11 | 1.16.5 | Matched | 3.16 | 3.14 | 3.10 | 3.09 | 0.44 | 0.10 |
| 11 | 1.16.5 | Bloody | 3.17 | 3.17 | 3.14 | 3.09 | 3.11 | 3.14 |
| 16 | 1.16.5 | Temurin | 0.07 | 0.06 | 0.05 | 0.05 | 0.06 | 0.05 |
| 16 | 1.16.5 | Matched | 3.13 | 3.13 | 3.12 | 3.09 | 3.11 | 2.59 |
| 16 | 1.16.5 | Bloody | 3.12 | 3.11 | 3.10 | 3.06 | 3.07 | 3.09 |
| 21 | 1.16.5 | Temurin | 0.08 | 0.06 | 0.05 | 0.05 | 0.07 | 0.06 |
| 21 | 1.16.5 | Matched | 3.11 | 3.10 | 3.06 | 3.08 | 3.09 | 0.62 |
| 21 | 1.16.5 | Bloody | 3.11 | 3.10 | 3.07 | 3.07 | 3.08 | 1.21 |
| 25 | 1.16.5 | Temurin | 0.40 | 0.06 | 0.07 | 0.08 | 0.10 | 0.13 |
| 25 | 1.16.5 | Matched | 3.12 | 3.11 | 3.12 | 3.07 | 3.06 | 2.79 |
| 25 | 1.16.5 | Bloody | 3.10 | 3.11 | 3.09 | 3.04 | 3.05 | 2.01 |
| 16 | 1.17.1 | Temurin | 1.03 | 0.07 | 0.08 | 0.06 | 0.07 | 0.07 |
| 16 | 1.17.1 | Matched | 3.24 | 3.27 | 3.26 | 3.21 | 3.19 | 3.24 |
| 16 | 1.17.1 | Bloody | 3.28 | 3.28 | 3.29 | 3.27 | 3.28 | 3.28 |
| 21 | 1.21.11 | Temurin | 0.05 | 0.04 | 0.05 | 0.04 | 0.04 | 0.05 |
| 21 | 1.21.11 | Matched | 0.09 | 0.08 | 0.09 | 0.08 | 0.08 | 0.08 |
| 21 | 1.21.11 | Bloody | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 | 0.09 |
| 25 | 26.4.1 | Temurin | 0.06 | 0.04 | 0.06 | 0.06 | 0.06 | 0.06 |
| 25 | 26.4.1 | Matched | 0.08 | 0.08 | 0.11 | 0.09 | 0.08 | 0.08 |
| 25 | 26.4.1 | Bloody | 0.09 | 0.08 | 0.09 | 0.08 | 0.08 | 0.08 |

## Host activity in each window

These are busy percentages for the sibling hardware threads on the physical cores used by the server. Other activity can change tick times even when the JVM uses little CPU. Compare the load before interpreting a change in timing. A dash means there were no sibling threads to measure.

| Java | Server | VM | 1 | 2 | 3 | 4 | 5 | 6 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 1.16.5 | Temurin | 24.5% | 23.0% | 24.1% | 21.6% | 6.5% | 13.1% |
| 8 | 1.16.5 | Matched | 13.0% | 18.3% | 20.9% | 12.6% | 13.5% | 13.8% |
| 8 | 1.16.5 | Bloody | 26.3% | 17.5% | 23.0% | 24.8% | 23.0% | 4.4% |
| 11 | 1.16.5 | Temurin | 6.2% | 4.8% | 5.5% | 6.0% | 5.2% | 7.2% |
| 11 | 1.16.5 | Matched | 5.7% | 7.1% | 8.3% | 3.5% | 4.7% | 2.8% |
| 11 | 1.16.5 | Bloody | 19.1% | 20.7% | 14.1% | 6.3% | 6.2% | 7.2% |
| 16 | 1.16.5 | Temurin | 3.5% | 4.0% | 4.8% | 5.5% | 8.2% | 4.8% |
| 16 | 1.16.5 | Matched | 4.5% | 6.2% | 3.5% | 2.9% | 4.1% | 4.3% |
| 16 | 1.16.5 | Bloody | 2.3% | 2.6% | 2.2% | 2.9% | 4.0% | 3.3% |
| 21 | 1.16.5 | Temurin | 7.5% | 6.2% | 5.2% | 4.6% | 9.1% | 6.2% |
| 21 | 1.16.5 | Matched | 3.4% | 3.4% | 2.1% | 1.5% | 2.3% | 2.1% |
| 21 | 1.16.5 | Bloody | 3.8% | 1.8% | 1.8% | 1.8% | 2.1% | 2.7% |
| 25 | 1.16.5 | Temurin | 8.5% | 6.5% | 19.0% | 49.9% | 88.8% | 93.5% |
| 25 | 1.16.5 | Matched | 6.4% | 11.0% | 34.3% | 64.8% | 18.4% | 6.2% |
| 25 | 1.16.5 | Bloody | 12.2% | 42.0% | 43.3% | 27.4% | 21.2% | 19.5% |
| 16 | 1.17.1 | Temurin | 6.1% | 5.2% | 5.5% | 5.2% | 5.6% | 5.5% |
| 16 | 1.17.1 | Matched | 6.7% | 7.6% | 7.6% | 7.4% | 7.3% | 5.6% |
| 16 | 1.17.1 | Bloody | 6.8% | 8.0% | 8.4% | 8.3% | 8.1% | 5.5% |
| 21 | 1.21.11 | Temurin | 6.4% | 6.0% | 6.6% | 5.8% | 7.0% | 6.8% |
| 21 | 1.21.11 | Matched | 6.8% | 7.0% | 7.8% | 6.0% | 6.6% | 7.3% |
| 21 | 1.21.11 | Bloody | 5.6% | 6.0% | 6.7% | 6.2% | 7.0% | 5.5% |
| 25 | 26.4.1 | Temurin | 7.4% | 18.4% | 36.7% | 65.0% | 51.6% | 32.5% |
| 25 | 26.4.1 | Matched | 5.2% | 8.3% | 32.9% | 24.8% | 10.8% | 9.7% |
| 25 | 26.4.1 | Bloody | 7.5% | 7.8% | 5.7% | 6.8% | 7.1% | 5.6% |

## Final ten seconds

A 30-second average can hide a load change near the end. This shorter view uses only complete polling intervals within the last ten seconds of window six. It uses the JVM process CPU counter and individual tick samples between those polls. These are brief observations. A low value alone cannot establish that startup work is finished.

| Java | Server | VM | CPUs | Mean ms | Ticks | Coverage s |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 8 | 1.16.5 | Temurin | 0.05 | 1.30 | 195 | 9.76 |
| 8 | 1.16.5 | Matched | 0.05 | 1.37 | 196 | 9.76 |
| 8 | 1.16.5 | Bloody | 0.07 | 2.55 | 195 | 9.76 |
| 11 | 1.16.5 | Temurin | 0.06 | 1.44 | 195 | 9.76 |
| 11 | 1.16.5 | Matched | 0.14 | 1.31 | 196 | 9.76 |
| 11 | 1.16.5 | Bloody | 3.16 | 6.15 | 195 | 9.77 |
| 16 | 1.16.5 | Temurin | 0.05 | 1.30 | 195 | 9.76 |
| 16 | 1.16.5 | Matched | 1.52 | 3.09 | 195 | 9.76 |
| 16 | 1.16.5 | Bloody | 3.10 | 4.20 | 196 | 9.77 |
| 21 | 1.16.5 | Temurin | 0.05 | 1.35 | 195 | 9.76 |
| 21 | 1.16.5 | Matched | 0.06 | 1.85 | 195 | 9.76 |
| 21 | 1.16.5 | Bloody | 0.06 | 1.87 | 195 | 9.76 |
| 25 | 1.16.5 | Temurin | 0.10 | 2.74 | 196 | 9.77 |
| 25 | 1.16.5 | Matched | 2.02 | 3.21 | 196 | 9.76 |
| 25 | 1.16.5 | Bloody | 0.09 | 2.35 | 191 | 9.51 |
| 16 | 1.17.1 | Temurin | 0.07 | 1.96 | 195 | 9.76 |
| 16 | 1.17.1 | Matched | 3.28 | 13.34 | 195 | 9.77 |
| 16 | 1.17.1 | Bloody | 3.28 | 13.51 | 195 | 9.77 |
| 21 | 1.21.11 | Temurin | 0.04 | 1.66 | 195 | 9.76 |
| 21 | 1.21.11 | Matched | 0.08 | 3.51 | 196 | 9.76 |
| 21 | 1.21.11 | Bloody | 0.08 | 3.66 | 195 | 9.76 |
| 25 | 26.4.1 | Temurin | 0.05 | 1.99 | 195 | 9.76 |
| 25 | 26.4.1 | Matched | 0.07 | 3.47 | 195 | 9.76 |
| 25 | 26.4.1 | Bloody | 0.07 | 3.59 | 191 | 9.52 |

## Measurement details

The [runner](../../../benchmarks/minecraft/long_run.py) uses the same server archives, restored snapshots, JVMs, probe, heap limits and affinity as the main study. It rotates launch order across pairings. Linux process CPU time divided by wall time gives the values above. Each window also records process CPU time from the JVM over a slightly longer polling interval. The results must agree within 0.4 logical CPUs.

Linux thread names can be truncated and identical names are grouped. Host CPU utilization includes other processes. Core events count increases in the throttle counters for the four selected cores bracketing the workload, when available. They cannot identify which task was affected. See the [five-configuration diagnostic](../thread-cpu.md) for a separate check on the role of the JVM options.
