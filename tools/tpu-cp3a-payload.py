#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify/materialize rev220 CP3A payloads and validate capture artifacts."""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

REPO = Path(__file__).resolve().parent.parent
DEFAULT_FACTORY = REPO / "out/factory/cp3a"
DEFAULT_OUT = REPO / "out/tpu-cp3a-rev220"
IMAGES = {
    "system.img": (1107116032, "9c477948fa214597644417106961c3f238e945286251929c43061c1f6049296b"),
    "vendor.img": (828940288, "4f22d31d0d9d4c7ed71683e515bcf136ef412d62b093be1ae15c129bdf8edbb5"),
    "runtime.img": (None, "c112688c1378e979c2079df3db49b33c9364b90265a1d241022dfa503012ef04"),
    "nnapi.img": (None, "c3a0862ff4e70d6707af44c4816cfa8076b7ccf455b38384f3d99a11beb50e46"),
    "statsd.img": (None, "ccd5d3615df49405967ba1e1a07892653d264983e17780036412f50a566fc50a"),
}
APEX = {
    "runtime": {
        "member": "/system/apex/com.android.runtime.apex",
        "container": "99feba818957e7ec98ff6b4eaf902ee520ec7b3ffe0ec37d0c590848d82c398b",
        "original": None,
        "image": "runtime.img",
    },
    "nnapi": {
        "member": "/system/apex/com.google.android.neuralnetworks.apex",
        "container": "90392f65d1fed8865ee47cf79336f51233c8d5b1b9ea4952a73bbf7d0c4c568b",
        "original": "0e4d3340a15a5505a1b4d4e2793f59d4f17d4e7b94b0db2a1ea940d25b1b30ce",
        "image": "nnapi.img",
    },
    "statsd": {
        "member": "/system/apex/com.google.android.os.statsd.apex",
        "container": "2b69caa6ff09e5438f8e4c86986e339de449e15e01238e3dbefc1dc4184abc88",
        "original": "d7ef382c4265a466887259bcfd6d34a669812add3094208ba72de7e58d87631f",
        "image": "statsd.img",
    },
}
FIRMWARE = (1039168, "7ea9100fc1bd0a6c42f6dd0a5593eeb017fd7b7d629795d9e84aac6c8984ec15")
EXPECTED_DERIVED = {
    "apex/runtime.apex": APEX["runtime"]["container"],
    "apex/nnapi.apex": APEX["nnapi"]["container"],
    "apex/nnapi.original_apex": APEX["nnapi"]["original"],
    "apex/statsd.apex": APEX["statsd"]["container"],
    "apex/statsd.original_apex": APEX["statsd"]["original"],
}
ELF_MEMBERS = {
    "lib/libneuralnetworks.so": ("nnapi.img", "/lib64/libneuralnetworks.so"),
    "lib/libstatssocket.so": ("statsd.img", "/lib64/libstatssocket.so"),
    "lib/libdarwinn_hal.so": ("vendor.img", "/lib64/libdarwinn_hal.so"),
    "lib/libedgetpu_util.so": ("vendor.img", "/lib64/libedgetpu_util.so"),
    "bin/android.hardware.neuralnetworks@service-darwinn-aidl": (
        "vendor.img", "/bin/hw/android.hardware.neuralnetworks@service-darwinn-aidl"),
}
STAGING_FILES = frozenset({
    "payload/bin/android.hardware.neuralnetworks@service-darwinn-aidl",
    "payload/bin/tpu-cp3a-nnapi",
    "payload/bin/tpu-system-exec",
    "payload/bin/tpu-hold",
    "payload/lib/android-selinux-allow.so",
    "payload/lib/libdarwinn_hal.so",
    "payload/lib/liblog.so",
    "payload/lib/tpu-cp3a-props.so",
    "payload/tools/tpu-cp3a-capture.gdb",
    "payload/tools/tpu-cp3a-client.gdb",
    "payload/tools/tpu-cp3a-payload.py",
    "payload/tools/tpu-cp3a-run.sh",
    "payload/tools/tpu-cp3a-watchdog.sh",
    "payload/tools/tpu-graph.py",
    "images/system.img",
    "images/vendor.img",
    "images/runtime.img",
    "images/nnapi.img",
    "images/statsd.img",
})
STAGING_MANIFEST = "payload/manifest/staging.sha256"


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def require_file(path, expected_hash, size=None):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"missing file: {path}")
    actual_size = path.stat().st_size
    if size is not None and actual_size != size:
        raise ValueError(f"{path}: size {actual_size}, expected {size}")
    actual = digest(path)
    if actual != expected_hash:
        raise ValueError(f"{path}: sha256 {actual}, expected {expected_hash}")
    return actual


