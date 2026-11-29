#!/usr/bin/env python3
"""在重建的 vmlinux.elf 中定位关键符号并反汇编 remove_waiter。"""
import sys

import capstone
import lief

ELF = sys.argv[1] if len(sys.argv) > 1 else "fw/vmlinux.elf"
TARGETS = [
    "remove_waiter", "rt_mutex_adjust_prio_chain", "rt_mutex_start_proxy_lock",
    "futex_requeue", "futex_wait_requeue_pi", "task_blocks_on_rt_mutex",
    "inet6_protos", "core_pattern", "commit_creds", "prepare_kernel_cred",
    "init_cred", "init_task", "selinux_enforcing", "selinux_state",
    "modprobe_path", "call_usermodehelper", "sys_call_table",
]

b = lief.parse(ELF)
print(f"[i] imagebase = {hex(b.imagebase)}  symbols = {len(b.symbols)}")
syms = {}
for s in b.symbols:
    if s.name and s.name not in syms:
        syms[s.name] = s

print("\n=== 符号 ===")
for t in TARGETS:
    s = syms.get(t)
    print(f"{t:32s} {hex(s.value) if s else 'NOT FOUND':>18s}  size={s.size if s else 0}")

s = syms.get("remove_waiter")
if not s:
    print("\n[!] remove_waiter 未出现在符号表")
    raise SystemExit(1)

size = s.size if s.size else 320
raw = bytes(b.get_content_from_virtual_address(s.value, size))
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
md.detail = True

lines = []
for ins in md.disasm(raw, s.value):
    lines.append(f"{ins.address:#012x}  {ins.bytes.hex():<10s} {ins.mnemonic:<8s} {ins.op_str}")
    if ins.mnemonic in ("ret",) and len(lines) > 20:
        break

out = "\n".join(lines)
print(f"\n=== remove_waiter @ {hex(s.value)} ({len(lines)} 条指令) ===")
print(out)
open("fw/remove_waiter.asm", "w", encoding="utf-8").write(out + "\n")

print("\n=== 特征统计 ===")
print("str xzr,[..] 次数 :", sum(1 for l in lines if l.split()[2].startswith("str") and "xzr" in l))
for key in ("pi_lock", "ldr", "bl "):
    pass
n_bl = sum(1 for l in lines if " bl " in l)
print("bl 调用次数       :", n_bl)
