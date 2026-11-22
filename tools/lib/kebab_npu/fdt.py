# SPDX-License-Identifier: MIT
"""Small bounds-checked flattened-DT reader used by offline host gates."""

from __future__ import annotations

import struct
from pathlib import Path

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9


class FdtError(ValueError):
    pass


def _u32(data: bytes, offset: int) -> int:
    if offset < 0 or offset + 4 > len(data):
        raise FdtError("truncated flattened DT")
    return struct.unpack_from(">I", data, offset)[0]


def parse_fdt(path: Path) -> dict[str, dict[str, bytes]]:
    """Return {absolute node path: {property: raw value}} with no execution."""
    data = path.read_bytes()
    if len(data) < 40 or _u32(data, 0) != FDT_MAGIC:
        raise FdtError(f"{path} is not a flattened DT")
    total_size = _u32(data, 4)
    struct_offset = _u32(data, 8)
    strings_offset = _u32(data, 12)
    struct_size = _u32(data, 36)
    if total_size > len(data) or struct_offset + struct_size > total_size:
        raise FdtError("flattened DT block exceeds the file")
    strings_size = _u32(data, 32)
    if strings_offset + strings_size > total_size:
        raise FdtError("flattened DT strings exceed the file")
    strings = data[strings_offset:strings_offset + strings_size]
    nodes = {"/": {}}
    stack = []
    offset = struct_offset
    end = struct_offset + struct_size
    while offset + 4 <= end:
        token = _u32(data, offset)
        offset += 4
        if token == FDT_BEGIN_NODE:
            terminator = data.find(b"\0", offset, end)
            if terminator < 0:
                raise FdtError("unterminated node name")
            name = data[offset:terminator].decode("ascii")
            offset = (terminator + 4) & ~3
            if not stack:
                if name:
                    raise FdtError("root node has a nonempty name")
                current = "/"
            else:
                current = (stack[-1].rstrip("/") + "/" + name).rstrip("/")
            if current != "/":
                if current in nodes:
                    raise FdtError(f"duplicate DT node {current}")
                nodes[current] = {}
            stack.append(current)
        elif token == FDT_END_NODE:
            if not stack:
                raise FdtError("unbalanced DT end-node")
            stack.pop()
        elif token == FDT_PROP:
            if not stack:
                raise FdtError("property outside a DT node")
            size = _u32(data, offset)
            name_offset = _u32(data, offset + 4)
            offset += 8
            if offset + size > end:
                raise FdtError("truncated DT property")
            value = data[offset:offset + size]
            offset = (offset + size + 3) & ~3
            if name_offset >= len(strings):
                raise FdtError("invalid DT property-name offset")
            name_end = strings.find(b"\0", name_offset)
            if name_end < 0:
                raise FdtError("unterminated DT property name")
            name = strings[name_offset:name_end].decode("ascii")
            if name in nodes[stack[-1]]:
                raise FdtError(f"duplicate property {stack[-1]}/{name}")
            nodes[stack[-1]][name] = value
        elif token == FDT_NOP:
            continue
        elif token == FDT_END:
            if stack:
                raise FdtError("unclosed DT node at end")
            return nodes
        else:
            raise FdtError(f"unknown flattened DT token {token}")
    raise FdtError("flattened DT has no end token")


def strings(value: bytes) -> list[str]:
    if not value or value[-1] != 0:
        raise FdtError("DT string list is not NUL-terminated")
    return [part.decode("ascii") for part in value[:-1].split(b"\0") if part]


def cells(value: bytes) -> list[int]:
    if len(value) % 4:
        raise FdtError("DT cell value is not a multiple of four bytes")
    return list(struct.unpack(f">{len(value) // 4}I", value))


def text(props: dict[str, bytes], name: str) -> str:
    values = strings(props[name])
    if len(values) != 1:
        raise FdtError(f"DT property {name} is not one string")
    return values[0]
