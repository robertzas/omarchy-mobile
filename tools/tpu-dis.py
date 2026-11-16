#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Annotated Thumb-2 disassembly of the Edge TPU firmware (CP3A by default).

The image starts with a 4 KiB TPUF header that is not mapped; the body is
loaded at 0x10000000, so runtime VA = file offset + 0x0FFFF000 and
file offset = VA - 0x0FFFF000. Every address printed by older notes is
file-derived (0x1000 too high as a runtime VA); read TPU-PLAN.md section 2.

Usage:
  tools/tpu-dis.py 0x100b2a20 [COUNT]
  FW=logs/tpu/fw/other.fw tools/tpu-dis.py 0x10003360
"""
import os
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_OP_IMM, CS_OP_MEM

FW = os.environ.get("FW", "logs/tpu/fw/cp3a-7ea9100f.fw")
BASE = 0x0FFFF000
img = open(FW, "rb").read()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md.detail = True


def u32(va):
    return struct.unpack_from("<I", img, va - BASE)[0]


def cstr(va):
    o = va - BASE
    if not (0 <= o < len(img)):
        return None
    e = img.find(b"\0", o)
    s = img[o:e]
    if 2 < len(s) < 200 and all(32 <= c < 127 for c in s):
        return s.decode()
    return None


def annotate(ins):
    ops = ins.operands
    if ins.mnemonic.startswith("ldr") and len(ops) >= 2 and ops[1].type == CS_OP_MEM:
        base = ins.reg_name(ops[1].mem.base) if ops[1].mem.base else ""
        if base == "pc":
            la = ((ins.address + 4) & ~3) + ops[1].mem.disp
            try:
                w = u32(la)
            except Exception:
                return ""
            s = cstr(w)
            return f'; {w:#x} "{s}"' if s else f"; {w:#x}"
    if ins.mnemonic.startswith("movw") and len(ops) == 2 and ops[1].type == CS_OP_IMM:
        s = cstr(ops[1].imm & 0xFFFFFFFF)
        return f' ; ="{s}"' if s else ""
    return ""


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    va = int(sys.argv[1], 0)
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 220
    for ins in md.disasm(img[va - BASE: va - BASE + n * 4], va):
        print(f"{ins.address:08x}: {ins.bytes.hex():<12} {ins.mnemonic:<9}{ins.op_str}{annotate(ins)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
