#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the Edge TPU firmware's setup command (type 5) with a scratch list.

The stock HAL's 128-byte setup command (`hal-sync.bin`, captured from
libdarwinn_hal) decodes as: root table 20, vtable 10, field 1 at +7 = 5, and
field 2 a uoffset to a table at 44 whose field 0 names the global scratches.
That list is count u32 at 52 and a 16-byte entry at 56 = {u64 base, u64
size}; the stock base 0xfff00000 is not mappable on this phone, so the base
must be rewritten to the iova the driver actually gives.

Measured 2026-11-16 (U533/U534): the handler at 0x100b2a20 reads base at 56
and size at 64. Writing them at 52/60 makes the firmware log
"Cannot create a valid buffer with address ... and size ..." and return 9.
This tool rewrites only the list, leaving every other byte as captured, so a
boot compares one variable.

Usage:
  tools/tpu-setup-payload.py -o out/tpu/setup-ffe.bin \
      --base 0xffe00000 --size 0x100000
  tools/tpu-setup-payload.py --show out/tpu/hal-sync.bin

`--entries N` emits N identical entries, for a list rather than one range.
"""
import argparse
import struct
import sys

# Where the CP3A firmware's setup handler reads the scratch list. Measured on
# the phone (U533, 2026-11-16): the gate passes the payload's field 2 target to
# the handler at 0x100b2a20, and the handler reads a u64 base at 56 and a u64
# size at 64, then constructs a Buffer from them. Writing anywhere else makes
# it log "Cannot create a valid buffer with address ... and size ...".
ENTRY = 56
# The root table's field 0 (at 76) is NOT read by the CP3A handler; it holds
# the stock HAL's empty vector. Kept only so --show can decode it.
VECTOR = 76  # field 0's uoffset 48 from the table at 20


def load_hal_sync():
    for p in ("out/tpu/hal-sync.bin", "out/tpu-live/hal-sync.bin"):
        try:
            with open(p, "rb") as f:
                return bytearray(f.read())
        except FileNotFoundError:
            continue
    sys.exit("no hal-sync.bin under out/tpu/")


def show(b):
    def u32(o):
        return struct.unpack_from("<I", b, o)[0]
    root = u32(0)
    vt = root - u32(root)
    vsize = struct.unpack_from("<H", b, vt)[0]
    fields = [struct.unpack_from("<H", b, vt + 4 + 2 * i)[0]
              for i in range((vsize - 4) // 2)]
    print(f"len {len(b)} root {root} vtable {vt} fields {fields}")
    print(f"scratch count @52 = {u32(52)}")
    for i in range(min(u32(52), 4)):
        base, size = struct.unpack_from("<QQ", b, ENTRY + 16 * i)
        print(f"  scratch {i}: base 0x{base:x} size 0x{size:x} ({size >> 20} MiB)")
    print(f"field1 (type) = {b[root + fields[1]]}, field2 at {root + fields[2]}")


def build(base, size, entries):
    b = load_hal_sync()
    end = ENTRY + 16 * entries
    if end > len(b):
        b += bytes(end - len(b))
    struct.pack_into("<I", b, 52, entries)
    for i in range(entries):
        struct.pack_into("<QQ", b, ENTRY + 16 * i, base, size)
    return b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out")
    ap.add_argument("--base", type=lambda s: int(s, 0), default=0x12000000)
    ap.add_argument("--size", type=lambda s: int(s, 0), default=0x1200000)
    ap.add_argument("--entries", type=int, default=1)
    ap.add_argument("--show", metavar="FILE", help="decode a payload instead")
    a = ap.parse_args()
    if a.show:
        with open(a.show, "rb") as f:
            show(f.read())
        return
    b = build(a.base, a.size, a.entries)
    show(b)
    if a.out:
        with open(a.out, "wb") as f:
            f.write(b)
        print(f"wrote {a.out} ({len(b)} bytes)")


if __name__ == "__main__":
    main()
