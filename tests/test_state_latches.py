# SPDX-License-Identifier: MIT
"""The latches the core keeps between instructions survive capture_state and restore_state.

A board's save state captures the CPU between two ``step()`` calls and restores it into a fresh
core: the next step must be the one the uninterrupted core would make. Two latches decide it
beyond the registers: the I/F masks of the instruction that just started (U14: an MSR that sets
I still lets a high line in right after it) and the LDM^ follower's glitch (U7).
"""

from __future__ import annotations

from arm7tdmi_python import ARM7TDMI, CPUState

PC = 0x08000100
SYS = 0x1F
NOP = 0xE1A00000  # MOV R0, R0


def bus(memory: dict[int, int], log: list):
    def read(address: int, width: int, access: int) -> int:
        log.append(("r", address, width, access))
        return memory.get(address & ~3, NOP)

    def write(address: int, width: int, value: int, access: int) -> None:
        log.append(("w", address, width, value, access))

    def idle(address: int) -> None:
        log.append(("i", address))

    return read, write, idle


def run_split(memory: dict[int, int], start: CPUState, before: int, after: int, irq: bool):
    """``before`` steps on one core, its state into a fresh core, ``after`` steps there; and the
    same ``before + after`` steps on one core. The IRQ line is ``irq`` from the split on (low
    before it). Returns both cores' logs and final states."""
    straight_log: list = []
    cpu = ARM7TDMI(*bus(memory, straight_log))
    cpu.restore_state(start)
    for n in range(before + after):
        cpu.irq = irq and n >= before
        cpu.step()
    split_log: list = []
    first = ARM7TDMI(*bus(memory, split_log))
    first.restore_state(start)
    for _ in range(before):
        first.step()
    second = ARM7TDMI(*bus(memory, split_log))
    second.restore_state(first.capture_state())
    second.irq = irq
    for _ in range(after):
        second.step()
    return straight_log, split_log, cpu.capture_state(), second.capture_state()


def start_state(pipeline: list[int], cpsr: int = SYS, registers: dict[int, int] | None = None):
    regs = [0] * 16
    for n, value in (registers or {}).items():
        regs[n] = value
    regs[15] = PC + 8
    return CPUState(registers=regs, cpsr=cpsr, pipeline=pipeline, next_fetch_seq=True)


def test_msr_setting_i_then_save():
    """MSR CPSR_c, #9F sets I with the line high: the IRQ is still taken after it (U14). Saved
    between the MSR and the next step, the fresh core must take it too."""
    msr = 0xE321F09F
    start = start_state([msr, NOP])
    straight, split, a, b = run_split({}, start, 1, 2, irq=True)
    assert straight == split
    assert a == b
    assert a.cpsr & 0x1F == 0x12  # the IRQ was taken


def test_msr_setting_f_then_save():
    """The FIQ twin: MSR CPSR_c, #5F sets F with the FIQ line high; the FIQ is still taken
    after it (U14), and on a fresh core loaded between the two steps too."""
    msr = 0xE321F05F
    start = start_state([msr, NOP])
    straight_log: list = []
    cpu = ARM7TDMI(*bus({}, straight_log))
    cpu.restore_state(start)
    cpu.step()
    cpu.fiq = True
    cpu.step()
    split_log: list = []
    first = ARM7TDMI(*bus({}, split_log))
    first.restore_state(start)
    first.step()
    second = ARM7TDMI(*bus({}, split_log))
    second.restore_state(first.capture_state())
    second.fiq = True
    second.step()
    assert straight_log == split_log
    assert second.capture_state() == cpu.capture_state()
    assert cpu.cpsr & 0x1F == 0x11  # the FIQ was taken


def test_captured_latches():
    msr = 0xE321F09F
    cpu = ARM7TDMI(*bus({}, []))
    cpu.restore_state(start_state([msr, NOP]))
    cpu.step()
    state = cpu.capture_state()
    assert (state.cpsr & 0x80, state.irq_masked, state.glitch_next) == (0x80, False, False)


def test_ldm_user_bank_glitch_then_save():
    """LDMIA R0, {R13}^ in IRQ mode (a user-bank load without R15) sets the U7 glitch for the
    next instruction; saved between them, the fresh core's next instruction must see it."""
    ldm_user = 0xE8D02000  # LDMIA R0, {R13}^
    mov_sp = 0xE1A0100D  # MOV R1, R13: reads R13_irq OR'd with the User R13 just loaded
    str_r1 = 0xE58A1000  # STR R1, [R10]: shows R1 on the bus
    memory = {0x03000000: 0x12345678, PC + 8: str_r1}
    start = start_state(
        [ldm_user, mov_sp], cpsr=0x92, registers={0: 0x03000000, 10: 0x03000100, 13: 0x0300FF00}
    )
    straight, split, a, b = run_split(memory, start, 1, 2, irq=False)
    cpu = ARM7TDMI(*bus(memory, []))
    cpu.restore_state(start)
    cpu.step()
    assert cpu.capture_state().glitch_next
    assert straight == split
    assert straight[-1] == ("w", 0x03000100, 32, 0x0300FF00 | 0x12345678, 0)
    assert a == b


def test_defaults_follow_cpsr():
    """A state built without the latches restores as before they existed: the masks follow
    CPSR alone."""
    state = CPUState()
    assert (state.irq_masked, state.fiq_masked, state.glitch_next) == (True, True, False)
    cpu = ARM7TDMI(*bus({}, []))
    cpu.restore_state(start_state([NOP, NOP], cpsr=SYS))
    cpu.irq = True
    assert cpu.pending_interrupt() == 0x12
    cpu.restore_state(start_state([NOP, NOP], cpsr=SYS | 0x80))
    assert cpu.pending_interrupt() is None


def test_reset_sets_the_latched_masks():
    """A reset while the core runs with I and F clear (a Dreamcast sound driver restarted by
    the SH-4 through ARMRST, the AICA's FIQ line high): the reset sets I and F and the masks
    U14 samples with, so the next step executes the instruction at 0 instead of taking the
    line (DOC: TRM 2.10; OBSERVED: MAME 0.285's ARM7, dreamcast-python 2026-12-08)."""
    for line in ("fiq", "irq"):
        log: list = []
        cpu = ARM7TDMI(*bus({}, log))
        cpu.restore_state(start_state([NOP, NOP], cpsr=SYS))  # I and F clear
        cpu.step()  # an instruction ends with the masks clear
        cpu.reset()
        setattr(cpu, line, True)
        cpu.step()
        assert cpu.cpsr & 0x1F == 0x13, line  # still Supervisor: no entry
        assert (cpu.r[15] - 8) & 0xFFFFFFFF == 4, line  # the instruction at 0 ran
        assert cpu.pending_interrupt() is None, line
