# Bloody Java verification

[0.2.0 runtime checks](blood-0.0.30/README.md) · [Minecraft server comparison](blood-0.0.30/minecraft/README.md) · [0.2.0 downloads](https://github.com/ENC4YP7ED/bloody-java/releases/tag/v0.2.0)

| Build | Blood | Evidence |
| --- | --- | --- |
| 0.2.0 | 0.0.30 | [Five JDKs](blood-0.0.30/) · [144 timed server launches](blood-0.0.30/minecraft/) · [Checksums](v0.2.0.sha256) |
| Intermediate build | 0.0.28 | [Rebuild checks](blood-0.0.28/) |
| 0.1.0 | 0.0.23 | [Original release](https://github.com/ENC4YP7ED/bloody-java/releases/tag/v0.1.0) and [checksums](v0.1.0.sha256) |

## Bloody Java 0.1.0 verification

Tested on Linux x86-64 at 2026-12-30T01:22:47+00:00 with the sources at Git revision `3876965e0ce70158e5c3368a062c16aa467780e0`. The table shows the extra Blood reservations observed for 100,000 additional object-and-array pairs. The expected increase is 200,000. The measurements include process startup. The rightmost column is committed heap measured before, during and after a 64 MiB increase in the live set. It excludes native memory.

| JDK | Native binaries | Interpreter | Tiered JIT | C1 | C2 | Committed heap in MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 103 | 200,000 | 200,000 | 200,000 | 200,000 | 15.5 → 116.5 → 15.6 |
| 11 | 72 | 200,002 | 200,006 | 199,998 | 199,996 | 15.5 → 117.1 → 15.6 |
| 16 | 68 | 200,000 | 200,002 | 200,000 | 200,000 | 15.5 → 117.0 → 15.6 |
| 21 | 70 | 200,000 | 200,002 | 200,000 | 200,000 | 15.5 → 117.0 → 15.6 |
| 25 | 71 | 200,000 | 200,002 | 200,000 | 200,000 | 15.5 → 114.8 → 15.6 |

The [source audits](builds.json) covered 321,957 unchanged entries and 121 generated or edited files across five clean checkouts. Each used Blood 0.0.23 with 20 C callbacks and 10 host imports. The build host used GCC 15.2, glibc 2.43 and Python 3.14.4.

The [complete check run](checks.json) records each VM checksum and image manifest, file verification by cached and direct reads, recovery from three kinds of memory exhaustion, promotion decisions, class metadata, code cache, arenas and JNI checks. Each VM ran the same Java 8 JAR and returned checksum 66649344. Direct and mapped slices stayed valid across collection. After the last reference was dropped the buffer pools returned to baseline and libnio reported one 2 MiB mapping and one 2 MiB unmapping.

Two earlier prototype images showed single-bit differences during file checks. One affected a cached read and the other affected a staged copy on disk. The cause remains unknown. Both were excluded. The five clean builds passed cached and direct reads for all 2,082 files and CRC checks for 447 archives.

The [direct-buffer measurements](direct-probe.json) include an earlier Java 11 check that failed during extraction testing. Its two whole-process measurements differed by 8,290,380 bytes for an 8 MiB payload. Even with identical inputs the startup and shutdown totals varied by 115,804 bytes. Five of 24 pairs fell outside the earlier range. The revised test checks the exact live direct pool count and capacity within each JVM and three independent pairs of process-wide Blood counters. The 256 extra buffers now contribute exactly 64 MiB of capacity. All 132 additional probe launches passed. A synthetic missing 256 KiB payload fails the regression test.

The [Java 25 rebuild comparison](rebuild.json) found identical executable code in a clean build and an earlier incremental build. The complete VM files matched after excluding only their embedded UTC build timestamps and GNU build IDs. The packaged VM is the clean build. Both original hashes are recorded.

The [large-heap check](ranges.json) ran each release twice with a 6 GiB ceiling and a 32 MiB starting heap. It checked the actual compressed-reference setting in both runs. This was a virtual reservation test with a small live set.

The [native test](native.json) returned identical counters across 32 runs. Together they covered 1,048,576 concurrent reservations. Each run also checked an overlapping move, a forced allocator refusal with all 4,096 original bytes preserved, 2,121 old-generation sizing cases and activity on all 25 counters.

The [native audit](linkage.json) matched all 13 direct libc call sites in each of the 384 installed native binaries to the host objects. Java 11 and later contained 281 matching copies in JMODs. Each image also ran in a C application that created the VM and attached three threads. Apache Ant 1.10.15 compiled a JAR and launched it in a second JVM on each release. The resulting class file versions were 52, 55, 60, 65 and 69.

The [upstream program results](upstream.json) include source paths, SHA-256 hashes, VM options and exit codes. The six programs passed on all five releases. They test reference handling, enqueue races, phantom references and direct-buffer allocation. The runner executes selected main programs directly. Full jtreg coverage, Java compatibility certification, other operating systems and performance comparisons remain outside this run.

See the [build and test guide](../README.md) and [ownership boundaries](../docs/memory.md). Rebuilt JDKs can differ in timestamps and binary layout. Recheck the new images before using the results for another build.
