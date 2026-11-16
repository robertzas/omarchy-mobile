#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the Edge TPU firmware's setup command (type 5) with a scratch vector.

The stock HAL's 128-byte setup command (`hal-sync.bin`, captured from
libdarwinn_hal) decodes as:

    root table 20, vtable 10: field 0 at +8 (uoffset 48 -> 76),
    field 1 at +7 (u8, must be 5), field 2 at +12 (uoffset to a table at 44
    whose field 0 is the u32 4).  At 76 the field-0 vector has length 0: the
    "no global scratches were provided in setup command" case.  A struct at
    52 holds 0xfff00000 / 0x100000, the A17 legacy scratch address, which is
    not mapped on this phone.

The firmware reads the vector as 16-byte entries, base then size (the layout
U468 read from the ImageConfig non-secure region).  This tool rewrites only
the vector, leaving every other byte as captured, so a boot compares one
variable.

Usage:
  tools/tpu-setup-payload.py -o out/tpu/setup-scratch.bin \
      --base 0x12000000 --size 0x1200000
  tools/tpu-setup-payload.py --show out/tpu/hal-sync.bin

`--entries N` emits N identical entries (a repeat of --base/--size), for the
case where the firmware wants a list rather than one range.
"""
import argparse
import struct
import sys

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
    f0 = root + fields[0]
    target = f0 + u32(f0)
    n = u32(target)
    print(f"field0 at {f0} -> vector at {target}, length {n}")
    for i in range(n):
        base, size = struct.unpack_from("<QQ", b, target + 4 + 16 * i)
        print(f"  scratch {i}: base 0x{base:x} size 0x{size:x} ({size >> 20} MiB)")
    print(f"field1 (type) = {b[root + fields[1]]}, field2 at {root + fields[2]}")


def build(base, size, entries):
    b = load_hal_sync()
    end = VECTOR + 4 + 16 * entries
    if end > len(b):
        b += bytes(end - len(b))
    struct.pack_into("<I", b, VECTOR, entries)
    for i in range(entries):
        struct.pack_into("<QQ", b, VECTOR + 4 + 16 * i, base, size)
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
