# SPDX-License-Identifier: MIT
"""The ARM7DI variant (docs/arm7di.md), judged by the ARM7DI Data Sheet (ARM DDI 0027D).

One group per data-sheet section the variant uses:

- 4.1 (figure 8): every ARMv4T class the ARMv3 part lacks takes the undefined trap (V2), with
  9.15's cycles; the ARM7TDMI path still executes them.
- 4.6 and 9.3: MUL and MLA in 1S + mI, ``m`` from the section's own ranges, for a table of
  multipliers (V3); Rd = Rm gives 0 for MUL (4.6.1); N, Z set, V kept (4.6.2), C kept (V3,
  HYPOTHESIS).
- 3.3 (figure 7, table 2): no T bit (V4).
- 6.6, 9.15 and chapter 8: no coprocessor answers, CP14 included (V5).
- Everything else: where the data sheet and the ARM7TDMI's agree, the variant and the ARM7TDMI
  path make the same bus cycles and end in the same state, for random states and every decode
  index the two tables share.
"""

from __future__ import annotations

import random

import pytest

from arm7tdmi_python import ARM7DI, ARM7TDMI, CODE, SEQ, CPUState
from arm7tdmi_python._tables import ARM7DI_HANDLERS, ARM_HANDLERS

PC = 0x00000100  # sound RAM starts at 0 on the AICA
USR, FIQ, IRQ, SVC, ABT, UND, SYS = 0x10, 0x11, 0x12, 0x13, 0x17, 0x1B, 0x1F
THUMB = 0x20
FLAG_N, FLAG_Z, FLAG_C, FLAG_V = 1 << 31, 1 << 30, 1 << 29, 1 << 28


def memory_word(address: int) -> int:
    """Deterministic contents for any address (a cheap hash), the same for both cores."""
    value = (address * 0x9E3779B1 + 0x7F4A7C15) & 0xFFFFFFFF
    return value ^ (value >> 13)


def make(cls, log: list):
    """A core of class ``cls`` whose bus appends (kind, address, width, value) to ``log``."""
    cpu = None

    def read(address: int, width: int, access: int) -> int:
        value = memory_word(address & ~3) & ((1 << width) - 1)
        log.append(("S" if access & SEQ else "N", address, width, access & CODE, value))
        return value

    def write(address: int, width: int, value: int, access: int) -> None:
        log.append(("S" if access & SEQ else "N", address, width, "w", value))

    def idle(address: int) -> None:
        log.append(("C" if cpu.coprocessor_cycle else "I", address, None, 0, None))

    cpu = cls(read, write, idle)
    return cpu


def run(cls, op: int, regs: dict[int, int] | None = None, cpsr: int = SVC, **state):
    """Run one ARM instruction at PC; return (cpu, cycles as (type, address), next type)."""
    log: list = []
    cpu = make(cls, log)
    registers = [0] * 16
    for n, value in (regs or {}).items():
        registers[n] = value
    registers[15] = PC + 8
    cpu.restore_state(
        CPUState(registers=registers, cpsr=cpsr, pipeline=[op, 0], next_fetch_seq=True, **state)
    )
    count = cpu.step()
    assert count == len(log)
    return cpu, [(kind, address) for kind, address, *_ in log], "S" if cpu.next_fetch_seq else "N"


def index(op: int) -> int:
    return ((op >> 16) & 0xFF0) | ((op >> 4) & 0xF)


# ------------------------------------------------------------------ the tables


def test_tables_differ_only_where_the_data_sheet_says():
    replaced = {
        "_arm_mul": "_arm_mul_arm7di",
        "_arm_mla": "_arm_mla_arm7di",
        "_arm_msr": "_arm_msr_arm7di",
        "_arm_mrc": "_arm_mrc_arm7di",
        "_arm_mcr": "_arm_mcr_arm7di",
    }
    removed = {
        "_arm_bx", "_arm_umull", "_arm_umlal", "_arm_smull", "_arm_smlal", "_arm_ldrh",
        "_arm_strh", "_arm_ldrsb", "_arm_ldrsh", "_arm_ldrd", "_arm_strd",
    }  # fmt: skip
    for v4, v3 in zip(ARM_HANDLERS, ARM7DI_HANDLERS, strict=True):
        if v4 in removed:
            assert v3 == "_arm_undefined_arm7di"
        else:
            assert v3 == replaced.get(v4, v4)


def test_the_arm7tdmi_keeps_its_table():
    log: list = []
    tdmi, di = make(ARM7TDMI, log), make(ARM7DI, log)
    assert [f.__name__ for f in tdmi._arm_table] == list(ARM_HANDLERS)
    assert [f.__name__ for f in di._arm_table] == list(ARM7DI_HANDLERS)


