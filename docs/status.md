<!-- SPDX-License-Identifier: MIT -->
# Status

**2026-12-08: a reset sets the latched masks (U14).** `reset()` set I and F in the CPSR but kept
`_irq_masked`/`_fiq_masked` from the instruction before it, so a core reset while running with I
or F clear took a high line at once, before the instruction at 0. dreamcast-python found it:
Crazy Taxi restarts its sound driver through ARMRST with the AICA's FIQ line high, and the board
entered the game's FIQ handler before the driver had set it up (MAME 0.285's ARM7 runs the
instruction at 0: OBSERVED with dreamcast-python's `validation/arm_lockstep.py --load-state`).
The reset now sets both latches, as an exception entry does (docs/undocumented-behavior.md U14).
The GBA never resets the CPU after power-on (the latches start set), so gba-python's behaviour
does not change. Test `test_reset_sets_the_latched_masks` (tests/test_state_latches.py, IRQ and
FIQ); seeded fault `reset-keeps-latched-masks` in `scripts/arm7di_faults.py`. PyPy 7.3.20:

| Gate | Command | Result |
| --- | --- | --- |
| 2-4 | `pytest` | 717 passed, slow included (716 + 1) |
| faults | `python scripts/arm7di_faults.py` | 14 of 14 caught (13 + 1) |
| 1 | `python scripts/sst_gate.py` | 2,192,923 of 2,192,923; excluded C2 5,578, C6 1,499, C7 50,000; overridden C6 1 (unchanged) |

**2026-12-07: the ARM7DI variant (request D1, docs/arm7di.md).** `ARM7DI(read, write, idle)`,
a subclass of `ARM7TDMI` for the Dreamcast AICA's ARMv3 sound CPU: the ARMv4T-only encodings
trap (V2, HYPOTHESIS), MUL/MLA take the ARM7DI's 1S + mI (V3, DOC: ARM7DI DS 4.6.3, 9.3), no T
bit (V4), no CP14 (V5); the 26-bit configuration is not built (V7). Measured at `3f63018`,
PyPy 7.3.20:

