// SPDX-License-Identifier: Zlib
// Wraps zaydlang's multiplication-algorithm (Copyright (c) 2024 zaydlang, zlib licence, kept
// in reference/src/multiplication-algorithm/LICENSE).
// zayd's Booth-multiplier model of the ARM7TDMI (multiplication-algorithm,
// impl.h) as a shared library for scripts/multiply_model.py. Each entry point
// returns the result and writes the carry flag and the iteration count m.
//
// impl.h counts iterations in a local; this wrapper recomputes m from the
// model's own termination rule, so the two cannot drift.

#include <stdint.h>
#include "impl.h"

static int iterations(u64 multiplier, enum MultiplicationFlavor flavor) {
    multiplier = is_signed(flavor) ? sign_extend(multiplier, 32, 34) : (multiplier & 0x1FFFFFFFFull);
    int n = 0;
    do {
        multiplier = asr(multiplier, 8, 33);
        n++;
    } while (!should_terminate(multiplier, flavor));
    return n;
}

static u64 run(enum MultiplicationFlavor flavor, u32 rm, u32 rs, u64 acc, int* carry, int* m) {
    struct MultiplicationOutput out = booths_multiplication(flavor, rm, rs, acc);
    *carry = out.carry;
    *m = iterations(rs, flavor);
    return out.output;
}

u64 model_mul(u32 rm, u32 rs, u32 rn, int* carry, int* m) { return run(SHORT, rm, rs, rn, carry, m); }
u64 model_umull(u32 rm, u32 rs, u64 acc, int* carry, int* m) { return run(LONG_UNSIGNED, rm, rs, acc, carry, m); }
u64 model_smull(u32 rm, u32 rs, u64 acc, int* carry, int* m) { return run(LONG_SIGNED, rm, rs, acc, carry, m); }
