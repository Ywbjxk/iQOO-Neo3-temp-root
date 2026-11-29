import sys, lief
b = lief.parse(sys.argv[1])
names = sys.argv[2:]
segs = [s for s in b.segments if 'LOAD' in str(s.type)]

def v2o(v):
    for s in segs:
        if s.virtual_address <= v < s.virtual_address + s.physical_size:
            return s.file_offset + (v - s.virtual_address)
    return None

idx = {}
for s in b.dynamic_symbols:
    if s.name:
        idx.setdefault(s.name, s)
for s in b.symbols:
    if s.name:
        idx.setdefault(s.name, s)

for n in names:
    s = idx.get(n)
    if s is None:
        print(f"{n:26s} NOT_FOUND")
    else:
        o = v2o(s.value)
        print(f"{n:26s} 0x{s.value:016x}  off={'0x%x' % o if o is not None else 'NA'}  size={s.size}  {s.binding}")
