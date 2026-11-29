#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
清空 .ko 的 __versions 段（把 sh_size 置 0）。

为什么有效（已由 vmlinux 反汇编证明）：
  check_version() 中
      num_versions = sh_size / sizeof(struct modversion_info);
      if (num_versions == 0) -> try_to_force_load() -> 打 taint 后 return 1（放行）
  而只有当「符号出现在表里且 CRC 不符」时才 return 0（拒绝）。
  => 段存在但为空，等于对所有符号放行。

注意：段必须仍然「存在」（versindex != 0），所以只改大小，不删段。
      若 versindex == 0，内核走的是另一条直接 return 0 的路径。
"""
import struct
import sys

SHT_SYMTAB = 2


def patch(path, dry=False):
    d = bytearray(open(path, "rb").read())
    if d[:4] != b"\x7fELF":
        raise SystemExit("不是 ELF 文件")
    if d[4] != 2:
        raise SystemExit("不是 ELF64")
    if d[5] != 1:
        raise SystemExit("不是小端")

    e_shoff = struct.unpack_from("<Q", d, 0x28)[0]
    e_shentsize = struct.unpack_from("<H", d, 0x3A)[0]
    e_shnum = struct.unpack_from("<H", d, 0x3C)[0]
    e_shstrndx = struct.unpack_from("<H", d, 0x3E)[0]

    str_off = struct.unpack_from("<Q", d, e_shoff + e_shstrndx * e_shentsize + 0x18)[0]

    def sec_name(off):
        p = str_off + off
        z = d.find(b"\0", p)
        return d[p:z].decode("utf-8", "replace")

    print(f"{'idx':>3} {'name':<28} {'type':>5} {'size':>10} {'offset':>10}")
    vers_idx = None
    for i in range(e_shnum):
        base = e_shoff + i * e_shentsize
        nm = sec_name(struct.unpack_from("<I", d, base)[0])
        typ = struct.unpack_from("<I", d, base + 4)[0]
        off = struct.unpack_from("<Q", d, base + 0x18)[0]
        size = struct.unpack_from("<Q", d, base + 0x20)[0]
        if nm or size:
            print(f"{i:>3} {nm:<28} {typ:>5} {size:>10} {off:>10}")
        if nm == "__versions":
            vers_idx = i

    if vers_idx is None:
        print("\n[!] 未找到 __versions 段 —— 该模块没有版本表，")
        print("    加载时会走 versindex==0 的分支，被直接拒绝（返回 0）。")
        print("    这不是可以忽略的情况，需要让 modpost 生成版本表。")
        return 1

    base = e_shoff + vers_idx * e_shentsize
    old = struct.unpack_from("<Q", d, base + 0x20)[0]
    if old == 0:
        print("\n[=] __versions 已经是 0 大小，无需处理")
        return 0
    print(f"\n[*] __versions: size {old} -> 0  ({old // 64} 个条目将被忽略)")
    if dry:
        print("[dry-run] 未写入")
        return 0
    struct.pack_into("<Q", d, base + 0x20, 0)
    open(path, "wb").write(d)
    print(f"[+] 已写入 {path}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    sys.exit(patch(sys.argv[1], dry="--dry-run" in sys.argv))
