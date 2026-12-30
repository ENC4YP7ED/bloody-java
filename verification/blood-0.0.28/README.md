# Bloody Java rebuilt with Blood 0.0.28

On 30 December 2026 the five pinned OpenJDKs were rebuilt on Linux x86-64. The build used the published Blood 0.0.28 toolchain and the sources in this checkout. The OpenJDK tags and revisions are unchanged. This is a local rebuild. The previous published downloads and their verification files still refer to Blood 0.0.23.

The [complete checks](checks.json) include interpreter, tiered, C1 and C2 runs. Each count below measures the extra successful Blood reservations for 100,000 additional object-and-array pairs. Startup allocations can vary.

| JDK | Binaries | Interpreter | Tiered JIT | C1 | C2 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 8 | 103 | 200,000 | 200,000 | 200,000 | 200,000 |
| 11 | 72 | 199,998 | 200,002 | 199,998 | 199,999 |
| 16 | 68 | 200,000 | 200,002 | 200,000 | 200,000 |
| 21 | 70 | 200,000 | 200,002 | 200,000 | 200,000 |
| 25 | 71 | 200,000 | 200,002 | 200,000 | 200,000 |

The native test observed 32,768 unique reservations. All 13 build safety tests passed. The five images passed cached and direct reads of 2,082 files and CRC checks of 447 archives. Each passed recovery from heap, direct and metadata exhaustion, JNI checks, embedded VM launches, a shared Java 8 JAR and an offline Ant build on that JDK.

[Binary linkage](linkage.json) covers all 384 native binaries. The full JDK 21 references glibc 2.42. All five VMs reference up to 2.38. The [large heap tests](ranges.json) used a 6 GiB ceiling with compressed references both enabled and disabled. This checks addressing with a small live set.

The [30 upstream checks](upstream.json) ran six reference and direct buffer programs on each rebuilt VM. The pinned source hashes and flags matched the historical run. These are selected tests, outside the jtreg harness.

Use the default Serial collector and keep TLABs disabled. HotSpot still owns VM layout, barriers, object traversal, safepoints and relocation. The build is experimental. No other hardware or operating system was tested.