def write_new(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"existing file differs: {path}")
        return
    with open(path, "xb") as stream:
        stream.write(data)


def debugfs_dump(image, member, output):
    output = Path(output)
    if output.exists():
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    if temporary.exists():
        raise ValueError(f"temporary path already exists: {temporary}")
    try:
        subprocess.run(["debugfs", "-R", f"dump {member} {temporary}", str(image)],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True)
        os.replace(temporary, output)
    finally:
        if temporary.exists():
            temporary.unlink()


def materialize(factory, out):
    system = out / "images/system.img"
    vendor = out / "images/vendor.img"
    for source, target in ((factory / "normal/system.img", system),
                           (factory / "normal/vendor.img", vendor)):
        expected_size, expected_hash = IMAGES[target.name]
        require_file(source, expected_hash, expected_size)
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(source, target)
            except OSError:
                shutil.copyfile(source, target)
        require_file(target, expected_hash, expected_size)

    for name, spec in APEX.items():
        container = out / f"apex/{name}.apex"
        debugfs_dump(system, spec["member"], container)
        require_file(container, spec["container"])
        original = out / f"apex/{name}.original_apex"
        if spec["original"] is not None:
            with zipfile.ZipFile(container) as archive:
                write_new(original, archive.read("original_apex"))
            require_file(original, spec["original"])
            payload_source = original
        else:
            payload_source = container
        with zipfile.ZipFile(payload_source) as archive:
            write_new(out / f"images/{spec['image']}", archive.read("apex_payload.img"))
        require_file(out / f"images/{spec['image']}", IMAGES[spec['image']][1],
                     IMAGES[spec['image']][0])

    for target, (image_name, member) in ELF_MEMBERS.items():
        debugfs_dump(out / f"images/{image_name}", member, out / target)
    require_file(factory / "janeiro-cp3a.fw", FIRMWARE[1], FIRMWARE[0])


