#!/usr/bin/env python3
"""在重建的 vmlinux.elf 中按正则搜索符号。"""
import re
import sys

import lief

ELF = "fw/vmlinux.elf"
pat = sys.argv[1] if len(sys.argv) > 1 else "."

b = lief.parse(ELF)
rx = re.compile(pat, re.I)
hits = []
for s in b.symbols:
    if s.name and rx.search(s.name):
        hits.append((s.value, s.size, s.name))

print(f"[i] total symbols = {len(b.symbols)}  imagebase = {hex(b.imagebase)}")
print(f"[i] matched = {len(hits)}")
for v, sz, n in sorted(hits):
    print(f"{hex(v):>18s}  size={sz:<8d}  {n}")
