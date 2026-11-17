#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read and patch the VII command payloads the janeiro firmware parses.

The payload is a FlatBuffer whose field 1 is the command type (5 = the setup
command measured in U538). The stock HAL's setup command (`hal-sync.bin`) is
the template: root table 20, vtable 10, field 1 at table+7, field 2 a table
holding the global scratch list (count u32 at 52, {u64 base @56, u64 size @64}).

The gate (`0x10003360`) dispatches on field 1 when the setup is done, so a type
probe is the same 128-byte command with one byte changed. This tool prints the
type and its byte, and patches it without rebuilding the FlatBuffer.

Usage:
  tools/tpu-cmd.py show out/tpu-live/hal-sync.bin
  tools/tpu-cmd.py type out/tpu-live/hal-sync.bin 3 -o out/tpu/cmd-t3.bin
  tools/tpu-cmd.py type out/tpu-live/hal-sync.bin 5 --base 0xfe000000 \\
      --size 0x1000000 -o out/tpu/setup-fe-16m.bin
"""
import argparse
import struct
import sys


def u16(b, o):
    return struct.unpack_from("<H", b, o)[0]


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def fields(b, table):
    """Return (vtable offset, list of field offsets)."""
    vt = table - struct.unpack_from("<i", b, table)[0]
    n = (u16(b, vt) - 4) // 2
    return vt, [u16(b, vt + 4 + 2 * i) for i in range(n)]


def describe(b):
    root = u32(b, 0)
    vt, f = fields(b, root)
    info = {"len": len(b), "root": root, "vtable": vt, "fields": f}
    if len(f) > 1 and f[1]:
        info["type_byte_offset"] = root + f[1]
        info["type"] = b[root + f[1]]
    if len(f) > 2 and f[2]:
        at = root + f[2]
        tgt = at + u32(b, at)
        info["field2_table"] = tgt
        v2, f2 = fields(b, tgt)
        info["field2_fields"] = f2
        if len(f2) > 0 and f2[0]:
            vat = tgt + f2[0]
            vec = vat + u32(b, vat)
            count = u32(b, vec)
            info["scratch_count"] = count
            info["scratches"] = [
                struct.unpack_from("<QQ", b, vec + 4 + 16 * i)
                for i in range(min(count, 4))
            ]
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("show", "type"))
    ap.add_argument("file")
    ap.add_argument("value", nargs="?", type=lambda s: int(s, 0))
    ap.add_argument("-o", "--out")
    ap.add_argument("--base", type=lambda s: int(s, 0))
    ap.add_argument("--size", type=lambda s: int(s, 0))
    a = ap.parse_args()

    with open(a.file, "rb") as f:
        b = bytearray(f.read())
    info = describe(b)
    print(f"{a.file}: len {info['len']} root {info['root']} "
          f"vtable {info['vtable']} fields {info['fields']}")
    if "type" in info:
        print(f"  field1 (type) = {info['type']} at byte "
              f"{info['type_byte_offset']}")
    if "scratch_count" in info:
        print(f"  field2 table {info['field2_table']} fields "
              f"{info['field2_fields']} scratch count {info['scratch_count']}")
        for i, (base, size) in enumerate(info["scratches"]):
            print(f"    scratch {i}: base 0x{base:x} size 0x{size:x} "
                  f"({size >> 20} MiB)")
    if a.mode == "show":
        return 0
    if a.value is None or "type_byte_offset" not in info:
        print("tpu-cmd: need a value and a payload with field 1", file=sys.stderr)
        return 2
    b[info["type_byte_offset"]] = a.value & 0xFF
    if a.base is not None or a.size is not None:
        # The scratch list is field 2's table, field 0's vector; rewrite it
        # only when asked, keeping every other byte of the template.
        at = info["field2_table"]
        v2, f2 = fields(b, at)
        vat = at + f2[0]
        vec = vat + u32(b, vat)
        base = a.base if a.base is not None else struct.unpack_from("<Q", b, vec + 4)[0]
        size = a.size if a.size is not None else struct.unpack_from("<Q", b, vec + 12)[0]
        struct.pack_into("<QQ", b, vec + 4, base, size)
        print(f"  rewrote scratch 0: base 0x{base:x} size 0x{size:x}")
    if a.out:
        with open(a.out, "wb") as f:
            f.write(b)
        print(f"wrote {a.out} ({len(b)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
