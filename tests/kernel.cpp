#include "bloody_abi.h"
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>
#include <vector>
#include <sys/mman.h>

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

static void native_memory() {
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
    assert(posix_memalign(&aligned, 7, 4096) == EINVAL);
    void* page = mmap(nullptr, 4096, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    assert(page != MAP_FAILED && mprotect(page, 4096, PROT_READ | PROT_WRITE) == 0);
    memset(page, 0x7f, 4096);
    assert(madvise(page, 4096, MADV_DONTNEED) == 0);
    assert(*reinterpret_cast<volatile char*>(page) == 0);
    assert(munmap(page, 4096) == 0);
    errno = 0;
    assert(mmap(nullptr, 0, PROT_READ, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0) == MAP_FAILED);
    assert(errno == EINVAL);
}

int main() {
    concurrent_heap();
    collection();
    native_memory();
    bj_report();
    puts("PASS native ABI, 32768 unique reservations, tracing, GC policy, storage, pages");
}
