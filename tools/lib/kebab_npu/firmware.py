# SPDX-License-Identifier: MIT
"""Bounded, offline validation of kebab's owner-supplied split NPU ELF."""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

ELF32_HDR = struct.Struct("<16sHHIIIIIHHHHHH")
ELF32_PHDR = struct.Struct("<IIIIIIII")
PT_LOAD = 1
EM_QDSP6 = 0xA4
QCOM_MDT_RELOCATABLE = 1 << 27
EXPECTED_LOAD_INDICES = tuple(range(2, 8))
REQUIRED_SPLIT_FILES = tuple(f"npu.b{index:02d}" for index in range(7))
RESERVED_BASE = 0x8E300000
RESERVED_SIZE = 0x500000


class FirmwareError(ValueError):
    """The firmware cannot be loaded by the bounded kebab PAS path."""


def file_record(path: Path) -> dict[str, int | str]:
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def _program_headers(data: bytes) -> tuple[tuple, list[tuple]]:
    if len(data) < ELF32_HDR.size:
        raise FirmwareError("file is smaller than an ELF32 header")
    header = ELF32_HDR.unpack_from(data)
    ident = header[0]
    if ident[:4] != b"\x7fELF":
        raise FirmwareError("not an ELF file")
    if ident[4] != 1 or ident[5] != 1:
        raise FirmwareError("not a little-endian ELF32 image")
    if header[2] != EM_QDSP6:
        raise FirmwareError(f"unexpected ELF machine 0x{header[2]:x}")
    phoff = header[5]
    phentsize = header[9]
    phnum = header[10]
    if phentsize != ELF32_PHDR.size:
        raise FirmwareError(f"unexpected program-header size {phentsize}")
    if phoff < ELF32_HDR.size or phoff + phnum * phentsize > len(data):
        raise FirmwareError("program headers extend past the metadata file")
    headers = [
        ELF32_PHDR.unpack_from(data, phoff + index * phentsize)
        for index in range(phnum)
    ]
    return header, headers


def inspect_firmware(directory: Path) -> dict[str, object]:
    """Inspect npu.mdt and all required split files without executing them.

    The six loadable segments must be relocatable and fit the 5 MiB reserved
    window after relocation. Raw ELF p_paddr values are never accepted as a
    destination. Split-file lengths are checked against their own phdrs.
    """
    directory = directory.resolve()
    metadata_path = directory / "npu.mdt"
    try:
        data = metadata_path.read_bytes()
    except OSError as error:
        raise FirmwareError(f"cannot read {metadata_path}: {error}") from error
    header, phdrs = _program_headers(data)
    if len(phdrs) <= max(EXPECTED_LOAD_INDICES):
        raise FirmwareError("metadata has no six-segment kebab NPU layout")
    load_indices = tuple(index for index, phdr in enumerate(phdrs) if phdr[0] == PT_LOAD)
    if load_indices != EXPECTED_LOAD_INDICES:
        raise FirmwareError(
            f"exactly six PT_LOAD headers at indices 2-7 are required, got {load_indices}"
        )

    segments = []
    for index in EXPECTED_LOAD_INDICES:
        phdr = phdrs[index]
        p_type, _offset, _vaddr, paddr, filesz, memsz, flags, _align = phdr
        if p_type != PT_LOAD or not memsz:
            raise FirmwareError(f"program header {index} is not a nonempty PT_LOAD")
        if filesz > memsz:
            raise FirmwareError(f"segment {index} has filesz larger than memsz")
        if not flags & QCOM_MDT_RELOCATABLE:
            raise FirmwareError(f"segment {index} lacks the relocation flag")
        segments.append({
            "index": index,
            "paddr": paddr,
            "filesz": filesz,
            "memsz": memsz,
        })
    linked_base = min(segment["paddr"] for segment in segments)
    linked_end = max(segment["paddr"] + segment["memsz"] for segment in segments)
    if linked_base != segments[0]["paddr"] or linked_base & 0xFFF:
        raise FirmwareError("load segments do not start at an aligned common base")
    if linked_end - linked_base > RESERVED_SIZE:
        raise FirmwareError("relocated segments exceed the 5 MiB reserved window")
    previous_end = None
    for segment in sorted(segments, key=lambda item: item["paddr"]):
        if previous_end is not None and segment["paddr"] < previous_end:
            raise FirmwareError(f"segment {segment['index']} overlaps an earlier load segment")
        previous_end = segment["paddr"] + segment["memsz"]
    for segment in segments:
        offset = segment["paddr"] - linked_base
        if offset < 0 or offset + segment["memsz"] > RESERVED_SIZE:
            raise FirmwareError(f"segment {segment['index']} escapes relocation bounds")
        segment["target_offset"] = offset

    names = ("npu.mdt", *REQUIRED_SPLIT_FILES)
    files = {}
    for name in names:
        path = directory / name
        if not path.is_file() or path.is_symlink():
            raise FirmwareError(f"missing regular split-firmware file: {name}")
        files[name] = file_record(path)
    for index in range(7):
        name = f"npu.b{index:02d}"
        expected_size = phdrs[index][4]
        if files[name]["bytes"] != expected_size:
            raise FirmwareError(
                f"{name} length 0x{files[name]['bytes']:x} does not match "
                f"program-header filesz 0x{expected_size:x}"
            )

    return {
        "schema": 1,
        "device": "kebab",
        "entry": header[4],
        "linked_base": linked_base,
        "linked_end": linked_end,
        "reserved_base": RESERVED_BASE,
        "reserved_size": RESERVED_SIZE,
        "segments": segments,
        "files": files,
    }


def validate_manifest(report: dict[str, object], expected: dict[str, object]) -> None:
    """Require an exact private manifest match, including every file hash."""
    if expected.get("schema") != 1 or expected.get("device") != "kebab":
        raise FirmwareError("manifest is not a schema-1 kebab firmware manifest")
    source = expected.get("source")
    if (not isinstance(source, dict) or not isinstance(source.get("stock_build"), str)
            or not source["stock_build"].strip()
            or not isinstance(source.get("stock_image_sha256"), str)
            or len(source["stock_image_sha256"]) != 64
            or any(c not in "0123456789abcdef" for c in source["stock_image_sha256"])):
        raise FirmwareError("manifest lacks exact stock build provenance and image SHA-256")
    for key in ("entry", "reserved_base", "reserved_size", "linked_base", "linked_end", "segments"):
        if expected.get(key) != report[key]:
            raise FirmwareError(f"manifest mismatch for {key}")
    expected_files = expected.get("files")
    if not isinstance(expected_files, dict):
        raise FirmwareError("manifest has no file records")
    if set(expected_files) != set(report["files"]):
        raise FirmwareError("manifest firmware file set differs from npu.mdt + npu.b00..b06")
    for name, record in report["files"].items():
        if expected_files[name] != record:
            raise FirmwareError(f"manifest hash or size mismatch for {name}")
