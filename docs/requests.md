<!-- SPDX-License-Identifier: MIT -->
# Requests to arm7tdmi-python (from its boards and its transcriptions)

Behaviour is fixed here first and carried down by merges (charter, "How change flows").
This file lists what is asked of the core and not yet built, with the evidence the builder
will need. A request that is built keeps its text, marked with the commit that built it.

## D1. An ARM7DI variant for the Dreamcast's AICA (dreamcast-python; recorded 2026-12-04)

**Status: built at `3f63018` (2026-12-07, work-queue task era3-52).** The class
`ARM7DI` (a subclass of `ARM7TDMI`, chosen over an `arch="v3"` parameter), its handlers and
judges; docs/arm7di.md holds the definition (V1-V7) and the judges, docs/status.md the counts.
Items 1-3 and 5 below are built; item 4 (the 26-bit configuration) is recorded as not built
(no judge needs it, V7). Item 2's trap stays HYPOTHESIS (dreamcast-python U14). The request's
transcription to arm7tdmi-rust is that repository's docs/requests.md R1.

Recorded by work-queue task era3-11 from
dreamcast-python's decision 5 (taken, provisional: its docs/decisions.md), which chose a
variant of this core over a new repository. Not needed by dreamcast-python before its
milestone M4 (sound).

**Why.** The Dreamcast's sound block (Yamaha's AICA) runs its drivers on an **ARM7DI**, an
ARMv3 part of the same pipeline family as the ARM7TDMI. The chip rule gives every CPU a
core; the ARM7DI differs from this core by removals and a different multiplier, so a
variant here keeps one ARM7 lineage. NAOMI and Atomiswave use the same sound block, so the
variant would serve three boards. dreamcast-python's docs/aica.md, "The ARM7DI against
arm7tdmi-python", holds the comparison table; its docs/handoff-brief.md, "What the board
needs from its cores", the contract.

**What the data sheet specifies** (ARM7DI Data Sheet, ARM DDI 0027D, December 1994, pinned
by SHA-256 `f36b660a...` in dreamcast-python `scripts/pinned_files.json`; ARM copyright,
facts only, cited by section):

- Section 4.1, figure 8: the instruction set summary is ARMv3: data processing, PSR
  transfer, multiply (MUL, MLA), single data swap, single data transfer, undefined, block
  data transfer, branch, the coprocessor classes and SWI. There is no Thumb state, no BX,
  no long multiply (UMULL, UMLAL, SMULL, SMLAL) and no halfword or signed-byte transfer
  (LDRH, STRH, LDRSB, LDRSH).
- Section 4.1, the note under figure 8: "some instruction codes are not defined but do not
  cause the Undefined instruction trap to be taken, for instance a Multiply instruction
  with bit 6 changed to a 1". So the ARMv4 encodings are **not** all in the undefined-trap
  space (section 4.14: cond 011x...x1xxxx only), and what the part does with them is not
  documented. dreamcast-python records this as U14.
- Section 3.1.2 and chapter 3: configuration bits for a 26-bit address bus and the 26-bit
  programmer's model, "for backwards compatibility".
- Chapter 5 (5.1, cycle types): the same N, S, I, C cycle family this core already reports.
- Chapter 9 (9.3, multiply and multiply accumulate): the ARM7DI's own MUL/MLA cycle
  operations (early termination), not the ARMv4T Booth model this core takes from
  zaydlang's fuzzed multiplier.
- Section 9.15: undefined instructions and coprocessor absent, with their cycle costs
  (section 4.14.1: 2S + 1I + 1N).

**What the board needs from the core.**

1. A construction-time variant (an `ARM7DI` class, or a parameter such as `arch="v3"`),
   the ARM7TDMI path unchanged and its gates unchanged.
2. Thumb, BX, the long multiplies and the halfword/signed transfers removed from decode.
   For the encodings section 4.1's note leaves undefined without a trap, the default is
   to take the undefined-instruction trap, tagged HYPOTHESIS with the experiment that
   would settle it (a sound driver executing each such encoding on a real Dreamcast and
   reporting the result through sound RAM); nobody in the family has the hardware, so it
   stays HYPOTHESIS.
3. MUL/MLA timing from chapter 9.3 (DOC).
4. The 26-bit configuration optional: the AICA's ARM appears to boot at address 0 of sound
   RAM in 32-bit mode (dreamcast-python HYPOTHESIS); build it only if a judge needs it.
5. The existing per-cycle bus callback (address, width, N/S/I/C) kept as it is: the board
   charges sound-RAM waits.

**Judges available.** The data sheet (tier 2) for the instruction set and the cycle
operations; MAME's ARM7 run as a closed box (tier 5) for traces of the boot ROM's sound
driver (dreamcast-python docs/mame-oracle.md). dc-arm7wrestler (snickerbockers; no licence:
cited only, not fetched) is a candidate test if its author grants terms.
