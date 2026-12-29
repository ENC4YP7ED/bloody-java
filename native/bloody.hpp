#ifndef SHARE_RUNTIME_BLOODY_HPP
#define SHARE_RUNTIME_BLOODY_HPP
#include "runtime/bloody_abi.h"
#include "utilities/debug.hpp"

extern "C" void bj_report();

// A bad range during GC is a VM invariant violation. It cannot be treated as
// an ordinary allocation miss after the forwarding table has been published.
inline void bloody_move(const void* src, void* dest, size_t words) {
  guarantee(bj_move((uintptr_t)src, (uintptr_t)dest, words) == 1, "Blood: invalid relocation");
}

inline void bloody_clear(void* dest, size_t words) {
  guarantee(bj_clear((uintptr_t)dest, words) == 1, "Blood: invalid clear");
}

inline void bloody_reset(void* slot, void* base, void* limit, void* live_end) {
  guarantee(bj_reset((uintptr_t)slot, (uintptr_t)base, (uintptr_t)limit, (uintptr_t)live_end) == 1,
            "Blood: invalid live prefix");
}
#endif
