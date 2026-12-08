#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Seeded faults: each one is patched into the core in a fresh process, and the tests named for it
must fail. A fault the tests do not catch is a gap in the judges (exit 1).

The ARM7DI faults (docs/arm7di.md) run against tests/test_arm7di.py. Three ARM7TDMI-path faults
check that the existing judges still catch theirs after the variant was added: a dropped
multiply I cycle (tests/test_bus_schedule.py), a flipped multiply carry
(tests/test_multiply_model.py, needs scripts/build_referees.py) and the IRQ-mask latch not
restored (tests/test_state_latches.py). One more (2026-12-08): a reset that keeps the masks
latched before it (tests/test_state_latches.py).

    python scripts/arm7di_faults.py            # every fault
    python scripts/arm7di_faults.py bx-accepted mul-booth-timing
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# name -> (patch code run before pytest, the test file that must catch it)
FAULTS: dict[str, tuple[str, str]] = {
    "bx-accepted": (
        """
import arm7tdmi_python.cpu as cpu_module
from arm7tdmi_python._tables import ARM_HANDLERS
cpu_module.ARM7DI_HANDLERS = tuple(
    v4 if v4 == "_arm_bx" else v3 for v4, v3 in zip(ARM_HANDLERS, cpu_module.ARM7DI_HANDLERS)
)
""",
        "tests/test_arm7di.py",
    ),
    "ldrh-accepted": (
        """
import arm7tdmi_python.cpu as cpu_module
from arm7tdmi_python._tables import ARM_HANDLERS
cpu_module.ARM7DI_HANDLERS = tuple(
    v4 if v4 == "_arm_ldrh" else v3 for v4, v3 in zip(ARM_HANDLERS, cpu_module.ARM7DI_HANDLERS)
)
""",
        "tests/test_arm7di.py",
    ),
    "umull-accepted": (
        """
import arm7tdmi_python.cpu as cpu_module
from arm7tdmi_python._tables import ARM_HANDLERS
cpu_module.ARM7DI_HANDLERS = tuple(
    v4 if v4 == "_arm_umull" else v3 for v4, v3 in zip(ARM_HANDLERS, cpu_module.ARM7DI_HANDLERS)
)
""",
        "tests/test_arm7di.py",
    ),
    "mul-booth-timing": (
        """
import arm7tdmi_python._multiply as m
m.arm7di_multiply_cycles = lambda rs: m.multiply_cycles(rs, signed=True)
""",
        "tests/test_arm7di.py",
    ),
    "undefined-trap-1s": (
        """
from arm7tdmi_python.cpu import ARM7DI
def one_s(self, op):
    self.next_fetch_seq = True
    self.r[15] = (self.r[15] + 4) & 0xFFFFFFFF
ARM7DI._arm_undefined_arm7di = one_s
""",
        "tests/test_arm7di.py",
    ),
    "mla-extra-cycle": (
        """
import arm7tdmi_python._multiply as m
original = m.MultiplyMixin._multiply_arm7di
def extra(self, op, accumulate):
    if accumulate:
        self._idle(self.r[15])
    original(self, op, accumulate)
m.MultiplyMixin._multiply_arm7di = extra
""",
        "tests/test_arm7di.py",
    ),
    "t-bit-kept": (
        """
from arm7tdmi_python.cpu import ARM7DI
ARM7DI._arm_msr_arm7di = ARM7DI._arm_msr
""",
        "tests/test_arm7di.py",
    ),
    "cp14-answered": (
        """
from arm7tdmi_python.cpu import ARM7DI
ARM7DI._arm_mrc_arm7di = ARM7DI._arm_mrc
""",
        "tests/test_arm7di.py",
    ),
    "mul-rd-rm-normal": (
        """
import arm7tdmi_python._multiply as m
original = m.MultiplyMixin._multiply_arm7di
def normal(self, op, accumulate):
    rd, rm, rs = (op >> 16) & 0xF, self.r[op & 0xF], self.r[(op >> 8) & 0xF]
    original(self, op, accumulate)
    if not accumulate and rd == op & 0xF:
        self.r[rd] = (rm * rs) & 0xFFFFFFFF
m.MultiplyMixin._multiply_arm7di = normal
""",
        "tests/test_arm7di.py",
    ),
    "muls-carry-changed": (
        """
import arm7tdmi_python._multiply as m
original = m.MultiplyMixin._multiply_arm7di
def changed(self, op, accumulate):
    original(self, op, accumulate)
    if op & m.S_BIT:
        self.cpsr ^= m.FLAG_C
m.MultiplyMixin._multiply_arm7di = changed
""",
        "tests/test_arm7di.py",
    ),
    # ARM7TDMI path: the existing judges.
    "tdmi-mul-dropped-cycle": (
        """
import arm7tdmi_python._multiply as m
original = m.multiply_cycles
m.multiply_cycles = lambda rs, signed: max(0, original(rs, signed) - 1)
""",
        "tests/test_bus_schedule.py",
    ),
    "tdmi-mul-carry-flipped": (
        """
import arm7tdmi_python._multiply as m
original = m.booth_multiply
m.booth_multiply = lambda *args: original(*args) ^ 1
""",
        "tests/test_multiply_model.py",
    ),
    "tdmi-irq-latch-not-restored": (
        """
from arm7tdmi_python.cpu import ARM7TDMI
original = ARM7TDMI.restore_state
def restore(self, state):
    original(self, state)
    self._irq_masked = bool(self.cpsr & 0x80)
ARM7TDMI.restore_state = restore
""",
        "tests/test_state_latches.py",
    ),
    "reset-keeps-latched-masks": (
        """
from arm7tdmi_python.cpu import ARM7TDMI
original = ARM7TDMI.reset
def reset(self):
    irq, fiq = self._irq_masked, self._fiq_masked
    original(self)
    self._irq_masked, self._fiq_masked = irq, fiq
ARM7TDMI.reset = reset
""",
        "tests/test_state_latches.py",
    ),
}

DRIVER = """
import sys
sys.path[:0] = [{src!r}, {root!r}]
{patch}
print("fault patched in", flush=True)
import pytest
sys.exit(pytest.main(["-q", "-x", "-p", "no:cacheprovider", "-m", "not slow", {test!r}]))
"""


def run(name: str) -> bool:
    """True if the fault is caught (the tests fail)."""
    patch, test = FAULTS[name]
    code = DRIVER.format(src=str(ROOT / "src"), root=str(ROOT), patch=patch, test=test)
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=False
    )
    if "fault patched in" not in result.stdout:
        raise SystemExit(f"{name}: the patch did not apply\n{result.stderr}")
    if result.returncode == 5 or "no tests ran" in result.stdout:
        raise SystemExit(f"{name}: no tests ran\n{result.stdout}")
    return result.returncode != 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("faults", nargs="*", default=sorted(FAULTS))
    args = parser.parse_args()
    missed = []
    for name in args.faults:
        caught = run(name)
        print(f"{name:32} {'caught' if caught else 'MISSED'}", flush=True)
        if not caught:
            missed.append(name)
    print(f"{len(args.faults) - len(missed)} of {len(args.faults)} caught")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
