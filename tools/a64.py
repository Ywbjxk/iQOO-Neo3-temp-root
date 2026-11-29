import struct
LT = 0xffffff8008080000          # vmlinux 链接基址
D  = open(r'fw/kernel_A817_30.bin','rb').read()

def rdw(off): return struct.unpack_from('<I', D, off)[0]

def adrp_target(insn, pc):
    if (insn & 0x9F000000) != 0x90000000: return None
    immlo = (insn >> 29) & 3
    immhi = (insn >> 5) & 0x7FFFF
    imm = (immhi << 2) | immlo
    if imm & (1 << 20): imm -= (1 << 21)
    rd = insn & 0x1F
    return rd, (pc & ~0xFFF) + (imm << 12)

def add_imm(insn):
    # add xd, xn, #imm{, lsl #12}  64-bit
    if (insn & 0x7F000000) != 0x11000000: return None
    sf = (insn >> 31) & 1
    if not sf: return None
    sh = (insn >> 22) & 1
    imm12 = (insn >> 10) & 0xFFF
    rn = (insn >> 5) & 0x1F
    rd = insn & 0x1F
    return rd, rn, imm12 << (12 if sh else 0)

def dis(off, n, base_va=None):
    va0 = (base_va if base_va is not None else off + LT)
    out = []
    for i in range(0, n, 4):
        insn = rdw(off + i)
        va = va0 + i
        t = adrp_target(insn, va)
        a = add_imm(insn)
        s = ''
        if t:
            s = 'adrp x%d, 0x%x' % (t[0], t[1])
        elif a and a[2] == 0 and a[0] == a[1]:
            s = 'mov x%d, x%d' % (a[0], a[1])
        elif a:
            s = 'add  x%d, x%d, #0x%x' % (a[0], a[1], a[2])
        elif (insn & 0xFFC00000) == 0xF9400000:
            rt = insn & 0x1F; rn = (insn >> 5) & 0x1F
            imm = ((insn >> 10) & 0xFFF) * 8
            s = 'ldr  x%d, [x%d, #0x%x]' % (rt, rn, imm)
        elif (insn & 0xFFC00000) == 0xB9400000:
            rt = insn & 0x1F; rn = (insn >> 5) & 0x1F
            imm = ((insn >> 10) & 0xFFF) * 4
            s = 'ldr  w%d, [x%d, #0x%x]' % (rt, rn, imm)
        elif (insn & 0xFC000000) == 0x94000000:
            imm = insn & 0x3FFFFFF
            if imm & (1 << 25): imm -= (1 << 26)
            s = 'bl   0x%x' % (va + imm * 4)
        elif (insn & 0xFC000000) == 0x14000000:
            imm = insn & 0x3FFFFFF
            if imm & (1 << 25): imm -= (1 << 26)
            s = 'b    0x%x' % (va + imm * 4)
        elif (insn & 0xFFFFFC1F) == 0xD63F0000:
            s = 'blr  x%d' % ((insn >> 5) & 0x1F)
        elif insn == 0xD65F03C0:
            s = 'ret'
        out.append((va, insn, s))
    return out

def show(va, n):
    off = va - LT
    print('=== 0x%x (off 0x%x) ===' % (va, off))
    for va_, insn, s in dis(off, n, va):
        print('  0x%x: %08x  %s' % (va_, insn, s))
