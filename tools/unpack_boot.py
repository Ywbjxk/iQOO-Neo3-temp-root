#!/usr/bin/env python3
"""解析 Android boot.img 头部 v0-v4，导出 kernel / ramdisk / dtb，并探测内核版本。"""
import json
import os
import struct
import sys

MAGIC = b"ANDROID!"
COMPRESS = {
    b"\x1f\x8b": "gzip",
    b"\x04\x22\x4d\x18": "lz4",
    b"\x28\xb5\x2f\xfd": "zstd",
    b"\xfd7zXZ\x00": "xz",
    b"\x5d\x00\x00": "lzma",
    b"BZh": "bzip2",
}


def u32(d, off):
    return struct.unpack_from("<I", d, off)[0]


def u64(d, off):
    return struct.unpack_from("<Q", d, off)[0]


def cstr(b):
    return b.split(b"\x00", 1)[0].decode("utf-8", "replace")


def align(n, p):
    return (n + p - 1) // p * p


def parse(path):
    d = open(path, "rb").read()
    if d[:8] != MAGIC:
        raise SystemExit("不是 Android boot image（magic 不匹配）")

    ver = u32(d, 40)
    info = {"file": path, "size": len(d), "header_version": ver}

    if ver >= 3:
        info["kernel_size"] = u32(d, 8)
        info["ramdisk_size"] = u32(d, 12)
        info["os_version_raw"] = hex(u32(d, 16))
        info["header_size"] = u32(d, 20)
        info["cmdline"] = cstr(d[44:44 + 1536])
        hs = info["header_size"]
        koff = align(hs, 4096)
        info["kernel_offset"] = koff
        info["ramdisk_offset"] = align(koff + info["kernel_size"], 4096)
        if ver == 4:
            info["signature_size"] = u32(d, 1580)
    else:
        info["kernel_size"] = u32(d, 8)
        info["kernel_addr"] = hex(u32(d, 12))
        info["ramdisk_size"] = u32(d, 16)
        info["page_size"] = u32(d, 36)
        info["os_version_raw"] = hex(u32(d, 44))
        info["name"] = cstr(d[48:64])
        info["cmdline"] = cstr(d[64:576]) + cstr(d[608:1632])
        p = info["page_size"]
        info["kernel_offset"] = p
        info["ramdisk_offset"] = align(p + info["kernel_size"], p)
        info["second_offset"] = align(info["ramdisk_offset"] + info["ramdisk_size"], p)
        if ver >= 1:
            info["recovery_dtbo_size"] = u32(d, 1632)
            info["header_size"] = u32(d, 1644)
        if ver >= 2:
            info["dtb_size"] = u32(d, 1648)
            info["dtb_offset"] = align(info["second_offset"] + u32(d, 24), p)

    osv = int(info["os_version_raw"], 16)
    if osv:
        a = (osv >> 25) & 0x7F
        b = (osv >> 18) & 0x7F
        c = (osv >> 11) & 0x7F
        y = ((osv >> 4) & 0x7F) + 2000
        m = osv & 0xF
        info["os_version"] = f"{a}.{b}.{c} / {y}-{m:02d}"

    koff, ksz = info["kernel_offset"], info["kernel_size"]
    kernel = d[koff:koff + ksz]
    outdir = os.path.dirname(os.path.abspath(path))
    kpath = os.path.join(outdir, "kernel.bin")
    open(kpath, "wb").write(kernel)
    info["kernel_out"] = kpath

    head = kernel[:8]
    fmt = next((v for k, v in COMPRESS.items() if head.startswith(k)), None)
    info["kernel_compress"] = fmt or "raw/unknown"
    info["kernel_head_hex"] = head.hex()

    roff, rsz = info["ramdisk_offset"], info["ramdisk_size"]
    if rsz and roff + rsz <= len(d):
        rpath = os.path.join(outdir, "ramdisk.bin")
        open(rpath, "wb").write(d[roff:roff + rsz])
        info["ramdisk_out"] = rpath
        rh = d[roff:roff + 6]
        info["ramdisk_compress"] = next((v for k, v in COMPRESS.items() if rh.startswith(k)), "raw/unknown")

    for key in ("Linux version", "6.1.", "5.10.", "5.4.", "4.19.", "4.14."):
        idx = kernel.find(key.encode())
        if idx != -1:
            info.setdefault("kernel_version_hits", {})[key] = cstr(kernel[idx:idx + 120])

    return info


if __name__ == "__main__":
    p = sys.argv[1] if len(sys.argv) > 1 else "fw/boot.img"
    info = parse(p)
    print(json.dumps(info, indent=2, ensure_ascii=False))