def graph_module():
    path = REPO / "tools/tpu-graph.py"
    spec = importlib.util.spec_from_file_location("tpu_graph", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_manifest(out):
    files = sorted(p for p in out.rglob("*")
                   if p.is_file() and p.name != "inputs.sha256"
                   and p.relative_to(out).parts[0] != "staging"
                   and "__pycache__" not in p.parts)
    lines = []
    for path in files:
        lines.append(f"{digest(path)}  {path.relative_to(out)}\n")
    temporary = out / "manifest/inputs.sha256.tmp"
    temporary.parent.mkdir(parents=True, exist_ok=True)
    temporary.write_text("".join(lines))
    os.replace(temporary, out / "manifest/inputs.sha256")


def verify_staging(base):
    base = Path(base)
    if base.is_symlink() or not base.is_dir():
        raise ValueError("staging base is not a real directory")
    manifest = base / STAGING_MANIFEST
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError("staging manifest is not a regular file")
    listed = {}
    for line in manifest.read_text().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([^\n]+)", line)
        if not match:
            raise ValueError(f"invalid staging manifest line: {line!r}")
        expected_hash, name = match.groups()
        path = Path(name)
        if (path.is_absolute() or any(part in ("", ".", "..") for part in name.split("/"))
                or not (name.startswith("payload/") or name.startswith("images/"))):
            raise ValueError(f"unsafe staging path: {name!r}")
        if name in listed:
            raise ValueError(f"duplicate staging manifest path: {name}")
        listed[name] = expected_hash
    if set(listed) != STAGING_FILES:
        raise ValueError(f"staging file set mismatch: missing={STAGING_FILES-set(listed)}, "
                         f"extra={set(listed)-STAGING_FILES}")
    actual = set()
    for tree in ("payload", "images"):
        for root, dirs, files in os.walk(base / tree, followlinks=False):
            for name in dirs + files:
                path = Path(root) / name
                if path.is_symlink():
                    raise ValueError(f"symlink in staged tree: {path}")
            for name in files:
                actual.add(str((Path(root) / name).relative_to(base)))
    if actual != STAGING_FILES | {STAGING_MANIFEST}:
        raise ValueError(f"unexpected staged tree contents: {sorted(actual)}")
    for name, expected_hash in listed.items():
        path = base / name
        current = path
        while current != base:
            if current.is_symlink():
                raise ValueError(f"symlink in staging path: {current}")
            current = current.parent
        if not path.is_file():
            raise ValueError(f"not a regular staged file: {path}")
        require_file(path, expected_hash)
    report = {"ok": True, "files": len(listed), "manifest_sha256": digest(manifest)}
    print(json.dumps(report, sort_keys=True))
    return report


def extract_embedded_dgd0(dgc0_path, output_path, create=True):
    data = Path(dgc0_path).read_bytes()
    graph = graph_module()
    ident, _, root = graph.ident_at(data, 0)
    if ident != "DGC0" or root is None:
        raise ValueError("common capture is not a rooted DGC0")
    table = root
    vt = graph.vtable(data, table)
    if vt is None:
        raise ValueError("DGC0 root has no valid vtable")
    vt_off, vt_size, table_size = vt
    fields = (vt_size - 4) // 2
    vector = graph.table_vector(data, table, table_size, vt_off, fields, 1, 1)
    if vector is None:
        raise ValueError("DGC0 field 1 has no embedded DGD0 vector")
    if graph.table_vector(data, table, table_size, vt_off, fields, 2, 1) is not None:
        raise ValueError("DGC0 public model-info root field 2 must be absent")
    start = vector["data_offset"]
    end = vector["end"]
    embedded = data[start:end]
    ident, _, embedded_root = graph.ident_at(embedded, 0)
    if ident != "DGD0" or embedded_root is None:
        raise ValueError("DGC0 field 1 is not a rooted DGD0")
    if len(embedded) < 12 or embedded_root >= len(embedded):
        raise ValueError("embedded DGD0 root is out of bounds")
    output_path = Path(output_path)
    if create:
        write_new(output_path, embedded)
    else:
        if output_path.is_symlink() or not output_path.is_file():
            raise ValueError(f"embedded capture did not pre-exist as a regular file: {output_path}")
        if output_path.read_bytes() != embedded:
            raise ValueError("pre-existing embedded DGD0 differs from the common DGC0 field")
    return vector


def populated(graph, path):
    result = graph.inspect_dgd0(path, 0)
    if not result["populated_candidate"]:
        raise ValueError(f"{path}: not a populated DGD0 candidate: {result['errors']}")
    return result


def verify_capture(directory):
    directory = Path(directory)
    direct = directory / "dgd0-direct.bin"
    common = directory / "dgc0-common.bin"
    embedded = directory / "dgd0-embedded.bin"
    for path in (direct, common, embedded):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"capture artifact did not pre-exist as a regular file: {path}")
    require_file(direct, digest(direct))
    require_file(common, digest(common))
    vector = extract_embedded_dgd0(common, embedded, create=False)
    if direct.read_bytes() != embedded.read_bytes():
        raise ValueError("direct and embedded DGD0 bytes differ")
    if digest(direct) != digest(embedded):
        raise ValueError("direct and embedded DGD0 hashes differ")
    graph = graph_module()
    direct_report = populated(graph, direct)
    embedded_report = populated(graph, embedded)
    direct_report["path"] = str(direct_report["path"])
    embedded_report["path"] = str(embedded_report["path"])
    report = {
        "ok": True,
        "direct_sha256": digest(direct),
        "embedded_sha256": digest(embedded),
        "dgc0_sha256": digest(common),
        "embedded_vector": vector,
        "direct_population": direct_report,
        "embedded_population": embedded_report,
        "caveat": "structural/provenance checks only; not registration or inference",
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return report


def self_test(out):
    reference = REPO / "out/tpu-client/mini-compiled.dgc0"
    require_file(reference, "4e4ec8fcdffecf157d3462324518a43b3e085e83cf16ae47f32017d70fc82546")
    with tempfile.TemporaryDirectory(prefix="cp3a-payload-test-") as temporary:
        temporary = Path(temporary)
        direct = temporary / "dgd0-direct.bin"
        embedded = temporary / "dgd0-embedded.bin"
        extract_embedded_dgd0(reference, embedded)
        write_new(direct, embedded.read_bytes())
        write_new(temporary / "dgc0-common.bin", reference.read_bytes())
        graph = graph_module()
        result = graph.inspect_dgd0(direct, 0)
        if result["populated_candidate"]:
            raise ValueError("genuine empty mini DGD0 unexpectedly passed population gate")
        try:
            verify_capture(temporary)
        except ValueError:
            pass
        else:
            raise ValueError("empty DGD0 capture unexpectedly passed verify-capture")
        embedded.unlink()
        try:
            verify_capture(temporary)
        except ValueError:
            pass
        else:
            raise ValueError("missing embedded evidence unexpectedly passed verify-capture")
        if embedded.exists():
            raise ValueError("verify-capture materialized missing embedded evidence")
        extract_embedded_dgd0(reference, embedded)
        direct.write_bytes(b"not the same DGD0")
        try:
            verify_capture(temporary)
        except ValueError:
            pass
        else:
            raise ValueError("DGD0 mismatch unexpectedly passed verify-capture")
        # Positive JSON-plumbing control only: real population checks were
        # exercised above; replace them here to reach the success serializer.
        direct.write_bytes(embedded.read_bytes())
        original_populated = globals()["populated"]
        try:
            globals()["populated"] = lambda graph, path: {
                "path": path, "populated_candidate": True, "errors": []
            }
            with contextlib.redirect_stdout(io.StringIO()):
                positive = verify_capture(temporary)
            if not positive["ok"] or not all(
                    isinstance(positive[key]["path"], str)
                    for key in ("direct_population", "embedded_population")):
                raise ValueError("positive capture JSON did not serialize paths as strings")
        finally:
            globals()["populated"] = original_populated
    materialize(DEFAULT_FACTORY, out)
    print("PAYLOAD SELF TEST PASS: extraction, empty/mismatch/missing rejection, positive JSON")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("--factory", type=Path, default=DEFAULT_FACTORY)
    verify.add_argument("--out", type=Path, default=DEFAULT_OUT)
    capture = sub.add_parser("verify-capture")
    capture.add_argument("directory", type=Path)
    staging = sub.add_parser("verify-staging")
    staging.add_argument("base", type=Path)
    test = sub.add_parser("self-test")
    test.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    try:
        if args.command == "verify":
            materialize(args.factory, args.out)
            write_manifest(args.out)
            print(f"PAYLOAD VERIFY PASS: {args.out}")
        elif args.command == "verify-capture":
            verify_capture(args.directory)
        elif args.command == "verify-staging":
            verify_staging(args.base)
        else:
            self_test(args.out)
    except (ValueError, OSError, zipfile.BadZipFile, subprocess.CalledProcessError,
            struct.error) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
