// Linux x86-64 primitives for Blood. Built outside the HotSpot precompiled
// headers so that link-time wrappers have the original libc signatures.
#include "bloody_abi.h"
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <malloc.h>
#ifdef BLOODY_COMPONENT
#include <dlfcn.h>
#endif
#include <sys/mman.h>
#include <sys/types.h>

using Word = uint64_t;
static_assert(sizeof(void*) == sizeof(Word) && sizeof(off_t) == 8, "LP64 required");
// A cursor is a HeapWord* field in the VM. Never reinterpret the *contents* of
// the Java heap as a C++ object. GNU may_alias covers the pointer slot itself.
using Slot = Word __attribute__((__may_alias__));

namespace {
struct Counter {
    Word calls;
    Word total;
};
constexpr const char* names[] = {
    "serial", "concurrent", "miss", "reset", "survivor", "promote",
    "plan", "trace", "move", "clear", "pressure", "malloc", "realloc",
    "free", "map", "protect", "unmap", "advise", "tenure", "young", "old", "trim",
    "metadata", "code", "arena"
};
constexpr size_t events = sizeof(names) / sizeof(*names);
Counter counters[events];
bool stats;

__attribute__((constructor)) void enable_statistics() {
    const char* value = getenv("BLOODY_JAVA_STATS");
    stats = value && strcmp(value, "1") == 0;
#ifdef BLOODY_COMPONENT
    const char* all = getenv("BLOODY_JAVA_COMPONENTS");
    stats = stats && all && strcmp(all, "1") == 0;
#endif
}
}  // namespace

