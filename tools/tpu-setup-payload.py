#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""tpu-setup-payload: build the Edge TPU firmware's type-1 setup command.

The firmware refuses every VII command until its one-time setup has run
(TPU-PLAN U151/U163). The Tachyon core sends a legacy setup the firmware reads
as type 0, and the A17 HAL's builder is the only stock producer of the type-1
command; its serializer (TPU-PLAN U162) builds a 13-slot table whose field 2 is
a vector of 16-byte entries and field 3 a vector of 64-byte entries.

This writes that flatbuffer as a raw payload, so tools/edgetpu-run can submit it
through the driver (`edgetpu-run mapped 0 FILE`) and the firmware's own log line
in dmesg says what it still wants: "No global scratches were provided in setup
command.", "Global scratch is too small...", or the pre-setup gate.

Layout, taken from the A17 HAL's own CreateCommand (0x14dff4c) rather than the
client's build_setup(): root Command table at 36 (vtable at 24) with field 0 a
vector<u64> offset, field 1 the union type as a u8, and field 2 the union value
as a uoffset.  The client wrote the type in field 2 and the value in field 3, so
the firmware read field 1 as absent and answered "received a command of type 0"
(TPU-PLAN U175).  The setup table stays at 96 (vtable at 56) with 13 slots, the
scratch vector at 160 and the resource vector at 224.
"""
import argparse
import struct


def ranges(text):
    out = []
    for item in text.split(","):
        if not item:
            continue
        addr, size = item.split(":")
        out.append((int(addr, 0), int(size, 0)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scratch", default="0x10000000:0x1000000,"
                    "0x11000000:0x10000,0x11010000:0x10000",
                    help="comma-separated address:size scratch ranges")
    ap.add_argument("--resources", default="", help="address:size pairs")
    ap.add_argument("--cluster", type=lambda s: int(s, 0), default=0,
                    help="value for the 4-byte slot field 0 (cluster bitset?)")
    ap.add_argument("--seq", type=lambda s: int(s, 0), default=0)
    ap.add_argument("--type", type=lambda s: int(s, 0), default=1,
                    help="union type byte (1 = setup)")
    ap.add_argument("--out", default="setup-t1.bin")
    ap.add_argument("--legacy-wrapper", action="store_true",
                    help="write the client's old root layout (type in field 2,"\
                         " value in field 3) instead of the HAL's")
    ap.add_argument("--type-field", type=int, default=1,
                    help="root table slot holding the union type (u8)")
    ap.add_argument("--value-field", type=int, default=2,
                    help="root table slot holding the union value (uoffset)")
    ap.add_argument("--no-value", action="store_true",
                    help="write only the type slot, as a field-presence probe")
    ap.add_argument("--hal-layout", action="store_true",
                    help="the A17 sync command's exact root layout: field 0 a"
                         " vector uoffset at +8, field 1 the type u8 at +7,"
                         " field 2 the union uoffset at +12 (TPU-PLAN U462)")
    args = ap.parse_args()

    scr = ranges(args.scratch)
    res = ranges(args.resources)
    b = bytearray(512)

    def u16(off, v):
        struct.pack_into("<H", b, off, v)

    def u32(off, v):
        struct.pack_into("<I", b, off, v)

    def u64(off, v):
        struct.pack_into("<Q", b, off, v)

    u32(0, 36)
    if args.legacy_wrapper:
        # Client layout: seq u64, privileged u8, union type, union.
        u16(24, 0x0C)
        u16(26, 0x18)
        u16(28, 4)
        u16(30, 12)
        u16(32, 13)
        u16(34, 16)
        u32(36, 12)             # soffset back to vtable 24
        u64(40, args.seq)
        b[48] = 1               # privileged
        b[49] = args.type & 0xFF    # union type
        u32(52, 96 - 52)        # union table at 96
    elif args.hal_layout:
        # The layout the firmware is known to parse (U462, decoded from the
        # A17 HAL's own 128-byte type-5 sync): vtable 10 bytes, object 16,
        # field 0 at +8 (vector), field 1 at +7 (u8 type), field 2 at +12
        # (union uoffset).  The u8 sits in the padding the 4-byte slots leave.
        u16(24, 10)
        u16(26, 16)
        u16(28, 8)              # field 0: vector uoffset at table+8
        u16(30, 7)              # field 1: type u8 at table+7
        u16(32, 12)             # field 2: union uoffset at table+12
        u32(36, 36 - 24)        # soffset back to the vtable at 24
        u32(44, 156 - 44)       # field 0 -> scratch vector at 156
        b[43] = args.type & 0xFF
        u32(48, 96 - 48)        # field 2 -> setup table at 96
    else:
        # The HAL's CreateCommand: field 0 vector<u64>, field 1 type u8,
        # field 2 union uoffset.  --type-field/--value-field move the two
        # present fields for the schema sweep; every field gets a 4-byte
        # slot, so (1, 2) reproduces the layout tested in U175.
        present = {args.type_field}
        if not args.no_value:
            present.add(args.value_field)
        n = max(present) + 1
        vt = 24 if n <= 4 else 8
        u16(vt, 4 + 2 * n)
        u16(vt + 2, 4 + 4 * n)
        for i in range(n):
            u16(vt + 4 + 2 * i, 4 + 4 * i if i in present else 0)
        u32(36, 36 - vt)        # soffset back to the vtable
        b[36 + 4 + 4 * args.type_field] = args.type & 0xFF
        if not args.no_value:
            vo = 36 + 4 + 4 * args.value_field
            u32(vo, 96 - vo)    # union table at 96

    # Setup table at 96, vtable at 56: 13 slots, field 2 and field 3 vectors.
    u16(56, 4 + 2 * 13)
    u16(58, 24)
    u16(64, 16)                 # field 2 offset
    u16(66, 20)                 # field 3 offset
    u32(96, 96 - 56)
    u32(96 + 16, 156 - (96 + 16))
    u32(96 + 20, 220 - (96 + 20))
    if args.cluster:
        # Field 0 is a 4-byte slot (TPU-PLAN U162: fields 0/1/10 are 4-byte).
        u16(62, 8)              # field 0 offset
        u32(96 + 8, args.cluster)

    # Field 2: the vector's length at 156 (4 mod 8), data at 160 (8-aligned),
    # so a FlatBuffer reader sees the entries at length+4 = 160. The old
    # builder put the length at 160 and the entries at 168 while the uoffset
    # still pointed at 160, so the firmware read the 4 padding bytes and every
    # entry shifted; that is the first suspect for 9/0x14140000.
    u32(156, len(scr))
    for i, (addr, size) in enumerate(scr):
        u64(160 + 16 * i, addr)
        u64(160 + 16 * i + 8, size)

    # Field 3: 64-byte entries (the HAL sends one per resource).
    u32(220, len(res))
    for i, (addr, size) in enumerate(res):
        base = 224 + 64 * i
        u64(base, addr)
        u64(base + 8, size)

    with open(args.out, "wb") as f:
        f.write(bytes(b[:256]))
    print(f"{args.out}: {len(scr)} scratch ranges, {len(res)} resources, "
          f"type {args.type}")
    for addr, size in scr:
        print(f"  scratch {addr:#x} + {size:#x}")
    for addr, size in res:
        print(f"  resource {addr:#x} + {size:#x}")


if __name__ == "__main__":
    main()