# ------------------------------------------------------------------ DS 4.1: removed classes

TRAP = [("S", PC + 8), ("I", PC + 8), ("N", 0x04), ("S", 0x08)]  # DS 9.15, table 28

REMOVED = {
    "BX r0": 0xE12FFF10,
    "BX r3 (other Rn/Rd bits)": 0xE1200013,
    "UMULL r4, r5, r1, r2": 0xE0854291,
    "UMLAL r4, r5, r1, r2": 0xE0A54291,
    "SMULL r4, r5, r1, r2": 0xE0C54291,
    "SMLAL r4, r5, r1, r2": 0xE0E54291,
    "LDRH r0, [r1]": 0xE1D100B0,
    "STRH r0, [r1]": 0xE1C100B0,
    "LDRSB r0, [r1]": 0xE1D100D0,
    "LDRSH r0, [r1]": 0xE1D100F0,
    "LDRH r0, [r1, -r2]! (register offset)": 0xE13100B2,
    "LDRD space": 0xE1C100D0,
    "STRD space": 0xE1C100F0,
}


@pytest.mark.parametrize("name", sorted(REMOVED))
def test_removed_class_traps(name):
    op = REMOVED[name]
    regs = {0: 0x200, 1: 0x300, 2: 7, 3: 0x201, 13: 0x1111, 14: 0x2222}
    cpu, cycles, after = run(ARM7DI, op, regs, cpsr=SVC | FLAG_C)
    assert cycles == TRAP
    assert after == "S"
    assert cpu.mode == UND
    assert cpu.r[14] == PC + 4  # DS 3.4.5: the instruction's address plus 4
    assert cpu.spsr[5] == SVC | FLAG_C  # SPSR_und
    assert cpu.cpsr & 0x80  # I set (DS 3.4.5)
    assert cpu.r[0:4] == [0x200, 0x300, 7, 0x201]  # nothing executed
    assert cpu.r[15] == 0x04 + 8


@pytest.mark.parametrize("name", sorted(REMOVED))
def test_removed_class_still_executes_on_the_arm7tdmi(name):
    op = REMOVED[name]
    regs = {0: 0x200, 1: 0x300, 2: 7, 3: 0x201}
    cpu, cycles, _ = run(ARM7TDMI, op, regs)
    if "space" in name:  # LDRD/STRD: ARMv5 encodings the ARM7TDMI runs as U21 says
        return
    assert cpu.mode == SVC
    assert cycles != TRAP


def test_undefined_class_unchanged():
    """DS 4.14: the one undefined class both parts document traps on both, in 2S + 1I + 1N."""
    for cls in (ARM7DI, ARM7TDMI):
        cpu, cycles, _ = run(cls, 0xE7F000F0)
        assert cycles == TRAP
        assert cpu.mode == UND


def test_removed_class_with_failing_condition_is_one_s():
    """DS 9.16: an instruction whose condition fails takes 1S, whatever it encodes."""
    cpu, cycles, after = run(ARM7DI, 0x012FFF10, {0: 0x201})  # BXEQ with Z clear
    assert cycles == [("S", PC + 8)]
    assert after == "S"
    assert cpu.mode == SVC


# ------------------------------------------------------------------ DS 6.6, 9.15: coprocessors

COPROCESSOR = {
    "MRC p14": 0xEE100E10,
    "MCR p14": 0xEE010E10,
    "MRC p15": 0xEE100F10,
    "MCR p0": 0xEE000010,
    "CDP p14": 0xEE000E00,
    "LDC p14": 0xED900E00,
    "STC p1": 0xED800100,
}


@pytest.mark.parametrize("name", sorted(COPROCESSOR))
def test_no_coprocessor_answers(name):
    cpu, cycles, after = run(ARM7DI, COPROCESSOR[name], {0: 0x55})
    assert cycles == TRAP
    assert after == "S"
    assert cpu.mode == UND
    assert cpu.r[14] == PC + 4


def test_cp14_still_answers_on_the_arm7tdmi():
    _, cycles, _ = run(ARM7TDMI, COPROCESSOR["MRC p14"])
    assert cycles == [("S", PC + 8), ("C", PC + 12), ("I", PC + 12)]


# ------------------------------------------------------------------ DS 4.6, 9.3: MUL and MLA


def sheet_m(rs: int) -> int:
    """``m`` written out from DS 4.6.3 as the data sheet words it (not from the core's formula)."""
    if rs in (0, 1):
        return 1
    if rs >= 1 << 29:
        return 16
    for m in range(2, 16):
        if (1 << (2 * m - 3)) <= rs <= (1 << (2 * m - 1)) - 1:
            return m
    raise AssertionError(rs)


