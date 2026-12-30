# Memory ownership in Bloody Java

## From bytecode to memory

A normal `new` or array allocation goes through HotSpot's size and class checks. Each VM disables TLABs, and the older adapters also disable the direct contiguous-heap fast path. For a materialized object, Blood checks the aligned word count against the remaining space **before** multiplying by eight. It publishes the new cursor with compare-and-swap in eden, retrying against the observed cursor on contention. At a safepoint or under the heap lock it can store the cursor directly.

On a miss, the VM enters its allocation slow path. Blood chooses the sequence of collection, allocation retry, expansion and last-resort compaction. HotSpot enforces the safepoint and JNI constraints. A terminal failure returns to the VM's standard Java exception path.

For young collections, Blood computes the promotion threshold from the actual survivor age histogram. It chooses whether each copied object fits the destination survivor space. For a full collection, Blood drains normal marking work before each large-array chunk. HotSpot visits references according to the object's type. Blood computes destination bounds, handles overlapping moves and commits the live prefix. The VM maintains forwarding headers, adjusts pointers and updates remembered sets. Blood also computes the young generation target and the old generation capacity bounds. HotSpot applies the requested changes under its heap lock and retains its gradual shrink behavior.

The Blood sources cover [allocation and collection](../blood/src/memory.blood), [sizing and tenuring](../blood/src/policy.blood), [VM regions](../blood/src/regions.blood) and [native allocation and mapping](../blood/src/native.blood). The [adapter generator](../tools/integrate.py) accounts for release-specific source layouts. Running it with `--check` compares the generated patch and object files without writing.

## Inside reserved regions

A compiler can place thousands of small objects in a scratch region after obtaining a single underlying allocation. The [region adapters](../tools/regions.py) call Blood again inside that region.

- A Metaspace chunk in Java 8 or 11 stores its top as a pointer. Blood works in word offsets from the bottom. Java 16 and later supply the used and committed word counts, which can be smaller than the reserved range.
- The code heap asks Blood to round a compiled body plus its header to whole segments, select exact or better-fitting free blocks and bound new placements by the committed segment count. HotSpot updates the segment map and free-list links. Java 8 also retains its separate reserve for critical compilations.
- Each thread's arena supplies a byte cursor and a limit. Blood checks the remaining range, identifies the last allocation for in-place release or resize, and hands an exhausted arena back to the VM to acquire a new chunk. HotSpot still owns resource marks, chunk lists and lock ordering.

## Native calls

[The compiler step](../tools/kernel.py) checks the scalar ABI, keeps the compiler's C callbacks and rejects unexpected imports, TLS sections and dynamic initialization in the Blood object. Each shipped native component gets its own copy of the memory entry points it needs. This works even before libjvm is loaded. The [host adapter](../native/host.cpp) provides atomics, VM work items, memory operations and OS calls.

GNU link-time wrapping covers direct references to malloc, calloc, realloc, free, aligned allocation, string duplication, trimming, mmap and mmap64, mprotect, munmap and madvise. Blood checks requests and dispatches to ABI-compatible primitives. For example, a failed resize leaves the old allocation intact. Native addresses stay compatible with ordinary JNI and C ownership rules. JNI code using NewByteArray enters the managed allocator. A private malloc inside an external shared object does not enter it.

The [linkage audit](../tools/audit-linkage.py) checks more than the presence of the adapter. Run it with the native object directory built by the same compiler and options as the JDKs.

```bash
tools/native.sh /path/to/private-output
python3 tools/audit-linkage.py /path/to/private-output --report linkage.json
```

In each ELF file the direct calls and jumps from `.text` to the 13 libc primitives must match the layout of the adapter's `__real_*` relocations. The comparison uses offsets relative to the first call, so linking at a different address is harmless. An extra direct `malloc` call or a direct reference to libc's `strdup` fails the audit. It reports the highest versioned glibc symbol for the VM, the highest for the whole JDK and the files responsible for that result. This static check targets the GNU x86-64 build. It cannot see indirect calls through runtime-resolved addresses, prove that a call executed or cover external libraries.

## Interpret the counters

Each field uses `calls/total`. All values are per process or per native component. A field such as `concurrent=200000/7200000` means 200,000 successful concurrent reservations occupying 7,200,000 bytes cumulatively. It does not measure live heap, unique objects, peak usage or resident memory.

| Fields | Meaning of total |
| --- | --- |
| `serial`, `concurrent` | Bytes successfully reserved under the heap lock or with atomic publication |
| `miss`, `pressure` | Failed space checks and allocation-recovery sequences |
| `reset` | Sum of live-prefix lengths after space resets |
| `survivor`, `promote` | Decisions to copy to a survivor space or attempt promotion |
| `tenure` | Sum of selected age thresholds |
| `young`, `old` | Sum of desired young sizes and old capacity bounds in bytes |
| `plan`, `move`, `clear` | Bytes planned for compaction, actually moved, or cleared |
| `trace` | Marking work items drained across nonempty passes |
| `malloc`, `realloc` | Bytes requested through native allocation and resizing after size checks |
| `free`, `trim` | Non-null frees and requested allocator padding in bytes, respectively |
| `map`, `protect`, `unmap`, `advise` | Requested byte ranges for the corresponding OS calls |
| `metadata` | Bytes placed through Metaspace chunk cursors |
| `code` | Code requests including header and segment rounding, before minimum-block padding |
| `arena` | Bytes placed or resized within HotSpot arenas |

Native request counts include operations the OS or allocator can decline. Several operations can touch the same memory. Adding the byte totals across fields double-counts storage. A forced process kill can prevent shutdown diagnostics.

## How to verify a change

1. Build the native object with `tools/native.sh /path/to/private-output` and run `tools/check-native.sh /path/to/private-output`. These tests check cursor contention, overflow, exact-fit decisions, sizing boundaries, tracing order, overlapping compaction and native ABI behavior. A temporary soft address-space limit in the test process forces libc to reject a resize, then the test checks every original byte. The build requires activity on all 25 counters and exactly 32,768 concurrent reservations.
2. Run `./build --fetch-tools` for the affected releases. The source audit verifies tracked upstream blobs and the exact generated adapter bytes against the locked revision.
3. Run `./check --report result.json`. The differential test increases a workload by 100,000 iterations. Each iteration retains one object and one byte array. Both interpreted and compiled runs must observe about 200,000 extra reservations, with bounded startup noise. Direct buffers and native resizing have separate byte-delta tests. For direct buffers, `NativeCount` checks the exact increase in pool count and capacity within each JVM. The runner compares three fixed pairs of 8 and 264 buffers, each 256 KiB. Blood's process-wide native allocation total also includes startup and shutdown. Every difference must land within one buffer of 64 MiB and the median within half a buffer. All three measurements are retained in the report.
4. Verify the same Java 8 JAR and native JNI consumer on all five releases. The suite checks global and weak references, primitive-array critical sections, native-created arrays, 96 unloadable classes, object graphs, reference queues, identity hashes, resizing and recovery after memory exhaustion. A separate probe compares 4 and 68 isolated class loaders, checks the compilation log for every payload method, and measures the additional metadata, code and arena activity. The NIO probe holds only a slice of each direct and mapped buffer through a collection. It then drops both slices, waits for both buffer pools to return to baseline and requires matching 2 MiB map and unmap calls through Blood in libnio.
5. Extract the kit to a fresh directory, check its SHA256SUMS, then rerun the suite there. This catches accidental dependencies on the original checkout and paths containing whitespace.
