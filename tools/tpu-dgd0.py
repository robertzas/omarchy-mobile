#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the DGD0 registration-info FlatBuffer for the Edge TPU bring-up.

The current build is the three-interpreter DGD0 for the full DWS0 graph
(`out/tpu/dgd0-m15-buf.bin`, 412 B; type 3 still status 3, U601-U606). The
root's f2 slot at 0x0C is a uoffset to the interpreters vector at 0x20; its
length is the interpreter count. The registration parser divides that count
by the graph's cluster count (3) and rejects a remainder, so the full graph
wants three interpreters. Each model entry needs a distinct type (0, 1, 2);
a duplicate returns status 3.

The m15 Buffer offsets, from the DGD0 start:

  element bases 0x50/0xB4/0x118, sizes 0x58/0xBC/0x120
  entry bases   0x84/0xE8/0x14C, sizes 0x8C/0xF0/0x154
  entry types   0x7C/0xE0/0x144

The one-entry m10 build used 0x48/0x50 and 0x7C/0x84; the m15 build is the
three-entry layout. The client's VII_DGD0EARLY maps the DGD0 before the
16 MiB scratch (0xffffe000), where the firmware allocator does not overwrite
it (U597).

--exe appends the root field-1 executable chain recovered from
`libdarwinn_hal.so` (loaded addresses; the HAL's .text starts at 0xc52480):

  0x211b4b0  root builder: builds the root's two vectors and ends with DGD0
  0x211b630  interpreter element builder
  0x211b6c0  executable element builder: reads the root struct's executables
             vector at +0x18, then calls 0x211b6f0
  0x211b6f0  w19 = element[0] (field 0, an int); element[8] = a nested root
             struct; if present, calls 0x211b4b0 recursively and adds
             field 0 = w19, field 1 = the nested DGD0 table

The builder adds the executable's nested DGD0 at the field id in the
executable element's first word (`0x211b6f0` w19), so the executable table
has one field: field 0 = the nested root table, not an int. The earlier
f0-int/f1-nested shape was wrong (U605). --exe builds the nested root with
two zero-length vectors. The outer root f1 points at a one-element
executables vector.

See `--help` for `--interpreters`, `--exe` and the output path. Copy the
result to the phone and pass it to tools/tpu-vii.c as VII_LOWDGD0.
"""

import argparse
import struct
from pathlib import Path

# The 140-byte m9 DGD0; build_base() links its orphaned models vector.
BASE = bytes.fromhex(
    "100000004447443008000c0004000800"
    "080000000c0000001c00000000000000"
    "01000000180000000a00180004000000"
    "08000000000000000000000014000000"
    "18000000000000000000000080f24300"
    "00000000000000000100000018000000"
    "0a001800000000000800000000000000"
    "00000000140000000000000000000000"
    "0000000080f2430000000000"
)


def build_base() -> bytearray:
    if len(BASE) != 0x8C:
        raise SystemExit(f"base is {len(BASE)} bytes, expected 140")
    d = bytearray(BASE)
    # The interpreter element (table at 0x3c) field 0 at 0x40 is a uoffset
    # to the models vector at 0x58. The m9 capture left it 0, so the vector
    # (length 1 at 0x58, entry at 0x74) was orphaned and the registration
    # handler counted no models. Link it (U601).
    d[0x40:0x44] = struct.pack("<I", 0x58 - 0x40)
    return d


def build_executable(base: bytearray) -> bytearray:
    """Append root f1 = [ {f0: empty nested root DGD0} ]."""
    d = bytearray(base)
    assert len(d) == 0x8C

    # Root f1 at 0x18 points at the new executables vector at 0x94.
    d[0x18:0x1C] = struct.pack("<I", 0x94 - 0x18)

    # 0x8C: executable table vtable: len 6, object 8, one field at 4.
    d += struct.pack("<3H", 6, 8, 4) + b"\x00\x00"
    # 0x94: executables vector, one element at 0x9C.
    d += struct.pack("<II", 1, 0x9C - 0x98)
    # 0x9C: executable table: vtable at 0x8C, f0 = nested root at 0xB0.
    d += struct.pack("<iI", 0x8C - 0x9C, 0xB0 - 0xA0)
    # 0xA4: nested root vtable, two fields.
    d += struct.pack("<4H", 8, 12, 4, 8)
    # 0xAC..0xAF: gap.
    d += b"\x00" * 4
    # 0xB0: nested root table: f0 at 0xC0, f1 at 0xC8.
    d += struct.pack("<iII", 0xAC - 0xB0, 0xC0 - 0xB4, 0xC8 - 0xB8)
    # 0xBC..0xBF: gap; 0xC0/0xC8: two empty vectors.
    d += b"\x00" * 4
    d += struct.pack("<I", 0)
    d += b"\x00" * 4
    d += struct.pack("<I", 0)
    if len(d) != 0xCC:
        raise SystemExit(f"executable DGD0 is {len(d)} bytes, expected 204")
    return d


def build_interpreters(n: int) -> bytearray:
    """Build a DGD0 with n copies of the interpreter/model-entry chain.

    A graph compiled for N clusters needs N interpreters; the firmware's
    registration parser divides the count by the graph's cluster count and
    rejects a remainder (0x10027822). The block template is the m9
    interpreter chain (0x28-0x8B): its element field 0 links the models
    vector at block+0x30, the element Buffer size is the graph, and the
    entry Buffer size is the model info (0x614). The client patches the
    Buffer bases with VII_DGDPATCH.
    """
    if n < 1:
        raise SystemExit("at least one interpreter")
    d = bytearray(BASE[:0x20])
    # The registration parser reads the root's field at byte 0x0C (f2) and
    # counts interpreters from its target. The m9 root left it 0, which is
    # the "Number of interpreters cannot be 0" path (U603).
    d[0x1C:0x20] = struct.pack("<I", 4)  # f2 -> the interpreters vector at 0x20
    block0 = 0x24 + 4 * n
    d += struct.pack("<I", n)
    for i in range(n):
        target = block0 + i * 0x64 + 0x14
        elem = 0x24 + 4 * i
        d += struct.pack("<I", target - elem)
    block = bytearray(BASE[0x28:0x8C])
    if len(block) != 0x64:
        raise SystemExit(f"interpreter block is {len(block)} bytes, expected 100")
    block[0x18:0x1C] = struct.pack("<I", 0x18)
    block[0x28:0x2C] = struct.pack("<I", 0x43F280)  # element f2 size
    block[0x5C:0x60] = struct.pack("<I", 0x614)     # entry f2 size
    for i in range(n):
        b = bytearray(block)
        # Entry table f0 at DGD0 0x74 is the model-entry type; the parser
        # keys its per-type list on it and rejects a duplicate (U604).
        b[0x4C:0x50] = struct.pack("<I", i)
        d += b
    return d


def append_executable(d: bytearray, at: int) -> bytearray:
    """Append root f1 = [ {f0: nested root DGD0} ] at the current end."""
    if len(d) != at:
        raise SystemExit(f"DGD0 is {len(d)} bytes, executable expected at {at}")
    # Root f1 points at the executables vector at at+8; the table's vtable
    # sits at at, just before it.
    d[0x18:0x1C] = struct.pack("<I", at + 8 - 0x18)
    # at+0x00: executable vtable: len 6, object 8, one field at 4.
    d += struct.pack("<3H", 6, 8, 4) + b"\x00\x00"
    # at+0x08: executables vector, one element at at+0x10.
    d += struct.pack("<II", 1, 4)
    # at+0x10: executable table, f0 = nested root at at+0x24.
    d += struct.pack("<iI", -0x10, 0x10)
    # at+0x18: nested root vtable, two fields.
    d += struct.pack("<4H", 8, 12, 4, 8)
    d += b"\x00" * 4
    # at+0x24: nested root table: f0 at at+0x34, f1 at at+0x3C.
    d += struct.pack("<iII", -0x0C, 0x0C, 0x10)
    d += b"\x00" * 4
    d += struct.pack("<I", 0)
    d += b"\x00" * 4
    d += struct.pack("<I", 0)
    return d


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--interpreters",
        type=int,
        default=1,
        help="copies of the interpreter/model-entry chain (one per cluster)",
    )
    ap.add_argument(
        "--exe",
        action="store_true",
        help="append the root f1 executable with a nested empty root DGD0",
    )
    ap.add_argument(
        "--out",
        default=None,
        help="output path (default out/tpu/dgd0-m10-exe.bin with --exe, "
        "out/tpu/dgd0-m9.bin without)",
    )
    args = ap.parse_args()

    d = build_interpreters(args.interpreters)
    if args.exe:
        d = append_executable(
            d, 0x24 + 4 * args.interpreters + 0x64 * args.interpreters)
    out = Path(args.out or (
        f"out/tpu/dgd0-i{args.interpreters}{'-exe' if args.exe else ''}.bin"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(d)
    print(f"{out}: {len(d)} bytes, {args.interpreters} interpreter(s)")


if __name__ == "__main__":
    main()
