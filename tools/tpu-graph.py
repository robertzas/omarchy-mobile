#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Inspect Edge TPU graph containers without assuming their schema.

The live Tachyon core accepts DGC0 or DWS0 at buffer+4 (U170), but the
compiler also emits DWN1 and the stock executable cache carries DGC0, DGD0 and
DWS0 sections.  This tool prints the measured layout so the next session can
compare containers instead of guessing file identifiers.

Examples:
  tools/tpu-graph.py inspect out/bench/graph-dgc0-fb.bin
  tools/tpu-graph.py inspect out/edgetpu-runtime/graph.bin --offset 8
  tools/tpu-graph.py scan out/bench/graph-cache.bin
  tools/tpu-graph.py dgd0 out/tpu-client/direct-fc-compiler-output.bin --require-populated
  tools/tpu-graph.py compare out/bench/graph-dgc0.bin out/bench/graph-dgc0-fb.bin
"""
import argparse
import hashlib
import json
import struct
import sys

MARKERS = (b"DGC0", b"DWS0", b"DGD0", b"DWN1", b"TCHN", b"DIVE")


def u16(b, o):
    if o < 0 or o + 2 > len(b):
        raise ValueError(f"u16 out of bounds at {o}")
    return struct.unpack_from("<H", b, o)[0]


def u32(b, o):
    if o < 0 or o + 4 > len(b):
        raise ValueError(f"u32 out of bounds at {o}")
    return struct.unpack_from("<I", b, o)[0]


def i32(b, o):
    if o < 0 or o + 4 > len(b):
        raise ValueError(f"i32 out of bounds at {o}")
    return struct.unpack_from("<i", b, o)[0]


def u64(b, o):
    if o < 0 or o + 8 > len(b):
        raise ValueError(f"u64 out of bounds at {o}")
    return struct.unpack_from("<Q", b, o)[0]


def vtable(b, table):
    """Return (vtable offset, vtable size, table size) or None."""
    try:
        soff = i32(b, table)
    except ValueError:
        return None
    vt = table - soff
    if vt < 0 or vt + 4 > len(b):
        return None
    vt_size = u16(b, vt)
    table_size = u16(b, vt + 2)
    if vt_size < 4 or vt_size % 2 or vt_size > len(b) - vt:
        return None
    if table_size < 4 or table_size > len(b) - table:
        return None
    return vt, vt_size, table_size


def is_table(b, at):
    return 0 <= at < len(b) and vtable(b, at) is not None


def printable(raw):
    if not raw:
        return ""
    if all(32 <= x < 127 or x in (9, 10, 13) for x in raw):
        return raw.decode("ascii", "replace")
    return ""


def ident_at(b, offset):
    """Return (identifier string, identifier offset, root uoffset or None).

    A normal flatbuffer has its root uoffset at the base and its 4-byte file
    identifier at base+4.  The stripped DGC0 file starts with the identifier
    itself and has no root word; report that shape rather than reading the
    identifier as a huge root offset.
    """
    if offset < 0 or offset > len(b):
        raise ValueError(f"offset {offset} is outside the file")
    if offset + 4 <= len(b) and b[offset:offset + 4] in MARKERS:
        return b[offset:offset + 4].decode("ascii"), offset, None
    if offset + 8 <= len(b) and b[offset + 4:offset + 8] in MARKERS:
        return b[offset + 4:offset + 8].decode("ascii"), offset + 4, u32(b, offset)
    return "", offset + 4, u32(b, offset) if offset + 4 <= len(b) else None


def describe_table(b, table, depth, max_depth):
    vt = vtable(b, table)
    if not vt:
        return {"table": table, "error": "no valid vtable"}
    vt_off, vt_size, table_size = vt
    nfields = (vt_size - 4) // 2
    out = {
        "table": table,
        "vtable": vt_off,
        "vtable_size": vt_size,
        "table_size": table_size,
        "fields": [],
    }
    for i in range(nfields):
        off = u16(b, vt_off + 4 + 2 * i)
        field = {"index": i, "present": bool(off)}
        if not off:
            out["fields"].append(field)
            continue
        at = table + off
        field["offset_in_table"] = off
        field["at"] = at
        if at + 4 > len(b):
            field["error"] = "out of bounds"
            out["fields"].append(field)
            continue
        raw8 = b[at:at + 8]
        field["raw_hex"] = " ".join(f"{x:02x}" for x in raw8)
        field["u32"] = u32(b, at)
        if at + 8 <= len(b):
            field["u64"] = u64(b, at)
        target = at + field["u32"]
        field["uoffset_target"] = target if target <= len(b) else None
        text = printable(raw8)
        if text:
            field["ascii"] = text
        if (depth < max_depth and target > at and target % 4 == 0
                and is_table(b, target)):
            field["nested_table"] = describe_table(b, target, depth + 1,
                                                   max_depth)
        out["fields"].append(field)
    return out


def scan_markers(b):
    found = []
    for marker in MARKERS:
        start = 0
        while True:
            at = b.find(marker, start)
            if at < 0:
                break
            found.append({
                "offset": at,
                "marker": marker.decode("ascii"),
                "context": " ".join(f"{x:02x}" for x in b[max(0, at - 4):at + 8]),
            })
            start = at + 1
    found.sort(key=lambda x: x["offset"])
    return found


def inspect(path, offset, max_depth):
    with open(path, "rb") as f:
        b = f.read()
    if offset < 0 or offset >= len(b):
        raise ValueError(f"--offset {offset} is outside {path} ({len(b)} B)")
    ident, idat, root = ident_at(b, offset)
    result = {
        "path": path,
        "size": len(b),
        "sha256": hashlib.sha256(b).hexdigest(),
        "offset": offset,
        "header_hex": " ".join(f"{x:02x}" for x in b[:32]),
        "identifier": ident,
        "identifier_offset": idat,
        "root_uoffset": root,
        "root_table": None,
        "markers": scan_markers(b),
    }
    if root is not None and is_table(b, offset + root):
        result["root_table"] = describe_table(b, offset + root, 0, max_depth)
    elif root is not None:
        result["root_error"] = (
            f"root uoffset {root} -> table {offset + root} is not valid "
            f"(file size {len(b)})"
        )
    else:
        result["root_error"] = (
            "identifier-first container: no root uoffset at this offset"
        )
    return result


def print_human(data):
    print(f"{data['path']}: {data['size']} B, sha256 {data['sha256']}")
    print(f"offset {data['offset']}; header {data['header_hex']}")
    print(f"identifier {data['identifier']!r} at {data['identifier_offset']}; "
          f"root {data['root_uoffset']}")
    if data["root_table"]:
        t = data["root_table"]
        print(f"root table @ {t['table']}: vtable {t['vtable']}, "
              f"table {t['table_size']} B, {len(t['fields'])} slots")
        for f in t["fields"]:
            if not f["present"]:
                print(f"  field {f['index']}: absent")
                continue
            print(f"  field {f['index']}: @ {f['at']} "
                  f"raw {f.get('raw_hex', '')} u32 0x{f.get('u32', 0):08x} "
                  f"u64 0x{f.get('u64', 0):016x}")
            if "ascii" in f:
                print(f"    ascii {f['ascii']!r}")
            if "nested_table" in f:
                n = f["nested_table"]
                print(f"    nested table @ {n['table']}: "
                      f"{len(n['fields'])} slots")
    elif "root_error" in data:
        print(f"root: {data['root_error']}")
    if data["markers"]:
        print("markers:")
        for m in data["markers"]:
            print(f"  {m['marker']} at {m['offset']}: {m['context']}")
    if data["identifier"] == "" and data["markers"]:
        first = data["markers"][0]
        if first["marker"] in ("DGC0", "DWS0", "DWN1"):
            print(f"hint: inspect the payload with --offset {first['offset'] - 4}")


def cmd_inspect(args):
    data = inspect(args.file, args.offset, args.depth)
    if args.expect:
        if data["identifier"] != args.expect:
            print(f"{args.file}: identifier {data['identifier']!r}, "
                  f"expected {args.expect!r}", file=sys.stderr)
            return 1
    if args.json:
        print(json.dumps(data, indent=2, sort_keys=True))
    else:
        print_human(data)
    return 0


def strict_errors(data):
    """Return the reasons a container cannot be sent to the live core."""
    errors = []
    if data["identifier"] not in ("DGC0", "DWS0"):
        errors.append(
            f"identifier {data['identifier']!r} is not DGC0 or DWS0 "
            "(core verifier at 0xb9da8)"
        )
    if data["root_uoffset"] is None:
        errors.append("no root uoffset at the selected offset")
    if "root_error" in data:
        errors.append(data["root_error"])
    if not data["root_table"]:
        errors.append("no valid root table")
    markers = {m["marker"] for m in data["markers"]}
    if data["identifier"] == "DGC0":
        for required in ("DGD0", "DWS0"):
            if required not in markers:
                errors.append(f"missing {required} section")
    return errors


def cmd_verify(args):
    data = inspect(args.file, args.offset, args.depth)
    errors = strict_errors(data)
    if args.json:
        print(json.dumps({"path": args.file, "ok": not errors,
                          "errors": errors, "inspect": data},
                         indent=2, sort_keys=True))
    else:
        print(f"{args.file}: {data['identifier']!r} at "
              f"{data['identifier_offset']}, root {data['root_uoffset']}")
        if errors:
            for error in errors:
                print(f"FAIL: {error}")
        else:
            print("OK: DGC0/DWS0, root table and expected sections")
    return 1 if errors else 0


def table_vector(b, table, table_size, vt_off, nfields, index,
                 element_size):
    """Read a vector field within its table and the bounded input file."""
    if index >= nfields:
        return None
    off = u16(b, vt_off + 4 + 2 * index)
    if not off:
        return None
    if off + 4 > table_size:
        raise ValueError(
            f"field {index} offset {off} exceeds table size {table_size}")
    at = table + off
    target = at + u32(b, at)
    if target < at or target % 4:
        raise ValueError(
            f"field {index} has invalid vector target {target} at {at}")
    count = u32(b, target)
    data_offset = target + 4
    end = data_offset + count * element_size
    if end > len(b):
        raise ValueError(
            f"field {index} vector at {target} has {count} elements of "
            f"{element_size} bytes, beyond file size {len(b)}")
    return {
        "field": index,
        "value_offset": at,
        "offset": target,
        "data_offset": data_offset,
        "count": count,
        "element_size": element_size,
        "end": end,
    }


def inspect_interpreter(b, at, index):
    table = at + u32(b, at)
    vt = vtable(b, table)
    if not vt:
        raise ValueError(
            f"interpreter {index} at {at} has no valid vtable at {table}")
    vt_off, vt_size, table_size = vt
    nfields = (vt_size - 4) // 2
    result = {
        "index": index,
        "offset": at,
        "table": table,
        "vtable": vt_off,
        "table_size": table_size,
        "scalars": [],
    }
    for field in range(2):
        if field >= nfields:
            result["scalars"].append(None)
            continue
        off = u16(b, vt_off + 4 + 2 * field)
        if off and off + 4 > table_size:
            raise ValueError(
                f"interpreter {index} scalar field {field} offset {off} "
                f"exceeds table size {table_size}")
        result["scalars"].append(u32(b, table + off) if off else None)
    result["model"] = table_vector(b, table, table_size, vt_off, nfields,
                                   2, 1)
    return result


def inspect_dgd0(path, offset):
    with open(path, "rb") as f:
        b = f.read()
    if offset is None:
        ident, _, root = ident_at(b, 0)
        if ident == "DGD0" and root is not None:
            offset = 0
        else:
            candidates = [m["offset"] - 4 for m in scan_markers(b)
                          if m["marker"] == "DGD0" and m["offset"] >= 4]
            if len(candidates) != 1:
                raise ValueError(
                    f"expected one embedded DGD0, found {len(candidates)}; "
                    "use --offset")
            offset = candidates[0]
    ident, idat, root = ident_at(b, offset)
    if ident != "DGD0" or root is None:
        raise ValueError(
            f"offset {offset} is {ident!r}, not a rooted DGD0 flatbuffer")
    table = offset + root
    vt = vtable(b, table)
    if not vt:
        raise ValueError(f"DGD0 root at {table} has no valid vtable")
    vt_off, vt_size, table_size = vt
    nfields = (vt_size - 4) // 2
    errors = []
    vectors = []
    for field in range(2):
        try:
            vectors.append(table_vector(b, table, table_size, vt_off,
                                        nfields, field, 4))
        except ValueError as exc:
            errors.append(str(exc))
            vectors.append(None)
    interpreters = []
    if vectors and vectors[0] is not None:
        vector = vectors[0]
        for index in range(vector["count"]):
            at = vector["data_offset"] + 4 * index
            try:
                interpreters.append(inspect_interpreter(b, at, index))
            except ValueError as exc:
                errors.append(str(exc))
    has_model_bytes = any(
        item["model"] is not None and item["model"]["count"] > 0
        for item in interpreters)
    models_complete = bool(interpreters) and all(
        item["model"] is not None and item["model"]["count"] > 0
        for item in interpreters)
    interpreters_populated = bool(vectors and vectors[0] is not None
                                  and vectors[0]["count"] > 0)
    registration_populated = bool(len(vectors) > 1
                                  and vectors[1] is not None
                                  and vectors[1]["count"] > 0)
    populated = bool(interpreters_populated and registration_populated
                     and models_complete and not errors)
    return {
        "path": path,
        "size": len(b),
        "sha256": hashlib.sha256(b).hexdigest(),
        "offset": offset,
        "identifier": ident,
        "identifier_offset": idat,
        "root_uoffset": root,
        "root_table": table,
        "vtable": vt_off,
        "table_size": table_size,
        "vectors": vectors,
        "interpreters": interpreters,
        "has_model_bytes": has_model_bytes,
        "models_complete": models_complete,
        "interpreters_populated": interpreters_populated,
        "registration_populated": registration_populated,
        "populated_candidate": populated,
        "errors": errors,
        "caveat": "strict structural candidate only; provenance and runtime "
                  "acceptance remain unproven",
    }


def print_dgd0(data):
    print(f"{data['path']}: {data['size']} B, sha256 {data['sha256']}")
    print(f"DGD0 at {data['identifier_offset']}, root table "
          f"{data['root_table']}, vtable {data['vtable']}")
    for field, vector in enumerate(data["vectors"]):
        if vector is None:
            print(f"  field {field}: absent or invalid")
        else:
            print(f"  field {field}: {vector['count']} element(s) at "
                  f"{vector['data_offset']}")
    for item in data["interpreters"]:
        model = item["model"]
        model_size = "absent" if model is None else model["count"]
        print(f"  interpreter {item['index']}: scalars {item['scalars']}, "
              f"model bytes {model_size}")
    for error in data["errors"]:
        print(f"  ERROR: {error}")
    print(f"interpreters_populated: {str(data['interpreters_populated']).lower()}")
    print(f"registration_populated: {str(data['registration_populated']).lower()}")
    print(f"models_complete: {str(data['models_complete']).lower()}")
    print(f"populated_candidate: {str(data['populated_candidate']).lower()}")
    print(data["caveat"])


def cmd_dgd0(args):
    data = inspect_dgd0(args.file, args.offset)
    if args.json:
        print(json.dumps(data, indent=2, sort_keys=True))
    else:
        print_dgd0(data)
    return 1 if args.require_populated and not data["populated_candidate"] else 0


def cmd_scan(args):
    with open(args.file, "rb") as f:
        b = f.read()
    found = scan_markers(b)
    if args.json:
        print(json.dumps({"path": args.file, "size": len(b),
                          "markers": found}, indent=2, sort_keys=True))
        return 0
    print(f"{args.file}: {len(b)} B")
    for m in found:
        print(f"  {m['marker']} at {m['offset']}: {m['context']}")
    if not found:
        print("  no DGC0/DWS0/DGD0/DWN1/TCHN/DIVE marker")
    return 0


def cmd_compare(args):
    a = inspect(args.a, args.offset_a, args.depth)
    b = inspect(args.b, args.offset_b, args.depth)
    print(f"A {a['path']}: {a['size']} B, {a['sha256']}, "
          f"identifier {a['identifier']!r}, root {a['root_uoffset']}")
    print(f"B {b['path']}: {b['size']} B, {b['sha256']}, "
          f"identifier {b['identifier']!r}, root {b['root_uoffset']}")
    print(f"same bytes: {a['sha256'] == b['sha256']}")
    print(f"same identifier: {a['identifier'] == b['identifier']}")
    print(f"size delta: {b['size'] - a['size']} B")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    ins = sub.add_parser("inspect", help="inspect one container")
    ins.add_argument("file")
    ins.add_argument("--offset", type=int, default=0,
                     help="base of the flatbuffer (default 0)")
    ins.add_argument("--depth", type=int, default=2,
                     help="nested-table depth (default 2)")
    ins.add_argument("--expect", help="require this 4-byte identifier")
    ins.add_argument("--json", action="store_true")
    ins.set_defaults(func=cmd_inspect)

    ve = sub.add_parser("verify", help="strictly check a core graph container")
    ve.add_argument("file")
    ve.add_argument("--offset", type=int, default=0)
    ve.add_argument("--depth", type=int, default=1)
    ve.add_argument("--json", action="store_true")
    ve.set_defaults(func=cmd_verify)

    dg = sub.add_parser("dgd0", help="inspect DGD0 registration population")
    dg.add_argument("file")
    dg.add_argument("--offset", type=int, default=None,
                    help="DGD0 flatbuffer base (default: auto-detect)")
    dg.add_argument("--require-populated", action="store_true",
                    help="require both root vectors and every interpreter model")
    dg.add_argument("--json", action="store_true")
    dg.set_defaults(func=cmd_dgd0)

    sc = sub.add_parser("scan", help="list graph identifier markers")
    sc.add_argument("file")
    sc.add_argument("--json", action="store_true")
    sc.set_defaults(func=cmd_scan)

    co = sub.add_parser("compare", help="compare two containers")
    co.add_argument("a")
    co.add_argument("b")
    co.add_argument("--offset-a", type=int, default=0)
    co.add_argument("--offset-b", type=int, default=0)
    co.add_argument("--depth", type=int, default=0)
    co.set_defaults(func=cmd_compare)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError) as exc:
        print(f"tpu-graph: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
