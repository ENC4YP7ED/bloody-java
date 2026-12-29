#include "bloody_abi.h"
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <malloc.h>
#include <thread>
#include <vector>
#include <sys/mman.h>
#include <sys/resource.h>

extern "C" void bj_report();
static uint64_t objects, chunks;

extern "C" uint64_t bj_host_visit(uint64_t queue) {
    if (queue == 0) {
        if (!objects) return 0;
        --objects;
    } else {
        assert(queue == 1 && objects == 0);
        if (!chunks) return 0;
        --chunks;
        objects += 7;
    }
    return 1;
}

static void concurrent_heap() {
    constexpr size_t n = 8192;
    constexpr size_t workers = 4;
    std::vector<uint64_t> heap(n * workers);
    uintptr_t base = reinterpret_cast<uintptr_t>(heap.data());
    uintptr_t limit = base + heap.size() * 8;
    uintptr_t top = base;
    auto slot = reinterpret_cast<uintptr_t>(&top);
    assert(bj_reserve(slot, limit, 0, 0) == 0 && top == base);
    assert(bj_reserve(slot, limit, UINT64_MAX, 0) == 0 && top == base);
    assert(bj_reserve(slot, limit, 1, 0) == base && top == base + 8);
    assert(bj_reset(slot, base, limit, base - 8) == 0 && top == base + 8);
    assert(bj_reset(slot, base, limit, limit + 8) == 0 && top == base + 8);
    assert(bj_reset(slot, base, limit, base) == 1 && top == base);
    std::vector<std::thread> threads;
    std::vector<std::vector<uintptr_t>> slots(workers, std::vector<uintptr_t>(n));
    for (size_t t = 0; t < workers; ++t) {
        threads.emplace_back([&, t]() {
            for (auto& p : slots[t]) p = bj_reserve(slot, limit, 1, 1);
        });
    }
    for (auto& thread : threads) thread.join();
    assert(top == limit && !bj_reserve(slot, limit, 1, 1));
    std::vector<uintptr_t> all;
    for (const auto& v : slots) all.insert(all.end(), v.begin(), v.end());
    std::sort(all.begin(), all.end());
    for (size_t i = 0; i < all.size(); ++i) assert(all[i] == base + 8 * i);
}

static void collection() {
    assert(bj_survive(3, 4, 10, 80) && !bj_survive(4, 4, 10, 80));
    assert(!bj_survive(2, 4, 10, 79));
    assert(bj_plan(8, 24, 2) == 24 && bj_plan(8, 23, 2) == 0);
    assert(!bj_plan(UINT64_MAX - 7, UINT64_MAX, 1));
    assert(!bj_plan(24, 8, 1) && !bj_plan(9, 64, 1));
    assert(!bj_plan(8, UINT64_MAX, UINT64_MAX));
    objects = 17;
    chunks = 31;
    assert(bj_drain() == 17 + 31 * 8);
    assert(bj_drain() == 0 && !objects && !chunks);
    uint64_t array[] = {1, 2, 3, 4, 5};
    auto p = reinterpret_cast<uintptr_t>(array);
    assert(bj_move(p + 8, p, 4) == 1);
    assert(array[0] == 2 && array[3] == 5 && array[4] == 5);
    assert(!bj_move(0, p, 1) && !bj_clear(p, UINT64_MAX));
    assert(bj_clear(p, 3) && !array[0] && !array[1] && !array[2] && array[3] == 5);
    const uint64_t order[] = {1, 3, 4, 5, 3, 4, 0};
    for (size_t i = 0; i < 7; ++i) assert(bj_recover(i, 1, 0, 1, 1) == order[i]);
    assert(bj_recover(0, 0, 0, 1, 0) == 2);
    assert(bj_recover(5, 0, 0, 1, 0) == 0);
    assert(bj_recover(0, 1, 1, 1, 1) == 4);
    assert(bj_recover(1, 1, 1, 1, 1) == 0 && bj_recover(0, 1, 1, 0, 0) == 0);
}

static void sizing() {
    uint64_t ages[] = {0, 4, 5, 6, 20};
    auto table = reinterpret_cast<uintptr_t>(ages);
    assert(bj_tenure(table, 5, 0, 5) == 1);
    assert(bj_tenure(table, 5, 4, 5) == 2);
    assert(bj_tenure(table, 5, 9, 5) == 3);
    assert(bj_tenure(table, 5, 35, 5) == 5);
    assert(bj_tenure(table, 5, 9, 2) == 2);
    assert(bj_tenure(table, 5, 9, 0) == 0);
    assert(bj_tenure(table + 1, 5, 9, 3) == 0);
    assert(bj_tenure(UINT64_MAX - 7, 5, 9, 4) == 0);
    assert(bj_allowance(4, 1024) == 4096);
    assert(bj_allowance(0, 4096) == 0 && bj_allowance(2, UINT64_MAX) == 0);
    assert(bj_young(64, 32, 0, 8, 24, 96, 0) == 64);
    assert(bj_young(64, 32, 0, 8, 24, 96, 1) == 32);
    assert(bj_young(64, 32, 1, 8, 24, 96, 0) == 40);
    assert(bj_young(64, 32, 8, 8, 24, 96, 0) == 40);
    assert(bj_young(64, 96, 8, 8, 24, 96, 0) == 96);
    assert(bj_young(64, 0, 8, 8, 24, 96, 0) == 24);
    assert(bj_young(64, UINT64_MAX, 8, 8, 24, 96, 0) == 64);
    assert(bj_young(64, UINT64_MAX - 1, 1, 8, 24, 96, 0) == 64);
    const uint64_t maxima[] = {1024, 1ULL << 48, UINT64_MAX};
    for (auto bound : maxima) {
        const uint64_t samples[] = {0, 1, 100, 511, bound / 2, bound - 1, bound};
        for (auto live : samples) {
            for (unsigned pct = 0; pct <= 100; ++pct) {
                using Wide = unsigned __int128;
                Wide target = pct == 100 ? bound : Wide(live) * 100 / (100 - pct);
                assert(bj_old(live, pct, 64, bound) ==
                       std::clamp<Wide>(target, 64, bound));
            }
        }
    }
}

