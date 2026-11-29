import sys, lief
from lief import ELF

path = sys.argv[1]
pat  = sys.argv[2] if len(sys.argv) > 2 else None
b = lief.parse(path)
print("imagebase", hex(b.imagebase), "entry", hex(b.entrypoint))

def v2o(v):
    for seg in b.segments:
        if 'LOAD' in str(seg.type):
            va = seg.virtual_address
            if va <= v < va + seg.physical_size:
                return seg.file_offset + (v - va)
    return None

syms = []
for s in b.dynamic_symbols:
    if s.name and (pat is None or pat in s.name):
        syms.append(s)
for s in b.symbols:
    if s.name and (pat is None or pat in s.name):
        syms.append(s)
seen = set()
for s in syms:
    if s.name in seen:
        continue
    seen.add(s.name)
    off = v2o(s.value)
    print(f"{s.name:40s} vaddr=0x{s.value:x} off={'0x%x' % off if off is not None else 'NA'} size={s.size} bind={s.binding} vis={s.visibility}")
