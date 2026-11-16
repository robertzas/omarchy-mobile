#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Find every site in the CP3A Edge TPU firmware that names a given address.

The image's runtime layout is: body (file offset 0x1000) at 0x10000000, so
runtime VA = file offset + 0x0FFFF000. The 4 KiB TPUF header is not mapped.
Absolute addresses appear two ways:

  * as a literal-pool word (u32, already a runtime VA), and
  * as a movw/movt pair (imm16 = the runtime VA's low/high half).

Both are found here without a linear disassembly, because a whole-image
Capstone sweep desynchronises in the data (TPU-PLAN, rev 92 note).

Usage:
  tools/tpu-xref.py 0x100efefc ...       one line per site, with the string
  tools/tpu-xref.py --strings setup      find the address of every string
                                         containing a needle, then xref it
"""
import struct
import sys

FW = "logs/tpu/fw/cp3a-7ea9100f.fw"
BASE = 0x0FFFF000
img = open(FW, "rb").read()


def cstr(va):
    o = va - BASE
    if not (0 <= o < len(img)):
        return None
    e = img.find(b"\0", o)
    s = img[o:e]
    if 2 < len(s) < 200 and all(32 <= c < 127 for c in s):
        return s.decode()
    return None


def movw_hw(imm16, rd):
    imm4, i, imm3, imm8 = (imm16 >> 12) & 0xF, (imm16 >> 11) & 1, (imm16 >> 8) & 7, imm16 & 0xFF
    return struct.pack("<H", 0xF240 | (i << 10) | imm4), struct.pack("<H", (imm3 << 12) | (rd << 8) | imm8)


def movt_hw(imm16, rd):
    imm4, i, imm3, imm8 = (imm16 >> 12) & 0xF, (imm16 >> 11) & 1, (imm16 >> 8) & 7, imm16 & 0xFF
    return struct.pack("<H", 0xF2C0 | (i << 10) | imm4), struct.pack("<H", (imm3 << 12) | (rd << 8) | imm8)


def find(va):
    sites = []
    lit = struct.pack("<I", va & 0xFFFFFFFF)
    o = 0
    while True:
        o = img.find(lit, o)
        if o < 0:
            break
        # only plausible literal pools (4-byte aligned) in the data half
        if o % 4 == 0:
            sites.append(("lit", o + BASE))
        o += 1
    lo, hi = va & 0xFFFF, (va >> 16) & 0xFFFF
    for rd in range(16):
        w1, w2 = movw_hw(lo, rd)
        pat = w1 + w2
        o = 0
        while True:
            o = img.find(pat, o)
            if o < 0:
                break
            t1, t2 = movt_hw(hi, rd)
            win = img[o + 4:o + 4 + 96]
            j = win.find(t1 + t2)
            if j >= 0 and j % 2 == 0:
                sites.append(("movw/movt", o + BASE))
            o += 1
    return sites


def strings_with(needle):
    out, o = [], 0
    while True:
        o = img.find(needle.encode(), o)
        if o < 0:
            break
        s = cstr(o + BASE)
        if s:
            out.append((o + BASE, s))
        o += 1
    return out


def main():
    args = sys.argv[1:]
    if args and args[0] == "--strings":
        for va, s in strings_with(args[1] if len(args) > 1 else "setup"):
            print(f'{va:#010x} "{s}"')
        return
    targets = [int(a, 0) for a in args] or [0x100EFEFC, 0x100F00FC, 0x100F0138, 0x100F00AC, 0x100F0070]
    for va in targets:
        s = cstr(va)
        print(f'== {va:#010x} ' + (f'"{s}"' if s else "(not a string)"))
        for kind, at in find(va):
            print(f"   {kind:10s} @ {at:#010x} (file {at - BASE:#x})")


if __name__ == "__main__":
    main()
