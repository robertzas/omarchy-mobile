#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Extract the serialized DarwiNN Executable from a compiled .tflite model.

An Edge TPU-compiled .tflite keeps the compiled device program in the model:
the TPU subgraph's operator carries a custom code and its `custom_options`
buffer holds the serialized program.  On the Pixel's janeiro firmware that
program is the `platforms.darwinn.Executable` FlatBuffer (file identifier
"DWN1", schema `executable/executable.fbs` in google-coral/libedgetpu).  A
header-only container ("DGC0" / "DWS0", what the Tachyon compiler emits) is
also recognised and reported, so the two are never confused.

This tool does not need TensorFlow: it walks the TFLite FlatBuffer directly
with the schema's field numbers (schema.fbs: Model, SubGraph, Operator,
OperatorCode, Buffer).

Usage:
  tools/tpu-tflite-exec.py list MODEL.tflite
  tools/tpu-tflite-exec.py extract MODEL.tflite -o out/tpu/executable.bin
  tools/tpu-tflite-exec.py scan FILE          # raw DWN1/DGC0/DWS0 markers
"""
import argparse
import hashlib
import struct
import sys

MARKERS = (b"DWN1", b"DGC0", b"DWS0", b"DGD0")


def u8(b, o):
    return b[o]


def u16(b, o):
    return struct.unpack_from("<H", b, o)[0]


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def i32(b, o):
    return struct.unpack_from("<i", b, o)[0]


def table(b, at):
    """Return (vtable, [field byte offsets]) for a table, or None."""
    if at <= 0 or at + 4 > len(b):
        return None
    vt = at - i32(b, at)
    if vt < 0 or vt + 4 > len(b):
        return None
    n = (u16(b, vt) - 4) // 2
    if n < 0 or vt + 4 + 2 * n > len(b):
        return None
    offs = [u16(b, vt + 4 + 2 * i) for i in range(n)]
    return vt, offs


def field(b, at, offs, i):
    return at + offs[i] if i < len(offs) and offs[i] else 0


def indirect(b, at):
    if not at or at + 4 > len(b):
        return 0
    tgt = at + u32(b, at)
    return tgt if 0 < tgt <= len(b) else 0


def vector(b, at):
    """Return (start of elements, count) for a vector field."""
    if not at:
        return 0, 0
    vec = at + u32(b, at)
    return vec + 4, u32(b, vec)


def string(b, at):
    if not at or at + 4 > len(b):
        return ""
    s = at + u32(b, at)
    if s + 4 > len(b):
        return ""
    n = u32(b, s)
    if s + 4 + n > len(b):
        return ""
    return b[s + 4: s + 4 + n].decode("utf-8", "replace")


def root_table(b):
    return u32(b, 0)


def scan_markers(b):
    out = []
    for m in MARKERS:
        at = b.find(m)
        while at >= 0:
            out.append((at, m.decode()))
            at = b.find(m, at + 1)
    out.sort()
    return out


def model_info(b):
    """Return (operators, buffers, description) from a TFLite model."""
    rt = root_table(b)
    t = table(b, rt)
    if not t:
        raise ValueError("not a FlatBuffer (no root table)")
    _, f = t
    # Model: version=0, operator_codes=1, subgraphs=2, description=3,
    # buffers=4, metadata_buffer=5, metadata=6, signature_defs=7.
    oc_at, oc_n = vector(b, field(b, rt, f, 1))
    sg_at, sg_n = vector(b, field(b, rt, f, 2))
    desc = string(b, indirect(b, field(b, rt, f, 3)))
    buf_at, buf_n = vector(b, field(b, rt, f, 4))
    opcodes = []
    for i in range(oc_n):
        code = indirect(b, oc_at + 4 * i)
        t2 = table(b, code)
        if not t2:
            opcodes.append(("?", ""))
            continue
        _, f2 = t2
        # OperatorCode: deprecated_builtin_code=0 (byte), version=1,
        # builtin_code=2 (int32), custom_code=3 (string).
        builtin = (i32(b, field(b, code, f2, 2))
                   if field(b, code, f2, 2) else -1)
        custom = string(b, indirect(b, field(b, code, f2, 3)))
        opcodes.append((builtin, custom))
    ops = []
    for si in range(sg_n):
        sg = indirect(b, sg_at + 4 * si)
        t3 = table(b, sg)
        if not t3:
            continue
        _, f3 = t3
        op_at, op_n = vector(b, field(b, sg, f3, 3))
        tens_at, tens_n = vector(b, field(b, sg, f3, 0))
        for oi in range(op_n):
            op = indirect(b, op_at + 4 * oi)
            t4 = table(b, op)
            if not t4:
                continue
            _, f4 = t4
            idx_at = field(b, op, f4, 0)
            idx = u32(b, idx_at) if idx_at else 0
            # Operator: custom_options = 5.
            co_at, co_n = vector(b, field(b, op, f4, 5))
            code = opcodes[idx] if idx < len(opcodes) else (0, "")
            ops.append({
                "subgraph": si,
                "op": oi,
                "opcode_index": idx,
                "builtin": code[0],
                "custom_code": code[1],
                "custom_options_at": co_at,
                "custom_options_len": co_n,
            })
        # Tensor names from the subgraph (field 0 = tensors).
        names = []
        for ti in range(tens_n):
            tt = indirect(b, tens_at + 4 * ti)
            t5 = table(b, tt)
            if t5:
                _, f5 = t5
                nm = string(b, indirect(b, field(b, tt, f5, 3)))
                if nm:
                    names.append(nm)
        for op in ops:
            if op["subgraph"] == si:
                op["tensors"] = names
    return ops, buf_n, desc


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="mode", required=True)
    li = sub.add_parser("list")
    li.add_argument("file")
    ex = sub.add_parser("extract")
    ex.add_argument("file")
    ex.add_argument("-o", "--out")
    ex.add_argument("--index", type=int, default=0,
                    help="which operator with custom options to extract")
    sc = sub.add_parser("scan")
    sc.add_argument("file")
    a = ap.parse_args()

    with open(a.file, "rb") as f:
        b = f.read()

    if a.mode == "scan":
        for at, m in scan_markers(b):
            print(f"{a.file}: {m} at 0x{at:x}")
        return 0

    try:
        ops, nbuf, desc = model_info(b)
    except (ValueError, struct.error) as exc:
        print(f"{a.file}: {exc}", file=sys.stderr)
        return 1
    print(f"{a.file}: {len(b)} B, {nbuf} buffers, description {desc!r}, "
          f"{len(ops)} operator(s)")
    for op in ops:
        print(f"  subgraph {op['subgraph']} op {op['op']}: builtin "
              f"{op['builtin']} custom {op['custom_code']!r} "
              f"options {op['custom_options_len']} B at 0x"
              f"{op['custom_options_at']:x}")
    if a.mode == "list":
        return 0
    picks = [op for op in ops if op["custom_options_len"] > 0]
    if not picks:
        print("no operator carries custom options", file=sys.stderr)
        return 1
    if a.index >= len(picks):
        print(f"only {len(picks)} operator(s) with custom options", file=sys.stderr)
        return 1
    op = picks[a.index]
    at, n = op["custom_options_at"], op["custom_options_len"]
    blob = b[at:at + n]
    print(f"extracted {n} B (sha256 {hashlib.sha256(blob).hexdigest()})")
    for marker_at, marker in scan_markers(blob)[:8]:
        print(f"  marker {marker} at blob+0x{marker_at:x}")
    if n > 8:
        print("  first words:", " ".join(f"{x:02x}" for x in blob[:16]))
    if a.out:
        with open(a.out, "wb") as f:
            f.write(blob)
        print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