MULTIPLIERS = sorted(
    {0, 1, 2, 3, 4, 7, 8, 31, 32, 127, 128, 0xFF, 0x100, 0x1FF, 0x200, 0x7FF, 0x800, 0xFFFF}
    | {(1 << b) - 1 for b in range(1, 33)}
    | {1 << b for b in range(32)}
    | {0xFFFFFF00, 0xFFFFFFFE, 0x12345678, 0x0001E240}
)


def test_sheet_m_matches_the_data_sheet_examples():
    """DS 4.6.3: 0 or 1 take 1; 2^29 and over take 16; the most is 16."""
    assert [sheet_m(v) for v in (0, 1, 2, 7, 8, 31, 32)] == [1, 1, 2, 2, 3, 3, 4]
    assert sheet_m((1 << 29) - 1) == 15
    assert sheet_m(1 << 29) == sheet_m(0xFFFFFFFF) == 16


@pytest.mark.parametrize("rs", MULTIPLIERS)
def test_mul_cycles(rs):
    """MUL r0, r1, r2: the prefetch, then m internal cycles at pc+12; next S (DS 9.3, table 16)."""
    cpu, cycles, after = run(ARM7DI, 0xE0000291, {1: 0x01234567, 2: rs})
    assert cycles == [("S", PC + 8)] + [("I", PC + 12)] * sheet_m(rs)
    assert after == "S"
    assert cpu.r[0] == (0x01234567 * rs) & 0xFFFFFFFF


@pytest.mark.parametrize("rs", MULTIPLIERS)
def test_mla_cycles(rs):
    """MLA r0, r1, r2, r3: the same 1S + mI; the accumulate costs nothing (DS 4.6.3, 9.17)."""
    cpu, cycles, after = run(ARM7DI, 0xE0203291, {1: 0x89ABCDEF, 2: rs, 3: 0x11111111})
    assert cycles == [("S", PC + 8)] + [("I", PC + 12)] * sheet_m(rs)
    assert after == "S"
    assert cpu.r[0] == (0x89ABCDEF * rs + 0x11111111) & 0xFFFFFFFF


def test_multiplier_differs_from_the_arm7tdmi():
    """The ARM7TDMI's counts (bytes of Rs, signed) are not the ARM7DI's (DS 4.6.3)."""
    _, tdmi, _ = run(ARM7TDMI, 0xE0000291, {1: 3, 2: 0xFFFFFFFF})
    _, di, _ = run(ARM7DI, 0xE0000291, {1: 3, 2: 0xFFFFFFFF})
    assert len(tdmi) == 2  # m = 1: all ones stop early on the ARM7TDMI
    assert len(di) == 17  # 1S + 16I


def test_mul_rd_equal_rm_gives_zero():
    """DS 4.6.1: "A MUL will give a zero result if RM=Rd"."""
    cpu, _, _ = run(ARM7DI, 0xE0100290, {0: 1234, 2: 99})  # MULS r0, r0, r2
    assert cpu.r[0] == 0
    assert cpu.cpsr & FLAG_Z
    assert not cpu.cpsr & FLAG_N


def test_mla_rd_equal_rm_hypothesis():
    """DS 4.6.1 calls it "meaningless"; the core gives Rm x Rs + Rn (V3, HYPOTHESIS)."""
    cpu, _, _ = run(ARM7DI, 0xE0203290, {0: 5, 2: 7, 3: 1})  # MLA r0, r0, r2, r3
    assert cpu.r[0] == 36


@pytest.mark.parametrize("flags", [0, FLAG_C, FLAG_V, FLAG_C | FLAG_V])
def test_muls_flags(flags):
    """DS 4.6.2: N and Z from the result, V unaffected; C kept (V3, HYPOTHESIS)."""
    cpu, _, _ = run(ARM7DI, 0xE0100291, {1: 0x80000000, 2: 1}, cpsr=SVC | flags)
    assert cpu.cpsr & 0xF0000000 == FLAG_N | flags
    cpu, _, _ = run(ARM7DI, 0xE0100291, {1: 0x10000, 2: 0x10000}, cpsr=SVC | flags)
    assert cpu.cpsr & 0xF0000000 == FLAG_Z | flags


def test_mul_without_s_keeps_flags():
    cpu, _, _ = run(ARM7DI, 0xE0000291, {1: 0, 2: 5}, cpsr=SVC | FLAG_N | FLAG_C)
    assert cpu.cpsr & 0xF0000000 == FLAG_N | FLAG_C


