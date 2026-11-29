#!/usr/bin/env python3
"""从真实内核镜像 fw/vmlinux.elf 重建 syms_static.txt（链接期绝对地址）。

背景：旧 syms_static.txt 里有 81/141 个符号的地址与 vmlinux.elf 不一致
（例如 __kmalloc 差 -0x50、__arch_copy_from_user 差 -0x6400、__list_add_valid 差 -0x4110）。
selfreloc.py 会把这些「链接地址 + slide」直接写进模块的 UNDEF 符号，
于是模块里每一次内核调用都跳到错误位置 —— ksu init 一进内核就整机复位就是这么来的。
hello.ko 不走 selfreloc（用内核自身重定位），所以一直正常。

用法: gen_syms.py <ko> <vmlinux.nm> <out.txt>
"""
import struct, sys


def ko_undef_syms(path):
    d = open(path, 'rb').read()
    e_shoff, = struct.unpack_from('<Q', d, 0x28)
    es, n, shstrndx = struct.unpack_from('<HHH', d, 0x3a)
    secs = []
    for i in range(n):
        o = e_shoff + i * es
        nm, ty, fl, addr, off, sz, li, inf, al, ent = struct.unpack_from('<IIQQQQIIQQ', d, o)
        secs.append(dict(nm=nm, ty=ty, off=off, sz=sz, li=li))
    shstr = secs[shstrndx]['off']

    def sname(k):
        e = d.index(b'\x00', shstr + k)
        return d[shstr + k:e].decode('latin-1')

    symtab = [s for s in secs if s['ty'] == 2][0]
    strtab = secs[symtab['li']]['off']

    def str_at(k):
        e = d.index(b'\x00', strtab + k)
        return d[strtab + k:e].decode('latin-1')

    out = []
    for k in range(symtab['sz'] // 24):
        o = symtab['off'] + k * 24
        st_name, st_info, st_other, st_shndx, st_value, st_size = struct.unpack_from('<IBBHQQ', d, o)
        if st_shndx != 0 or st_name == 0:
            continue
        nm = str_at(st_name)
        if nm and nm not in out:
            out.append(nm)
    return out


def main():
    ko, nmf, out = sys.argv[1], sys.argv[2], sys.argv[3]
    want = ko_undef_syms(ko)
    print('ko UNDEF symbols: %d' % len(want))

    # vmlinux nm: 优先取全局符号(T/t 里取 T)，否则任意
    best = {}
    for ln in open(nmf):
        p = ln.split()
        if len(p) != 3:
            continue
        addr, typ, name = p
        if typ == 'U':
            continue
        cur = best.get(name)
        rank = {'T': 0, 'D': 0, 'B': 0, 'R': 0, 't': 1, 'd': 1, 'b': 1, 'r': 1, 'W': 2, 'w': 2, 'V': 3}.get(typ, 4)
        if cur is None or rank < cur[2]:
            best[name] = (addr, typ, rank)

    hit, miss = [], []
    for s in want:
        if s in best:
            hit.append((best[s][0], s))
        else:
            miss.append(s)

    with open(out, 'w') as f:
        for a, s in sorted(hit, key=lambda x: x[0]):
            f.write('%s %s\n' % (a, s))
    print('written %d, missing %d' % (len(hit), len(miss)))
    for m in miss:
        print('  MISS', m)
    return 0 if not miss else 3


if __name__ == '__main__':
    sys.exit(main())
