<!-- SPDX-License-Identifier: MIT -->
# The ARM7DI variant (ARMv3), for the Dreamcast's AICA

Built 2026-12-07 for request D1 (docs/requests.md; dreamcast-python decision 5). The Dreamcast's
sound block (Yamaha's AICA, also in NAOMI and Atomiswave) runs its drivers on an **ARM7DI**, an
ARMv3 part of the ARM7TDMI's pipeline family. The variant is chosen at construction:

```python
from arm7tdmi_python import ARM7DI

cpu = ARM7DI(read, write, idle)  # the same bus contract as ARM7TDMI
```

**Source.** ARM7DI Data Sheet, ARM DDI 0027D, December 1994 ("ARM7DI DS" below), pinned in
`scripts/pinned_files.json` (SHA-256 `f36b660a...`, the same pin as dreamcast-python's).
ARM copyright: facts only, cited by section; nothing reproduced (docs/provenance.md).

## The shape (V1)

**An `ARM7DI` class, a subclass of `ARM7TDMI`** (not an `arch="v3"` parameter). The variant
differs by its decode table, five handlers and the state restore, so a subclass keeps the
ARM7TDMI path's code untouched: `ARM7TDMI` builds the same tables and runs the same methods as
before (its rungs 0-4 score as before, docs/status.md). `scripts/gen_tables.py` generates
`ARM7DI_HANDLERS` beside the ARMv4T tables from one rule: the ARMv4T table, with the
ARMv4T-only handlers replaced by the undefined trap and five handlers swapped for the
ARM7DI's. `tests/test_readability.py` holds the new handlers to the same readability
contract as the others. The per-cycle bus callbacks (`read`, `write`, `idle`, with the
address, width and N/S/I/C) are unchanged: the board charges sound-RAM waits.

The variant's differences, each with its evidence tag:

**V2. The ARMv4T-only encodings take the undefined trap** (HYPOTHESIS). ARM7DI DS 4.1
(figure 8) lists eleven classes: no Thumb state, no BX, no long multiplies (UMULL, UMLAL,
SMULL, SMLAL), no halfword or signed transfers (LDRH, STRH, LDRSB, LDRSH). The variant sends
every decode index the ARMv4T table gives those handlers (and the LDRD/STRD space, U21) to
`_arm_undefined_arm7di`: 105 of the 4,096 indices. The data sheet does not say these trap:
section 4.1's note says some codes "are not defined but do not cause the Undefined
instruction trap to be taken, for instance a Multiply instruction with bit 6 changed to a 1"
(which is an LDRH), and section 4.14 defines the trap only for cond `011x...x1xxxx`. The trap
is the default dreamcast-python decision 5 asked for. dreamcast-python records the question
as **its U14**; the experiment that would settle it is a sound driver on a Dreamcast that
executes each encoding and reports through sound RAM what it did (registers, memory, the
mode reached). Nobody in the family has a Dreamcast: it stays HYPOTHESIS. The cost is
ARM7DI DS 9.15 (table 28): 2S + 1I + 1N, the I cycle at pc+8, then the refill at 0x04 in
Undefined mode (DOC; the same cycles as the ARM7TDMI path's trap, timing.md).

**V3. MUL and MLA run on the ARM7DI's multiplier** (DOC, with two HYPOTHESIS details).
ARM7DI DS 4.6.3, 9.3 (table 16) and 9.17: both MUL and MLA take **1S + mI**, the m internal
cycles at pc+12, then an S fetch (merged IS, C1). The accumulate costs nothing (the ARM7TDMI's
MLA takes one more I). `m` comes from a 2-bit Booth's algorithm with early termination: 1 for
Rs = 0 or 1, `m` for Rs from 2^(2m-3) to 2^(2m-1)-1, 16 for Rs >= 2^29, Rs taken unsigned
(so a negative multiplier takes 16; the ARM7TDMI stops early on all-ones bytes too). The
table is in timing.md "ARM7DI variant: multiply".
- Rd = Rm: "A MUL will give a zero result if RM=Rd" (DOC: DS 4.6.1); MLA "will give a
  meaningless result": the variant gives Rm x Rs + Rn, as the ARM7TDMI path does (HYPOTHESIS).
- Flags with S: N and Z from the result, V unaffected (DOC: DS 4.6.2). C "is set to a
  meaningless value" (DS 4.6.2): the variant leaves it unchanged (HYPOTHESIS). This departs
  from "follow ARMv4T where the sheet is silent" on purpose: the sheet is not silent (it says
  meaningless), and the ARM7TDMI path's C comes from zaydlang's model of the ARM7TDMI's own
  multiplier array (8 bits of Rs per cycle, four carry-save adders), which the ARM7DI's
  2-bit Booth's datapath does not share, so its value would be a guess dressed as a model.
  Settling it: MULS and MLAS with C preset both ways over a table of operands, flags reported
  through sound RAM.
- Operands are all read in the first cycle (DS 9.3: the accumulator goes to the ALU and Rs
  to the Booth's shifter in cycle 1). R15 as an operand reads pc+12 and as Rd refills, as on
  the ARM7TDMI path (HYPOTHESIS; DS 4.6.1: "R15 shall not be used").

**V4. No T bit** (HYPOTHESIS for its read value). ARM7DI DS 3.3 (figure 7) defines N Z C V,
I, F and M[4:0]; bit 5 is a reserved bit, which "may read as one or zero". The variant reads
it as 0: `_arm_msr_arm7di` clears it in the CPSR and the current SPSR after an MSR, and
`ARM7DI.restore_state` clears it everywhere, so no write can enter Thumb state (exception
entry copies a CPSR that never holds it; `MOVS pc, lr` and LDM^ restore an SPSR that never
does). The other reserved bits keep the ARM7TDMI path's behaviour (stored as written,
HYPOTHESIS). Settling it: MSR CPSR_all with bit 5 set, then MRS, on a Dreamcast.

**V5. No coprocessor answers, CP14 included** (DOC by omission, HYPOTHESIS that nothing
else answers). The ARM7TDMI's CP14 is its debug communications channel (U17). The ARM7DI's
ICEBreaker (DS chapter 8) lists watchpoint registers, a debug control and a debug status
register, and no communications channel; DS 6.6: undefined and absent-coprocessor
instructions take the trap. So MRC and MCR trap for every coprocessor number
(`_arm_mrc_arm7di`, `_arm_mcr_arm7di`); CDP, LDC and STC already did. The AICA is not known
to attach a coprocessor (dreamcast-python docs/aica.md; HYPOTHESIS). Cost: DS 9.15, as V2.

**V6. Modes** (HYPOTHESIS). ARM7DI DS 3.3 table 2 has six modes: there is no System mode
(an ARMv4 addition); any other value enters "an unrecoverable state". The variant keeps the
ARM7TDMI path's handling of every mode value (System as User's bank, other values as U15
says): no AICA driver is expected to write an illegal mode, and no judge covers it.

**V7. Not built.**
- The 26-bit configuration (PROG32 and DATA32 low, DS 3.1.2 and chapter 12) and the 26-bit
  modes (User26, FIQ26, IRQ26, Supervisor26): no judge needs them, and the AICA's ARM
  appears to boot at address 0 of sound RAM in 32-bit mode (dreamcast-python, HYPOTHESIS).
  Mode values 0x00-0x03 behave as U15's invalid modes, as on the ARM7TDMI path.
- Big-endian operation (BIGEND, DS 3.1.1): the bus contract is little-endian, as the
  ARM7TDMI path's; MAME 0.285 describes the AICA's ARM as "ARM7 (little)" (OBSERVED,
  dreamcast-python docs/aica.md).
- Aborts and the debug state (DS chapters 7 and 8), as on the ARM7TDMI path.

## What the variant shares with the ARM7TDMI path

Every other class (data processing, MRS, the single and block transfers, SWP, B and BL, SWI,
CDP/LDC/STC, the cond `011...1` undefined class) runs the ARM7TDMI path's handler. The
ARM7DI's cycle tables for them (DS 9.1, 9.2, 9.4-9.11, 9.15, 9.16, table 30) were read
against docs/timing.md on 2026-12-07 and agree in every cycle type and address (DOC). Where
the ARM7DI's sheet is silent, the variant follows the ARM7TDMI path (the decision taken in
advance): the U-items (docs/undocumented-behavior.md) carry over as HYPOTHESIS for the
ARM7DI, since their evidence (the SingleStepTests corpus, GBA test ROMs) is all ARM7TDMI.
Among them: misaligned loads (U1), the LDM^ glitch (U7), R15 + 12 (U8, U9), the IRQ mask
latch (U14), the decode of non-canonical encodings inside a shared class (multiply with bit
22 set, SWP with bits 21:20 set, MSR's `x` and `s` fields).

## Judges (tests/test_arm7di.py, scripts/arm7di_faults.py)

- **The tables**: the two tables differ exactly at the removed and replaced handlers; an
  ARM7TDMI still builds its own.
- **DS 4.1**: each removed class (13 encodings: BX twice, the four long multiplies, LDRH
  twice, STRH, LDRSB, LDRSH, the LDRD and STRD space) traps with DS 9.15's four cycles,
  R14_und = pc+4, SPSR_und, I set, nothing executed; the ARM7TDMI path still executes them;
  a failing condition is 1S (DS 9.16).
- **DS 6.6, 9.15, chapter 8**: MRC/MCR to CP14 and CP15, CDP/LDC/STC trap; CP14 still
  answers on the ARM7TDMI path.
- **DS 4.6, 9.3**: MUL and MLA, 68 multiplier values each (every power of two, every
  all-ones run, the range edges), cycles against `m` written out from DS 4.6.3's own wording
  (not the core's formula); MUL Rd = Rm gives 0; MULS flags with each C/V preset.
- **DS 3.3**: MSR cannot set T in the CPSR or an SPSR; a return through MOVS stays ARM;
  restore_state clears T.
- **Shared classes**: for each of the 3,800 decode indices the two tables share, three random
  encodings from random states: the same bus cycles (type, address, width, value) and the
  same final state on both paths.
- **Seeded faults** (`python scripts/arm7di_faults.py`): BX accepted, LDRH accepted, UMULL
  accepted, MUL timing from the ARM7TDMI's Booth rule, an undefined trap costing 1S, MLA's
  extra ARM7TDMI cycle, T kept by MSR, CP14 answered, MUL Rd = Rm computed normally, MULS
  changing C; and three ARM7TDMI-path faults against the existing judges (a dropped multiply
  I cycle, a flipped multiply carry, the IRQ-mask latch not restored). Each must be caught.

What would judge it beyond the data sheet: MAME's ARM7 run as a closed box (tier 5, a
detector) on the boot ROM's sound driver (dreamcast-python docs/mame-oracle.md), and
dc-arm7wrestler (snickerbockers; no licence: cited only, not fetched) if its author grants
terms.
