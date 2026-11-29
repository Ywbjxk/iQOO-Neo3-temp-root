#!/usr/bin/env python3
"""反汇编 vmlinux.elf 中某符号的一段，抽取所有 [reg, #imm] 结构体字段访问。

用法:
  koff.py <sym> [len]         # 列出该函数内全部 imm 偏移（去重前 40 条）
  koff.py <sym> --grep <kw>   # 只显示含关键字（如 bl / plist / rb_）的行及附近
"""
import os
import re
import subprocess
import sys

from kdump import Elf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ELF = os.path.join(ROOT, "fw", "vmlinux.elf")
OBJDUMP = os.path.join(ROOT, "tools", "android-ndk-r26d", "toolchains", "llvm",
                       "prebuilt", "windows-x86_64", "bin", "llvm-objdump.exe")

e = Elf(ELF)


def disasm(sym, n):
    va = e.sym(sym)
    if va is None:
        raise SystemExit(f"符号不存在: {sym}")
    out = subprocess.run(
        [OBJDUMP, "-d", f"--start-address={va}", f"--stop-address={va + n}", ELF],
        capture_output=True, text=True, errors="ignore").stdout
    return va, out


IMM_RE = re.compile(r"\[(\w+)(?:,\s*#(-?0x[0-9a-f]+|-?\d+))?\]")


def main():
    sym = sys.argv[1]
    n = 0x400
    grep = None
    if len(sys.argv) > 2:
        if sys.argv[2] == "--grep":
            grep = sys.argv[3]
        else:
            n = int(sys.argv[2], 0)
    va, out = disasm(sym, n)
    lines = [l for l in out.splitlines() if re.match(r"^[0-9a-f]{16}:", l)]
    print(f"=== {sym} @ {hex(va)}  共 {len(lines)} 条指令 ===")
    if grep:
        for i, l in enumerate(lines):
            if grep in l:
                for j in range(max(0, i - 3), min(len(lines), i + 4)):
                    mark = ">>" if j == i else "  "
                    print(f"{mark} {lines[j][:120]}")
                print()
        return
    seen = {}
    for l in lines:
        for m in IMM_RE.finditer(l):
            imm = m.group(2)
            if imm is None:
                continue
            v = int(imm, 0)
            if v == 0:
                continue
            seen.setdefault(v, []).append(l[:110])
    for v in sorted(seen):
        print(f"  #{v:#06x}  x{len(seen[v])}")
        for l in seen[v][:2]:
            print(f"        {l}")


if __name__ == "__main__":
    main()
