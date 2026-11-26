<!-- SPDX-License-Identifier: MIT -->
# Referees: closed-box tools, not part of the core

The programs here run other implementations as **closed boxes** (measuring
instruments and detectors) for `scripts/`. They are tools, outside the shipped
package (`src/arm7tdmi_python/`), built locally by `scripts/build_referees.py`
and never distributed. Each keeps the licence of what it links:

| Directory | Links | Licence of the tool |
| --- | --- | --- |
| `multiply/` | zaydlang's `multiplication-algorithm` | Zlib |

The NanoBoyAdvance referee (a driver linking NanoBoyAdvance's ARM core by fleroviux, and
shim headers that re-declare its interfaces so the core links) is GPL-3.0-or-later and so is
kept outside this MIT repository (moved out 2026-11-22; docs/provenance.md "History reset").
Since 2026-11-25 NanoBoyAdvance's source and the build are outside it too: emu-tools-gpl's
nanoboyadvance tool pins NBA (`e8482c1`) and builds the referee at
`$EMU_TOOLS_GPL/tools/nanoboyadvance/build/arm7tdmi-sst/nba_sst`. Set `EMU_TOOLS_GPL` to a
checkout of emu-tools-gpl and `scripts/build_referees.py` has the tool build it.

mGBA's disassembler driver (`mgba/`, MPL-2.0, linking mGBA's ARM and Thumb decoder by Jeffrey
Pfau) left this repository on 2026-11-25 with mGBA's source and build: it is emu-tools-gpl's
mgba tool, `$EMU_TOOLS_GPL/tools/mgba/build/arm-disasm/mgba_disasm`, which
`scripts/build_referees.py` has built.

The upstream sources are fetched (now only zaydlang's, into `reference/src/`) and are **built,
never read**: no rule in the core was taken from NanoBoyAdvance's or mGBA's source
(the family charter, "Licences and provenance"; docs/provenance.md). Results
measured with these tools are tagged OBSERVED in the core and its documents.
