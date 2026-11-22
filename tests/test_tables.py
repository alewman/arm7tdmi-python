# SPDX-License-Identifier: MIT
"""The decode tables: generated, current, and decoding the encodings the data sheet gives."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from arm7tdmi_python._tables import ARM_HANDLERS, THUMB_HANDLERS

ROOT = Path(__file__).resolve().parents[1]


def arm(op: int) -> str:
    return ARM_HANDLERS[((op >> 16) & 0xFF0) | ((op >> 4) & 0xF)]


def thumb(op: int) -> str:
    return THUMB_HANDLERS[op >> 6]


def test_generated_module_is_current():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "gen_tables.py"), "--check"], check=False
    )
    assert result.returncode == 0, "run scripts/gen_tables.py"


def test_sizes():
    assert len(ARM_HANDLERS) == 4096
    assert len(THUMB_HANDLERS) == 1024


@pytest.mark.parametrize(
    ("op", "name"),
    [
        (0xE0810002, "_arm_add"),  # ADD r0, r1, r2
        (0xE2810001, "_arm_add"),  # ADD r0, r1, #1
        (0xE1A0F311, "_arm_mov"),  # MOV pc, r1, LSL r3
        (0xE10F0000, "_arm_mrs"),
        (0xE129F000, "_arm_msr"),
        (0xE328F00F, "_arm_msr"),  # MSR CPSR_f, #imm
        (0xE1500002, "_arm_cmp"),
        (0xE0000291, "_arm_mul"),
        (0xE0203291, "_arm_mla"),
        (0xE0854291, "_arm_umull"),
        (0xE0C54291, "_arm_smull"),
        (0xE0E54291, "_arm_smlal"),
        (0xE0A54291, "_arm_umlal"),
        (0xE1010092, "_arm_swp"),
        (0xE1410092, "_arm_swp"),
        (0xE12FFF10, "_arm_bx"),
        (0xE1D100B0, "_arm_ldrh"),
        (0xE1C100B0, "_arm_strh"),
        (0xE1D100D0, "_arm_ldrsb"),
        (0xE1D100F0, "_arm_ldrsh"),
        (0xE1C100D0, "_arm_ldrd"),
        (0xE1C100F0, "_arm_strd"),
        (0xE5910000, "_arm_ldr"),
        (0xE5C10000, "_arm_strb"),
        (0xE7910002, "_arm_ldr"),  # register offset
        (0xE7F000F0, "_arm_undefined"),
        (0xE8BD8000, "_arm_ldm"),
        (0xE92D4000, "_arm_stm"),
        (0xEA000000, "_arm_b"),
        (0xEB000000, "_arm_bl"),
        (0xED900000, "_arm_ldc"),
        (0xED800000, "_arm_stc"),
        (0xEE000000, "_arm_cdp"),
        (0xEE100E10, "_arm_mrc"),
        (0xEE000E10, "_arm_mcr"),
        (0xEF000000, "_arm_swi"),
    ],
)
def test_arm_decode(op, name):
    assert arm(op) == name


@pytest.mark.parametrize(
    ("op", "name"),
    [
        (0x0048, "_thumb_lsl_imm"),
        (0x1888, "_thumb_add3"),
        (0x1E48, "_thumb_sub3"),
        (0x2001, "_thumb_mov_imm"),
        (0x4088, "_thumb_lsl"),
        (0x4348, "_thumb_mul"),
        (0x4248, "_thumb_neg"),
        (0x4448, "_thumb_add_hi"),
        (0x460A, "_thumb_mov_hi"),  # H1 = H2 = 0 executes (U19)
        (0x4708, "_thumb_bx"),
        (0x4788, "_thumb_bx"),  # H1 = 1 is a plain BX (U19)
        (0x4801, "_thumb_ldr_pc"),
        (0x5888, "_thumb_ldr_reg"),
        (0x5E88, "_thumb_ldsh_reg"),
        (0x6808, "_thumb_ldr_imm"),
        (0x8808, "_thumb_ldrh_imm"),
        (0x9801, "_thumb_ldr_sp"),
        (0xA001, "_thumb_add_pc_rel"),
        (0xA801, "_thumb_add_sp_rel"),
        (0xB081, "_thumb_add_sp"),
        (0xB500, "_thumb_push"),
        (0xBD00, "_thumb_pop"),
        (0xBE00, "_thumb_undefined"),  # ARMv5's BKPT
        (0xC101, "_thumb_stmia"),
        (0xC901, "_thumb_ldmia"),
        (0xD0FE, "_thumb_bcc"),
        (0xDE00, "_thumb_undefined"),  # C7, user decision 4
        (0xDF00, "_thumb_swi"),
        (0xE7FE, "_thumb_b"),
        (0xE800, "_thumb_undefined"),  # C8, user decision 4
        (0xF000, "_thumb_bl_prefix"),
        (0xF800, "_thumb_bl_suffix"),
    ],
)
def test_thumb_decode(op, name):
    assert thumb(op) == name