extern "C" {

void bj_host_stat(Word event, Word amount) {
    if (!stats) return;
    if (event >= events) __builtin_trap();
    __atomic_fetch_add(&counters[event].calls, 1, __ATOMIC_RELAXED);
    __atomic_fetch_add(&counters[event].total, amount, __ATOMIC_RELAXED);
}

// Called explicitly at VM shutdown, while standard streams are still intact.
#ifdef BLOODY_COMPONENT
__attribute__((destructor))
#endif
void bj_report() {
    if (!stats) return;
    char line[2048];
    size_t off = 0;
    for (size_t i = 0; i < events; ++i) {
        const auto calls = __atomic_load_n(&counters[i].calls, __ATOMIC_RELAXED);
        const auto total = __atomic_load_n(&counters[i].total, __ATOMIC_RELAXED);
        int n = snprintf(line + off, sizeof(line) - off, " %s=%lu/%lu", names[i], calls, total);
        if (n <= 0 || static_cast<size_t>(n) >= sizeof(line) - off) __builtin_trap();
        off += n;
    }
#ifdef BLOODY_COMPONENT
    // Keep counters local to each library. Some, including the launcher, run
    // before libjvm is mapped. Do not depend on JVM symbols in that interval.
    Dl_info info{};
    if (!dladdr(reinterpret_cast<const void*>(&bj_report), &info) || !info.dli_fname)
        return;
    const char* base = strrchr(info.dli_fname, '/');
    fprintf(stderr, "BLOODY_COMPONENT %s%s\n", base ? base + 1 : info.dli_fname, line);
#else
    fprintf(stderr, "BLOODY_JAVA%s\n", line);
#endif
}

Word bj_host_load(Word slot) {
    return __atomic_load_n(reinterpret_cast<Slot*>(slot), __ATOMIC_ACQUIRE);
}

Word bj_host_publish(Word slot, Word old, Word next) {
    __atomic_compare_exchange_n(reinterpret_cast<Slot*>(slot), &old, next, false,
                                __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST);
    return old;
}

void bj_host_store(Word slot, Word next) {
    __atomic_store_n(reinterpret_cast<Slot*>(slot), next, __ATOMIC_RELEASE);
}

void bj_host_move(Word src, Word dest, Word bytes) {
    memmove(reinterpret_cast<void*>(dest), reinterpret_cast<const void*>(src), bytes);
}

void bj_host_zero(Word dest, Word bytes) {
    memset(reinterpret_cast<void*>(dest), 0, bytes);
}

void bj_host_nomem() { errno = ENOMEM; }

// --wrap applies to direct references in each linked JDK component.
// __real_* goes straight to the original ABI without recursing.
void* __real_malloc(size_t);
void* __real_calloc(size_t, size_t);
void* __real_realloc(void*, size_t);
void __real_free(void*);
int __real_posix_memalign(void**, size_t, size_t);
void* __real_aligned_alloc(size_t, size_t);
void* __real_memalign(size_t, size_t);
int __real_malloc_trim(size_t);

Word bj_host_native(Word op, Word arg, Word size, Word extra) {
    switch (op) {
        case 0: return reinterpret_cast<Word>(__real_malloc(size));
        case 1: return reinterpret_cast<Word>(__real_calloc(extra, size));
        case 2: return reinterpret_cast<Word>(__real_realloc(reinterpret_cast<void*>(arg), size));
        case 3: __real_free(reinterpret_cast<void*>(arg)); return 0;
        case 4: return __real_posix_memalign(reinterpret_cast<void**>(arg), extra, size);
        case 5: return reinterpret_cast<Word>(__real_aligned_alloc(extra, size));
        case 6: return reinterpret_cast<Word>(__real_memalign(extra, size));
        case 7: return __real_malloc_trim(size);
        default: __builtin_trap();
    }
}

void* __wrap_malloc(size_t size) {
    return reinterpret_cast<void*>(bj_native(0, 0, size, 0));
}
void* __wrap_calloc(size_t count, size_t size) {
    return reinterpret_cast<void*>(bj_native(1, 0, size, count));
}
void* __wrap_realloc(void* ptr, size_t size) {
    return reinterpret_cast<void*>(bj_native(2, reinterpret_cast<Word>(ptr), size, 0));
}
void __wrap_free(void* ptr) {
    bj_native(3, reinterpret_cast<Word>(ptr), 0, 0);
}
int __wrap_posix_memalign(void** ptr, size_t alignment, size_t size) {
    return static_cast<int>(bj_native(4, reinterpret_cast<Word>(ptr), size, alignment));
}
void* __wrap_aligned_alloc(size_t alignment, size_t size) {
    return reinterpret_cast<void*>(bj_native(5, 0, size, alignment));
}
void* __wrap_memalign(size_t alignment, size_t size) {
    return reinterpret_cast<void*>(bj_native(6, 0, size, alignment));
}
int __wrap_malloc_trim(size_t padding) {
    return static_cast<int>(bj_native(7, 0, padding, 0));
}

// libc's internal call to malloc from strdup is invisible to the linker.
// Allocate the result through Blood and preserve the original free() ABI.
static char* duplicate_bytes(const char* source, size_t count) {
    if (count == SIZE_MAX) { errno = ENOMEM; return nullptr; }
    auto* result = static_cast<char*>(__wrap_malloc(count + 1));
    if (result != nullptr) {
        memcpy(result, source, count);
        result[count] = 0;
    }
    return result;
}
char* __wrap_strdup(const char* source) {
    return duplicate_bytes(source, strlen(source));
}
char* __wrap_strndup(const char* source, size_t limit) {
    return duplicate_bytes(source, strnlen(source, limit));
}

void* __real_mmap(void*, size_t, int, int, int, off_t);
void* __real_mmap64(void*, size_t, int, int, int, off64_t);
int __real_mprotect(void*, size_t, int);
int __real_munmap(void*, size_t);
int __real_madvise(void*, size_t, int);

Word bj_host_pages(Word op, Word addr, Word bytes, Word arg, Word flags, Word fd, Word offset) {
    void* p = reinterpret_cast<void*>(addr);
    switch (op) {
        case 0: return reinterpret_cast<Word>(__real_mmap(p, bytes, arg, flags, fd, offset));
        case 1: return reinterpret_cast<Word>(__real_mmap64(p, bytes, arg, flags, fd, offset));
        case 2: return __real_mprotect(p, bytes, arg);
        case 3: return __real_munmap(p, bytes);
        case 4: return __real_madvise(p, bytes, arg);
        default: __builtin_trap();
    }
}
void* __wrap_mmap(void* p, size_t size, int prot, int flags, int fd, off_t off) {
    return reinterpret_cast<void*>(bj_pages(0, reinterpret_cast<Word>(p), size, prot, flags, fd, off));
}
void* __wrap_mmap64(void* p, size_t size, int prot, int flags, int fd, off64_t off) {
    return reinterpret_cast<void*>(bj_pages(1, reinterpret_cast<Word>(p), size, prot, flags, fd, off));
}
int __wrap_mprotect(void* p, size_t size, int prot) {
    return static_cast<int>(bj_pages(2, reinterpret_cast<Word>(p), size, prot, 0, 0, 0));
}
int __wrap_munmap(void* p, size_t size) {
    return static_cast<int>(bj_pages(3, reinterpret_cast<Word>(p), size, 0, 0, 0, 0));
}
int __wrap_madvise(void* p, size_t size, int advice) {
    return static_cast<int>(bj_pages(4, reinterpret_cast<Word>(p), size, advice, 0, 0, 0));
}
}  // extern "C"