# ------------------------------------------------------------------ DS 3.3: no T bit


def test_msr_cannot_set_t():
    cpu, _, _ = run(ARM7DI, 0xE129F000, {0: SVC | THUMB})  # MSR CPSR_fc, r0
    assert not cpu.cpsr & THUMB
    assert not cpu.thumb


def test_msr_spsr_cannot_set_t_and_return_stays_arm():
    log: list = []
    cpu = make(ARM7DI, log)
    registers = [0] * 16
    registers[0] = USR | THUMB
    registers[14] = 0x400
    registers[15] = PC + 8
    cpu.restore_state(
        CPUState(registers=registers, cpsr=SVC, pipeline=[0xE169F000, 0xE1B0F00E])
    )  # MSR SPSR_fc, r0; MOVS pc, lr
    cpu.step()
    assert cpu.spsr[2] == USR
    cpu.step()
    assert cpu.mode == USR
    assert not cpu.thumb
    assert [entry[2] for entry in log[-2:]] == [32, 32]  # the refill is ARM-width


def test_restore_state_clears_t():
    log: list = []
    cpu = make(ARM7DI, log)
    cpu.restore_state(CPUState(cpsr=SVC | THUMB, spsr=[THUMB | USR] * 6))
    assert not cpu.thumb
    assert all(not value & THUMB for value in cpu.spsr)


def test_arm7tdmi_msr_still_sets_t():
    cpu, _, _ = run(ARM7TDMI, 0xE129F000, {0: SVC | THUMB})
    assert cpu.thumb


# ------------------------------------------------------------------ shared classes agree


def random_state(rng: random.Random, op: int) -> CPUState:
    modes = (USR, FIQ, IRQ, SVC, ABT, UND, SYS)
    cpsr = rng.getrandbits(4) << 28 | rng.choice((0, 0x80, 0x40, 0xC0)) | rng.choice(modes)
    registers = [rng.choice((rng.getrandbits(32), rng.getrandbits(5), rng.getrandbits(12) << 2))
                 for _ in range(15)] + [PC + 8]  # fmt: skip
    banks = [[rng.getrandbits(32) for _ in range(7)] for _ in range(6)]
    spsr = [(rng.getrandbits(32) & ~THUMB & ~0x1F) | rng.choice(modes) for _ in range(6)]
    state = CPUState(
        registers=registers,
        banks=banks,
        cpsr=cpsr,
        spsr=spsr,
        pipeline=[op, memory_word(PC + 4)],
        next_fetch_seq=rng.random() < 0.5,
    )
    # registers wins over the current mode's bank (restore_state), so load the same everywhere
    return state


def step_both(state: CPUState):
    results = []
    for cls in (ARM7TDMI, ARM7DI):
        log: list = []
        cpu = make(cls, log)
        cpu.restore_state(state)
        cpu.step()
        results.append((log, cpu.capture_state()))
    return results


SHARED = sorted(i for i in range(4096) if ARM_HANDLERS[i] == ARM7DI_HANDLERS[i])


def test_shared_indices_cover_the_armv3_classes():
    names = {ARM_HANDLERS[i] for i in SHARED}
    for name in ("_arm_add", "_arm_mrs", "_arm_swp", "_arm_ldr", "_arm_strb", "_arm_ldm",
                 "_arm_stm", "_arm_b", "_arm_bl", "_arm_swi", "_arm_cdp", "_arm_ldc",
                 "_arm_undefined"):  # fmt: skip
        assert name in names
    assert len(SHARED) == 4096 - 105 - 64 - 64 - 55 - 8


@pytest.mark.parametrize("chunk", range(8))
def test_shared_classes_behave_as_on_the_arm7tdmi(chunk):
    """Every shared decode index, three random encodings and states each: the same bus cycles
    (type, address, width, value) and the same final state on both paths (DS chapters 4 and 9
    agree with the ARM7TDMI's for these classes; where the ARM7DI's is silent the variant
    follows the ARM7TDMI path, HYPOTHESIS by the decision taken in advance)."""
    rng = random.Random(0xA1CA + chunk)
    for i in SHARED[chunk::8]:
        for _ in range(3):
            op = rng.getrandbits(32) & 0x000FFF0F | (i & 0xFF0) << 16 | (i & 0xF) << 4
            assert index(op) == i
            op |= rng.choice((0xE, 0xE, rng.getrandbits(4))) << 28
            (log_a, end_a), (log_b, end_b) = step_both(random_state(rng, op))
            assert log_a == log_b, f"{op:08X}: bus cycles differ"
            assert end_a == end_b, f"{op:08X}: final state differs"
