#!/usr/bin/env python3
"""反汇编 vmlinux.elf 中指定符号/地址的一段。"""
import sys

import capstone
import lief

ELF = "fw/vmlinux.elf"
b = lief.parse(ELF)
syms = {s.name: s.value for s in b.symbols if s.name}

target = sys.argv[1]
nbytes = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x200

va = syms.get(target)
if va is None:
    va = int(target, 16)
addr = va


def va2off(a):
    for seg in b.segments:
        if seg.virtual_address <= a < seg.virtual_address + seg.physical_size:
            return seg.file_offset + (a - seg.virtual_address)
    return None


off = va2off(addr)
if off is None:
    print(f"[!] {hex(addr)} 不在任何 segment 内")
    sys.exit(1)

with open(ELF, "rb") as f:
    f.seek(off)
    code = f.read(nbytes)

md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
md.detail = True
print(f"=== {target} @ {hex(addr)} ({nbytes} bytes) ===")
for i in md.disasm(code, addr):
    note = ""
    # 标注分支目标和 adrp/add 组合
    for op in i.operands:
        if op.type == capstone.arm64.ARM64_OP_IMM and op.imm > 0xffffff0000000000:
            nm = next((n for n, v in syms.items() if v == op.imm), "")
            if nm:
                note = f"   ; {nm}"
    print(f"{hex(i.address)}:  {i.mnemonic:<10s} {i.op_str}{note}")
