#!/usr/bin/env python3
# Find code that references a given address in a Thumb-2 ARM image, by tracking
# adrp -> add / ldr pairs. Bring-up aid for the Edge TPU firmware (base 0x10000000).
import sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_OP_IMM, CS_OP_REG

path, want_s, span_s = sys.argv[1], sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 else "0x200")
want = int(want_s, 0)
span = int(span_s, 0)
b = open(path, "rb").read()
base = 0x10000000
start, end = 0x1000, min(0xfd000, len(b))
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md.detail = True
insns = list(md.disasm(b[start:end], base + start))
pages = {}
hits = []
for i, ins in enumerate(insns):
    m = ins.mnemonic
    ops = ins.operands
    if m == "adrp" and len(ops) == 2 and ops[0].type == CS_OP_REG and ops[1].type == CS_OP_IMM:
        pages[ins.reg_name(ops[0].reg)] = ops[1].imm
        continue
    if m in ("add", "ldr", "ldrb", "ldrh", "str", "add.w", "ldr.w") and len(ops) >= 2:
        dst = ins.reg_name(ops[0].reg) if ops[0].type == CS_OP_REG else None
        src = ins.reg_name(ops[1].reg) if ops[1].type == CS_OP_REG else None
        if dst and src and src in pages and len(ops) == 3 and ops[2].type == CS_OP_IMM:
            target = pages[src] + ops[2].imm
            if want <= target < want + span:
                hits.append(i)
for i in hits:
    lo, hi = max(0, i - 8), min(len(insns), i + 5)
    print(f"--- hit at {insns[i].address:#x}")
    for j in range(lo, hi):
        mark = ">>" if j == i else "  "
        print(f"{mark} {insns[j].address:#010x}: {insns[j].bytes.hex():<10} {insns[j].mnemonic}\t{insns[j].op_str}")
print(f"{len(hits)} reference(s) to {want:#x} .. {want+span:#x}")