| Gate | Command | Result |
| --- | --- | --- |
| ARM7DI | `pytest tests/test_arm7di.py` | 196 passed (CPython 3.14: 196 passed) |
| ARM7DI faults | `python scripts/arm7di_faults.py` | 13 of 13 caught (10 variant faults; 3 ARM7TDMI-path faults against the existing judges) |
| 0 | `pytest tests/test_tables.py tests/test_bus_schedule.py tests/test_readability.py` | 247 passed (241 at `dade533`; the 6 added are the new handlers' readability checks); `scripts/gen_tables.py --check` clean |
| 1 | `python scripts/sst_gate.py` | 2,192,923 of 2,192,923; excluded C2 5,578, C6 1,499, C7 50,000; overridden C6 1 (unchanged) |
| 1 (I cycles) | `python scripts/referee_icycles.py` | agree 2,118,750; C5 74,016; C11 156 (unchanged) |
| 2-4 | `pytest` | 716 passed, slow included (514 at `dade533`, measured 2026-12-07; the added are tests/test_arm7di.py's 196 and the 6 readability checks) |
| 4 | `python scripts/multiply_judge.py` | 7,000,000 of 7,000,000 (unchanged) |
| tools | `python scripts/disasm_judge.py` | no unexplained differences against mGBA (closed box), MAME, objdump, the GNU as round trip (unchanged; in a worktree pass `--binutils` to gba-python's toolchain) |

No ARM7TDMI-path behaviour changed: the ARM7TDMI builds the same tables and runs the same
methods. gba-python's pin does not move for this.

**2026-12-07: `capture_state` carries the latches kept between instructions** (for gba-python's
save states, which save the CPU between two `step()` calls). `CPUState` gains `irq_masked`,
`fiq_masked` (I and F as the last instruction started: U14) and `glitch_next` (the LDM^ follower,
U7); `restore_state` takes them as saved instead of deriving the masks from CPSR and clearing the
glitch. Their defaults (masks set, no glitch) make the masks follow CPSR alone, exactly as before,
so a state built without them (every SingleStepTests record) restores as it always has. Test
`tests/test_state_latches.py` (5 tests: an MSR that sets I, and one that sets F (`2c8ef8b`, the
gap arm7tdmi-rust's transcription found), with the line high, saved before the next step, still
let the interrupt in; an LDM^ saved before its follower still ORs the banks), each latch's
restore reverted is caught (3 of 3). PyPy 7.3.20: `pytest` 513 passed at `8c76861` (509 + 4);
`scripts/sst_gate.py` 2,192,923 of 2,192,923, excluded C2 5,578, C6 1,499, C7 50,000, overridden
C6 1 (unchanged). Not changed: the invalid-mode bank (`_bank[BANK_INVALID]`) is still neither
captured nor restored (zeroed), as before; no GBA program on hand enters an invalid mode.

**2026-11-25: U16, an MSR that sets T no longer crashes the next step** (arm7tdmi-rust's
rung 5 found it). The two ARM words the MSR left in the pipeline are decoded as their bits
15:0, a HYPOTHESIS (docs/undocumented-behavior.md U16; ARM's documents only forbid such an
MSR); U16 stays open. `_core.py` `_execute_thumb` masks the decoded word, which changes
nothing when the pipeline holds Thumb halfwords. Test `tests/test_msr_thumb.py` (2 tests).
PyPy 7.3.20: `pytest` 509 passed (507 + 2; slow included, the 15 ROMs among them);
`scripts/sst_gate.py` 2,192,923 of 2,192,923, excluded C2 5,578, C6 1,499, C7 50,000,
overridden C6 1 (unchanged: each corpus case is one instruction, so none reaches the
step after such an MSR).

**2026-11-23: U14 corrected on gba-python's board.** Setting I or F still acts one
instruction late, but clearing it now acts at once: with Nintendo's BIOS, alyosha-tas
`irq/IRQ_sub` and `irq/IRQ_sub_slow` (hardware-captured) pass only this way, and `psr`
passes only with setting late (docs/undocumented-behavior.md U14). Unit test
`test_irq_mask_change`; `pytest` 507 passed; `scripts/sst_gate.py` 2,192,923 of 2,192,923
(unchanged). gba-python's mGBA-suite "Timer count-up" goes back to 936/936 (retail BIOS).

**2026-11-19: rungs 0 to 4 pass after the wave-2 provenance rewrite** (then local
git only; since 2026-11-22 on the private remote `alewman/arm7tdmi-python`, history reset
to one commit `a99130a`). Every piece
first written with NanoBoyAdvance's source open was removed unread and
rewritten from permitted sources (docs/provenance.md "Wave 2").

| Rung | Command | Result (2026-11-19, PyPy 7.3.20) |
| --- | --- | --- |
| 0 | `pytest tests/test_tables.py tests/test_bus_schedule.py tests/test_readability.py` | all pass; `scripts/gen_tables.py --check` clean |
| 1 | `python scripts/sst_gate.py` | 2,192,923 of 2,192,923 gated cases; excluded C2 5,578, C6 1,499, C7 50,000; overridden C6 1 (unchanged) |
| 1 (I cycles) | `python scripts/referee_icycles.py` | 2,118,750 agree with NanoBoyAdvance run closed box; C5 74,016; C11 156; none unexplained (unchanged) |
| 2-3 | `pytest tests/test_roms.py` | 15 of 15 ROMs (jsmolka arm, thumb; alyosha-tas arm, thumb blx, cpy, Push_no_regs, Coprocessor_14, eight LDM^ glitch tests); the pre-rewrite core passed 11 of these 15 |
| 4 | `python scripts/multiply_judge.py` | 7,000,000 of 7,000,000 |
| tools | `python scripts/disasm_judge.py` | no unexplained differences against mGBA (closed box), MAME, objdump; GNU as round trip clean |
| all | `pytest` | 502 passed, slow included (before: 492; the 10 added are rung-3 ROMs) |

Not judged here (need a board's timer or interrupts; rung 5 in gba-python):
alyosha-tas `psr` (U14) and `thumb/Pop_no_regs` (C11's timing).

## Next

- Done: gba-python pins this core at `380c6ba` (gba-python `65c53aa`, 2026-12-02; every
  judge re-run there, no count moved), and arm7tdmi-rust transcribes it (see that
  repository's status).
- Done: the history that held the removed code and the cartridge logo (`4d8d2ab`) was reset
  to one commit, `a99130a`, on 2026-11-22 (docs/provenance.md "History reset").
- Behaviours resting only on closed-box emulator measurements are listed in
  docs/undocumented-behavior.md "Open items"; there is no GBA hardware on hand.
- The counts above are as measured at the commits named; not re-measured since `f492a9a`
  (`322d55b`, `6235c41` and `380c6ba` changed docs and the referees' build location only, no
  `src/` change).
- `booth_multiply` (the zlib model) is slower than the removed carry
  functions; it runs for multiplies with S set and every Thumb MUL. A board
  heavy in Thumb MUL may notice.