static void regions() {
    assert(bj_metadata(8, 32, 24) == 32);
    assert(bj_metadata(8, 32, 25) == UINT64_MAX);
    assert(bj_metadata(0, 0, 0) == 0);
    assert(bj_metadata(8, 7, 0) == UINT64_MAX);
    assert(bj_metadata(0, UINT64_MAX, 1) == UINT64_MAX);
    assert(bj_code(120, 8, 128) == 1 && bj_code(121, 8, 128) == 2);
    assert(!bj_code(1, 1, 0) && !bj_code(UINT64_MAX, 1, 64));
    assert(!bj_code(UINT64_MAX - 10, 1, 64) && !bj_code(1ULL << 31, 0, 1));
    assert(bj_code_end(4, 8, 4) == 8 && !bj_code_end(4, 8, 5));
    assert(!bj_code_end(UINT64_MAX, UINT64_MAX, 1));
    assert(bj_fit(3, 3, 3) == 2 && bj_fit(3, 4, 5) == 1);
    assert(!bj_fit(3, 5, 5) && !bj_fit(3, 2, 4));
    assert(bj_arena(32, 64, 32) == 64 && bj_arena(32, 64, 0) == 32);
    assert(!bj_arena(32, 64, UINT64_MAX) && !bj_arena(64, 63, 1));
    assert(bj_tail(64, 48, 16) && !bj_tail(64, 48, 15));
    assert(!bj_tail(64, 65, UINT64_MAX) && !bj_tail(0, 0, 0));
}

static void allocator_refusal() {
    // Force libc to refuse a valid request that passes the overflow check.
    // The soft limit applies only to this short-lived test process.
    auto* before = static_cast<unsigned char*>(malloc(4096));
    assert(before);
    memset(before, 0x5a, 4096);
    struct rlimit original;
    assert(getrlimit(RLIMIT_AS, &original) == 0);
    struct rlimit bounded = original;
    bounded.rlim_cur = std::min<rlim_t>(original.rlim_cur, 128U << 20);
    assert(setrlimit(RLIMIT_AS, &bounded) == 0);
    errno = 0;
    void* after = realloc(before, 256U << 20);
    int error = errno;
    assert(setrlimit(RLIMIT_AS, &original) == 0);
    assert(after == nullptr && error == ENOMEM);
    for (size_t i = 0; i < 4096; ++i) assert(before[i] == 0x5a);
    free(before);
}

static void native_memory() {
    allocator_refusal();
    errno = EDOM;
    free(nullptr);
    assert(errno == EDOM);
    char* complete = strdup("bloody java");
    assert(complete && strcmp(complete, "bloody java") == 0);
    char* short_copy = strndup(complete, 6);
    assert(short_copy && strcmp(short_copy, "bloody") == 0);
    free(complete);
    free(short_copy);
    int trimmed = malloc_trim(0);
    assert(trimmed == 0 || trimmed == 1);
    auto ptr = reinterpret_cast<unsigned char*>(calloc(42, 16));
    assert(ptr && ptr[0] == 0 && ptr[671] == 0);
    ptr[671] = 123;
    errno = 0;
    assert(!bj_native(2, reinterpret_cast<uintptr_t>(ptr), UINT64_MAX, 0));
    assert(errno == ENOMEM && ptr[671] == 123);
    assert(!bj_native(1, 0, 3, UINT64_MAX));
    auto larger = reinterpret_cast<unsigned char*>(realloc(ptr, 4096));
    assert(larger && larger[671] == 123);
    free(larger);
    void* aligned = nullptr;
    assert(posix_memalign(&aligned, 128, 4096) == 0);
    assert((reinterpret_cast<uintptr_t>(aligned) & 127) == 0);
    free(aligned);
    int sentinel = 0;
    aligned = &sentinel;
    assert(posix_memalign(&aligned, 7, 4096) == EINVAL && aligned == &sentinel);
    assert(bj_native(4, reinterpret_cast<uintptr_t>(&aligned), UINT64_MAX, 128) == ENOMEM);
    assert(aligned == &sentinel);
    for (void* block : {aligned_alloc(256, 4096), memalign(256, 4096)}) {
        assert(block && (reinterpret_cast<uintptr_t>(block) & 255) == 0);
        free(block);
    }
    void* page = mmap(nullptr, 4096, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    assert(page != MAP_FAILED && mprotect(page, 4096, PROT_READ | PROT_WRITE) == 0);
    memset(page, 0x7f, 4096);
    assert(madvise(page, 4096, MADV_DONTNEED) == 0);
    assert(*reinterpret_cast<volatile char*>(page) == 0);
    assert(munmap(page, 4096) == 0);
    void* wide = mmap64(nullptr, 4096, PROT_READ, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    assert(wide != MAP_FAILED && *static_cast<const unsigned char*>(wide) == 0);
    assert(munmap(wide, 4096) == 0);
    errno = 0;
    assert(mmap(nullptr, 0, PROT_READ, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0) == MAP_FAILED);
    assert(errno == EINVAL);
}

int main() {
    concurrent_heap();
    collection();
    sizing();
    regions();
    native_memory();
    bj_report();
    puts("PASS native ABI, 32768 unique reservations, tracing, GC policy, storage, pages");
}
