# Bloody Java

Five complete OpenJDKs with a memory manager written in [Blood](https://github.com/anomalyco/blood). Existing Java classes and JARs run unchanged. The memory code is linked into each JDK, so launching its `bin/java` directly works too.

**[Download 0.2.0 for Linux x86-64](https://github.com/ENC4YP7ED/bloody-java/releases/download/v0.2.0/bloody-java-0.2.0-linux-x86_64.tar.gz)** · [All release files](https://github.com/ENC4YP7ED/bloody-java/releases/tag/v0.2.0) · [Verification](verification/blood-0.0.30/) · [Minecraft results](verification/blood-0.0.30/minecraft/)

Version 0.2.0 uses [Blood 0.0.30](https://github.com/anomalyco/blood/releases/tag/v0.0.30). The [0.1.0 release](https://github.com/ENC4YP7ED/bloody-java/releases/tag/v0.1.0) used Blood 0.0.23. The [0.0.28 comparison build](verification/blood-0.0.28/) remains available as a historical test record.

This experimental build uses Serial GC with TLABs disabled. Try the demo before changing a launcher profile. No system Java setting needs to change.

| Selector | OpenJDK release |
| --- | --- |
| `8` | 8u514 b01 |
| `11` | 11.0.33.1+1 |
| `16` | 16.0.2+7 |
| `21` | 21.0.13.1+2 |
| `25` | 25.0.5.1+2 |

The binaries target **Linux x86-64**. The build host runs Ubuntu 26.04 with glibc 2.43. All five VMs reference glibc symbols up to 2.38. The complete **Java 21** JDK also uses glibc 2.42 symbols in `lib/lible.so`, the terminal library in `jdk.internal.le`. The other four JDKs reference symbols up to 2.38. These are observed symbol versions. Compatibility with other distributions is untested.

## Run

Place the [Linux kit](https://github.com/ENC4YP7ED/bloody-java/releases/download/v0.2.0/bloody-java-0.2.0-linux-x86_64.tar.gz) and [SHA256SUMS](https://github.com/ENC4YP7ED/bloody-java/releases/download/v0.2.0/SHA256SUMS) in an empty directory. Check for an OK result before extracting.

```bash
sha256sum --check --ignore-missing SHA256SUMS
tar -xzf bloody-java-0.2.0-linux-x86_64.tar.gz
cd bloody-java
```

For a source checkout, [build the JDKs](#build-from-source) first. Inside the kit or the built checkout, run the launcher directly.

```bash
./bloody-java --list
./bloody-java 8 --demo
./bloody-java --stats 25 --demo
./bloody-java 21 -Xmx2g -jar app.jar
./bloody-java 11 --tool javac Main.java
./bloody-java 11 Main
```

Java 25 is the default. The demo cycles through 64 MiB of arrays on a 32 MiB heap and checks the surviving data and a direct buffer. Every version should print checksum **66649344**. No separate Blood installation, Java agent, preload library or network connection is needed to run the kit.

For an IDE, use the directory printed by `./bloody-java 16 --home` as the JDK home. For a launcher that asks for an executable, use `bin/java` inside that directory. A shell example follows.

```bash
JAVA_HOME="$(./bloody-java 16 --home)"
"$JAVA_HOME/bin/java" -version
```

Set `BLOODY_JAVA_ROOT` to an alternate directory containing `jdk-8`, `jdk-11`, etc. The launcher leaves the system Java selection unchanged.

## What Blood handles

- Placement of ordinary Java objects and arrays in the serial heap, including atomic allocation under contention and clearing new storage.
- Collection work queues, survivor selection, promotion thresholds, compaction destinations, object relocation, generation sizing and the actions taken after an allocation fails.
- Class metadata placement inside Metaspace chunks, code-cache segment sizing and free-block selection, plus HotSpot arena placement, in-place resizing and last-block release checks.
- Direct calls from HotSpot and the shipped JDK binaries to the [wrapped native allocation and page APIs](native/wrap.txt). This includes direct buffers, native reallocation and NIO file mappings.

**The boundary matters.** HotSpot still supplies Serial GC's safepoints, root discovery, object layouts, barriers, reference processing and pointer repairs. It owns the region structures, synchronization, class unloading and thread lifecycle. The native adapter uses libc and the kernel for the underlying storage, copies and page operations. Private allocations inside external JNI libraries, the dynamic loader, libc internals and unrelated processes stay outside Blood's control. The JIT can eliminate allocations entirely.

The builds use **Serial GC with thread-local allocation buffers disabled** so materialized heap allocations reach Blood. Remove competing collector flags and `-XX:+UseTLAB` from existing launch profiles. Full collections stop application threads. Allocation-heavy or multithreaded workloads can be slower. This is an experimental runtime, with no TCK certification or performance guarantee.

## Minecraft benchmark

**Stock Temurin used less time per tick in all eight comparisons.** Bloody Java used 30.8% to 52.2% less resident memory in the paired results. When Temurin also used Serial GC with thread-local allocation buffers disabled, Bloody Java's memory difference ranged from 0.6% lower to 3.1% higher. Most of the memory saving was reproducible with JVM flags alone.

The [full results](verification/blood-0.0.30/minecraft/) include a matched Temurin control using Serial GC without TLABs, p95 latency, startup, CPU time, memory, GC activity and uncapped sprints. There were 144 timed launches across eight pairings, plus eight separate allocator checks. [Download the interactive report](https://github.com/ENC4YP7ED/bloody-java/releases/download/v0.2.0/bloody-java-0.2.0-minecraft.html) and open it locally, or [reproduce the workload](benchmarks/minecraft/).

| Java | Minecraft | Stock ms | Bloody ms | Tick Δ | Stock MiB | Bloody MiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 8 | 1.16.5 | 1.50 | 6.50 | +333.8% | 1073 | 728 |
| 11 | 1.16.5 | 1.68 | 6.47 | +295.1% | 1428 | 707 |
| 16 | 1.16.5 | 1.66 | 5.00 | +211.2% | 1465 | 699 |
| 21 | 1.16.5 | 1.53 | 4.14 | +167.3% | 1396 | 702 |
| 25 | 1.16.5 | 1.52 | 4.04 | +176.5% | 1361 | 722 |
| 16 | 1.17.1 | 2.73 | 11.63 | +325.6% | 1971 | 1168 |
| 21 | 1.21.11 | 1.89 | 4.56 | +144.1% | 939 | 649 |
| 25 | 26.4.1 | 1.76 | 4.32 | +141.9% | 1035 | 707 |

Stock uses Temurin defaults. Times are median run averages in milliseconds per tick. The delta is the median of six paired changes. Memory is median process RSS. All modes ran on the same host with the same four CPUs, 1–2 GiB heap and restored world per server version. The workload used 128 armor stands and 1,024 block changes per tick. No players joined.

Against matched Temurin, Bloody Java used 3.0% to 20.1% less time per tick in the six comparisons on 1.16.5 and 1.17.1. It took 4.1% longer on 1.21.11 and 15.7% longer on 26.4.1. These paired medians include any differences in the JDK builds. Some individual runs went the other way.

**Use stock Temurin for the fastest ticks in this workload.** On Java 25 with 26.4.1, all three runtimes reached a median of 20 TPS with the cap in place. A separate 2,000-tick sprint measured throughput without that cap.

| Java 25 on Minecraft 26.4.1 | Normal TPS | ms per tick | RSS in MiB | Uncapped TPS |
| --- | ---: | ---: | ---: | ---: |
| Temurin defaults | 20.0 | 1.76 | 1035 | 819.0 |
| Temurin with Serial GC, TLABs disabled | 20.0 | 3.62 | 698 | 309.5 |
| Bloody Java | 20.0 | 4.32 | 707 | 249.5 |

On 26.4.1, Bloody Java used 0.9% more memory and delivered 16.4% fewer uncapped ticks per second than matched Temurin in the paired comparison.

The machine was shared. Four measured intervals may have overlapped thermal throttling. No sprint did. One Temurin tick took 6.73 seconds and one Bloody Java tick took 75 ms. Both launches remain in the results. A separate repeat of the two three-runtime blocks found no ticks over 50 ms among 3,572 samples. Leaving out any one round preserves the direction of the stock comparisons for tick time, memory and sprint throughput.

The [three-minute follow-up](verification/blood-0.0.30/long/) used one fresh process per mode and pairing. On Minecraft 1.16.5 all five Bloody Java runs averaged more than three logical CPUs in the first 30 seconds. In the last ten seconds, Java 8, 21 and 25 used less than 0.1 each. Java 11 and 16 still used more than three. The short trials capture early server activity and cannot predict long-term CPU use.

[Host conditions](verification/blood-0.0.30/) · [Round sensitivity](verification/blood-0.0.30/sensitivity.md) · [Outliers and repeats](verification/blood-0.0.30/repeat.md) · [CPU diagnostic](verification/blood-0.0.30/thread-cpu.md)

## Observe and verify

Run `python3 benchmarks/minecraft/check_release.py` from the 0.2.0 checkout or extracted kit to verify the server data and regenerate the reports in memory. It needs no server download.

The [0.2.0 verification report](verification/blood-0.0.30/) links the measurements to the five VM and image hashes.

`--stats` emits one `BLOODY_JAVA` line on normal VM exit. `--stats=all` adds per-library and launcher reports. The counters are off by default. For direct invocation, set `BLOODY_JAVA_STATS=1` and optionally `BLOODY_JAVA_COMPONENTS=1`. See the [implementation and counter guide](docs/memory.md) for units and interpretation.

```bash
./check
./check --report results.json 8 21
./check --direct --report disk-verified.json
```

The check suite requires Python 3.12+, GCC, Bash and GNU core utilities. It verifies the file inventory, archive CRCs and module images. It compares every native binary in the JMODs with the installed copy. Runtime probes cover launcher behavior, interpreter and C1/C2 allocation counts, JNI references, class loading and unloading, concurrent heap pressure, compaction, heap resizing, native buffers and recovery from heap, Metaspace and direct-memory exhaustion. It also exercises virtual threads on 21 and 25 and foreign arenas and compact headers on 25. The optional `--direct` pass requires a filesystem that supports Linux direct I/O. It independently compares disk reads with SHA-256 manifests.

The same Java 8 JAR runs on each full JDK, the bundled Java 8 JRE and small modular runtimes built by `jlink`. The suite creates a private class-data archive on each release and checks the JAR with sharing both on and off. These tests need temporary space. A C application also starts `libjvm` directly through the JNI Invocation API, attaches three native threads and verifies a shared array across collections.

Six additional upstream regression programs can run directly from a local checkout containing the relevant revision from `versions.lock`.

```bash
python3 tools/upstream-test.py 21 /path/to/jdk21u --report upstream-21.json
```

The upstream runner compiles unchanged test sources, applies the relevant VM options and records the source hashes. This is a focused selection of individual programs. It does not run the full jtreg suite.

For an offline application test, run `tools/ant-test.sh` with Apache Ant installed. Set `ANT_LIB` if `ant.jar` and `ant-launcher.jar` are outside `/usr/share/java`. Ant compiles and packages the demo separately on each JDK. The script checks the bytecode version, the child application's result and Blood activity in both VMs.

On a host with enough virtual address space, `python3 tools/large-heap-test.py` exercises a 6 GiB heap ceiling with compressed references both enabled and disabled. It starts at 32 MiB and checks the actual pointer mode, maximum heap and committed heap. This tests wide address ranges with a small live set.

## Build from source

The build uses [pinned OpenJDK tags and revisions](versions.lock) and Blood 0.0.30. It requires a Linux x86-64 toolchain with Python 3.12+, GCC/G++, GNU make, binutils, Git, Bash, Autoconf, zip, unzip, CUPS headers including raster support, FreeType, fontconfig, ALSA and the X11 development headers. The [OpenJDK build guide](https://github.com/openjdk/jdk25u/blob/d748fac9683a445a8d76c40f132a83604df82efb/doc/building.md) covers the platform packages.

```bash
./build --fetch-tools 21
./build --fetch-tools 8 11 16 25
```

Running `./build --fetch-tools` without selectors builds all five in sequence. Git retrieves the upstream source. The optional tool fetch uses curl for missing [size- and SHA-256-pinned toolchains](toolchains.lock) and the configured Ubuntu package repositories for missing CUPS headers. All downloads and extracted tools stay in private scratch space. There is no system package installation.

To provide tools locally, set `BLOOD` to a Blood 0.0.30 executable, `BOOT_JDK_8`, `BOOT_JDK_11`, `BOOT_JDK_16`, `BOOT_JDK_21` or `BOOT_JDK_25` to the corresponding bootstrap JDK home, and `CUPS_ROOT` to the prefix containing `include/cups`. Omit `--fetch-tools`. The build still needs access to the pinned source repositories.

Use `--work` for a scratch directory without spaces, `--jobs` for compile parallelism (default 2) and `--output` for a fresh image directory. Existing images are refused. Budget at least 18 GiB of free build space. On moon the build uses the mounted sdb data drive, requires 125 GiB free before starting and reserves 110 GiB while compiling. Elsewhere the defaults are `build-work` and `dist`. Each release uses a private checkout and is published only after relocation and verification.

To package a clean Git checkout, verify all five images together and give the packager the resulting report. It checks each VM, source revision, counter set and file manifest against the report. On filesystems without direct I/O, omit `--direct` in both commands.

```bash
./check --direct --report /path/to/checks.json
python3 tools/bundle.py --direct --checks /path/to/checks.json --output /path/to/empty-directory
```

The [full source archive](https://github.com/ENC4YP7ED/bloody-java/releases/download/v0.2.0/bloody-java-0.2.0-full-source.tar) includes the five pinned OpenJDK repositories and the 0.2.0 source. See [distribution and rebuilding](DISTRIBUTION.md) for a local-source build, modifications and license notices.

Olivia
