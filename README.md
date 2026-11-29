# PD1981 临时 Root

在 **vivo iQOO Neo3 5G（V1981A / PD1981）** 上，不刷机、不解 BL、不改 boot 分区拿到 `uid=0`，
并把模块文件叠加到 `/system`。**重启即失效。**

> 目标：Android 12 · 内核 `4.19.125-perf+` · 固件 `PD1981_A_8.17.30`
> BL 锁死 · dm-verity enforcing · SELinux 全局 Enforcing

这是**针对单一固件的实现**，不是通用 root 工具。仓库开的是「怎么做到的」：
漏洞怎么用、常量怎么推、模块怎么落地。换机型或固件要重新推导，见 [适配指南](#适配指南)。

---

## 能力与边界

| 能做 | 说明 |
|---|---|
| 临时 root | `uid=0` + 全 caps，重启消失，每次开机跑一次入口 |
| 模块叠加 | 模块的 `system/` 叠加到 `/system`（overlayfs），分区零写入 |
| 对接模块生态 | 内核模块加载后，KernelSU 管理器、Zygisk、LSPosed 都可用 |

| 不能做 | 原因 |
|---|---|
| 持久化 root | BL 锁着，装不了 Magisk，所有改动在内存里 |
| 跨固件通用 | 符号与偏移随固件变化，换版本即失效 |
| 稳定必中 | 竞态型利用，命中率约一半；未命中会 panic 重启 |

---

## 链路

```
CVE-2026-43499（futex PI 类型混淆）
  └─ 栈上 waiter 与 sendmsg iovstack 重叠 → rb_erase 落一次 8 字节写
       └─ KASLR（静态符号 + slide）→ 泄漏 cred（perf_event_open）
            └─ cred → init_cred：uid 0 + 全 caps
                 └─ insmod 自研 ko（su 兼容 + overlayfs）
                      └─ 模块 system/ 叠加到 /system → Zygisk / LSPosed 可用
```

---

## 实现原理

### 1. 原语：从「打崩」到「可控写」

公开 PoC 只能让设备崩溃。要变成能力，关键在**控制写入的位置和值**。

利用点：`futex_wait_requeue_pi` 处理 requeue 时把 `rt_mutex_waiter` 放在**栈上**，
该栈帧与同线程 `sendmsg` 的 `iovstack` 重叠。栈回收后 `rb_erase` 解引用到的就是攻击者
布置的字段，于是红黑树的父子指针写入变成了「往指定地址写 8 字节」。

关键约束：

- **必须走「造环 + EDEADLK」路径**。`--nochain` / `--holdonly` 这类"更安全"的写法 100% 未命中：
  owner 提前让位会让当前线程自己变成 owner，`remove_waiter` 就把雷拆了；
- **一次开机只跑一次**。UAF 会在内核留下脏状态，第二次几乎必崩；
- 命中是竞态，约一半概率；未命中会 panic 重启，重启后重来。

代码：`exploit/src/gl_pd1981.c`（`--capw-root` 拿 caps、`--raw <addr> <val>` 写任意地址、
`--dry` 只取 slide）。

### 2. KASLR

```sh
./glpd106 --dry                 # 输出 slide 与 _text
./kotool add <sym_addr> <slide>  # 64 位加法交给 kotool（mksh 的 $(( )) 会溢出）
```

`_text` 低 16 位恒为 0（页对齐），低 32 位加法不会进位。符号表来自目标固件的 `vmlinux`，
用 `tools/elfsym.py`、`tools/find_sym.py` 提取。

### 3. 提权：改 cred，不改自己

不能直接改当前进程的 cred：**返回用户态时内核会重读 cred**，直接崩。做法是跨进程改：

1. 子进程先做一次写入，留下"做过事"的身份便于定位；
2. `perf_event_open` 泄漏 `current->cred`（`check_kill_permission` 里 `x9` 带出）；
3. 同法再采一次 `task_struct`（`x8` / `x21`），**两次一致才采用**，避免误判；
4. 把子进程 `cred` 改成 `init_cred`，子进程随即 `uid=0` + 全 caps；
5. 子进程起 `su --daemon`（abstract socket），客户端落到 `/data/local/tmp/ksu`。

SELinux 仍 Enforcing：只在目标任务上置 `thread_info.flags` 的 bit63 让该任务的拒绝被忽略，
**不动全局 enforcing**。

### 4. 内核模块：只补两个洞

`exploit/ko/` 编出来的模块不实现 root（root 已经拿到了），只补：

| 能力 | 为什么需要 |
|---|---|
| `su` 兼容层 | 既有 root App 按 `su` 语义调用；厂商 LSM **按文件名拦 `su`**，所以入口叫 `ksu`，内部再转 |
| overlayfs 组装 | 把模块 `system/` 叠到 `/system`，分区零写入 |

约束：insmod 前必须**零写 `sig_enforce`**（内核签名校验），否则 `EPERM`；
4.19 上**同一挂载点最多两层** overlay，挂载必须幂等；模块文件名必须是 `kernelsu.ko`，
否则内核按名字校验返回 `ENOEXEC`。

### 5. 为什么 Zygisk / LSPosed 能跑

模块脚本（`post-fs-data.sh` / `service.sh`）原本由内核在开机早期调用；我们的 ko 不接管开机
阶段，所以由 `apply_modules.sh` 手动补跑：

```sh
ksud post-fs-data                                    # 起 zygiskd（Zygisk Next 的注入器）
setprop ctl.stop zygote; setprop ctl.start zygote     # 关键：注入点是 zygote 重启
```

两条经验：**`stop`/`start`（framework 级）不会触发 Zygisk 注入**，必须直接重启 `zygote`；
LSPosed 的 `lspd` 要在 `stop` 之后、`start` 之前起，框架起来后再重启一次（否则
PackageManager 坏，模块永远启用不了）。

---

## 目录

```
exploit/src/       原语与服务（C / 汇编），gl_pd1981.c 是利用本体
exploit/ko/        内核模块：su 兼容层 + overlayfs
exploit/*.sh       运行脚本：入口、提权、挂载、装模块
exploit/build/     build_all.sh（编产物）、gen_syms.sh、mkpatch.sh
app/               手机端一键包（Java，aapt2 + javac + d8 直接编）
tools/             适配工具：符号提取、反汇编、boot 解包、打包
一键提权.bat        PC 入口
```

`sysadd` 是隐藏层（`/data/adb/ksu/sysadd`）：放 `su` 与自定义 CA，不占模块位，
因此管理器模块页看不到它。

---

## 用法

**有电脑**：双击 `一键提权.bat`
（校验 → 推送 → 提权 → 模块叠加 → 自检；未命中自动重启重试）

**没电脑**：Shizuku 无线调试模式下

```sh
sh /sdcard/Download/phone/go.sh
```

**已有 root shell**

```sh
sh /data/local/tmp/boot_all.sh
```

root 命令统一走 `/data/local/tmp/ksu -c "..."`（不能叫 `su`，厂商 LSM 按文件名拦）。

**一次开机的正确节奏**

```
1. 开机 → 等 load 稳定（别在高负载抢竞态）
2. 零写 sig_enforce（一次，失败就重启，不重试）
3. capw-root 提权（内部最多 3 次换 floff）
4. insmod 内核模块
5. 挂 overlay + 跑模块脚本 + 重启 zygote
```

第 2、3 步都消耗 UAF 窗口，**同一 boot 内不要反复尝试**——最容易踩的坑，代价是重启重来。

---

## 编译

需要 Android NDK（r26d）与 SDK build-tools；仓库不含 NDK，也不含预编译产物。

```sh
bash exploit/build/build_all.sh   # 13 个用户态产物 → exploit/out/（arm64 静态）
bash exploit/ko/build30.sh        # 内核模块
bash tools/build_pkg.sh           # 打手机端包 dist/PD1981/
bash tools/build_app.sh           # 打 APK
```

`一键提权.bat` 依赖 `dist/PD1981/`，第一次用之前要先跑前两条。
`build_pkg.sh` 还需要三样**仓库里没有**的东西（脚本会检查并提示）：

| 文件 | 来源 |
|---|---|
| `exploit/out/ksud.real` | KernelSU 发布页的 `ksud`（本项目只用它做模块管理） |
| `exploit/out/ksu_dev_ok.ko` | 用 `exploit/ko/build30.sh` 针对本机内核编译 |
| `exploit/syms_static.txt` | `tools/gen_syms.py` 从 `vmlinux` 生成 |

---

## 适配指南

前提：内核必须同源分支（本项目 `4.19.125-perf+`，非 GKI）。跨大版本不是改常量能解决的，
`rt_mutex` 结构与返回值路径都变了。

### 材料

| 材料 | 用途 | 从哪来 |
|---|---|---|
| 官方 OTA | 取 `boot.img` / `vmlinux` | 厂商固件下载页 |
| `vmlinux.elf`（未 strip） | 符号地址、结构体布局 | 从 `boot.img` 解出内核后还原 |
| 内核源码（GPL 包） | 结构体偏移、函数签名 | 厂商开源中心 |

```sh
python3 tools/unpack_boot.py boot.img
python3 tools/elfsym.py vmlinux.elf > syms_all.txt
python3 tools/gen_syms.py syms_all.txt > syms_static.txt
```

### 三个必须核对的值

| 值 | 怎么算 | 判据 |
|---|---|---|
| `_text` / `slide` | `./glpd106 --dry` | 输出正常，且 `_text` 低 16 位为 0 |
| `sig_enforce` | 符号表查符号 + slide | 零写后 `insmod` 不再 `EPERM` |
| `selinux_state` / `enforcing` | 同上 | 零写后 `cat /sys/fs/selinux/enforce` 变 `0` |

结构体偏移（`cred` / `task_struct`）**必须用目标固件重新确认**，不要沿用别人的表：

```sh
python3 tools/find_sym.py vmlinux.elf cred
python3 tools/disas.py   vmlinux.elf <func>     # 看 x8/x9/x21 这类带出 cred 的寄存器
python3 tools/koff.py    vmlinux.elf <struct>   # 推结构体偏移
```

### 常见失败模式

| 现象 | 原因 | 处理 |
|---|---|---|
| `insmod: Operation not permitted` | `sig_enforce` 没零写成功 | 重跑零写；未命中就重启，**不要同 boot 连试** |
| `insmod: Unknown symbol` | 符号被裁剪或名字不同 | `symgrep` 确认，换同义导出符号 |
| `insmod: Exec format error` | 模块文件名不对 | 改名 `kernelsu.ko` |
| 日志出现 `uaf_done=0` | 触发路径与该内核不匹配 | 说明这条 CVE 在此内核不可用，换路线，别在参数上死磕 |
| 提权后立刻崩 | 改了**当前进程**的 cred | 必须跨进程改（见上一节） |
| overlay 挂不上 | 同挂载点已有两层 | 卸载后重挂，或改单次组装 |
| 模块文件"看不见" | overlay 没挂上 / 模块缺 `system/` | `grep "overlay /system" /proc/1/mounts` |
| Zygisk 不注入 | 用 `stop`/`start` 重启了 framework | 必须 `setprop ctl.stop/start zygote` |
| LSPosed 显示"部分激活" | `lspd` 起太晚或不在 su 域 | 窗口期起 lspd，框架起来后再重启一次 |
| 管理器"未检测到驱动" | ko 没加载 | `grep kernelsu /proc/modules` |

---

## 安全与免责

**仅用于本人自有设备的安全研究与系统维护。**

- 使用风险自负：利用是竞态型，约一半命中；未命中会 panic 重启，反复尝试可能损坏文件系统；
- 修改 `cred` 属内核数据结构篡改，出错会导致不可预期崩溃，极端情况需要恢复出厂；
- **不要**在主力机、有重要数据、或保修期内的设备上尝试；
- 不得用于他人设备、绕过付费内容/授权、或任何违反当地法律的用途；
- 涉及的 CVE 已由上游披露；本仓库**不含**厂商固件、签名密钥或任何第三方专有二进制；
- 若厂商发布修复，本项目在其上必然失效——这是预期行为，请勿为此提 issue。

问题反馈走 GitHub Issues；若发现可能被滥用的改动，请用 Security Advisory 私下报告。

---

## 来源与致谢

### 首要

| 贡献者 | 贡献 |
|---|---|
| **酷安网友 whs201212** | 提供了可用的 PoC。在此之前，公开 PoC 在本机上只能打崩；有了这份 PoC，项目才从"触发"推进到"可控写"——他是这个项目真正的起点 |

### 4.x 内核上的先行者

这个项目能少走弯路，靠的是下面几个把 4.19 跑通的人。他们踩过的坑，我们直接拿来当判据：

| 项目 | 借到了什么 |
|---|---|
| **GhostLock**（NebuSec / VEGA，CVE-2026-43499，修复 commit `3bfdc63936dd`） | 漏洞本身：`remove_waiter()` 在 PI 回滚时清错任务的 `pi_blocked_on` → waiter 内核栈 UAF。另有 realme X2（RMX1991CN）的一键包，证明「锁 BL + 官方 KernelSU LKM + tethered su」这个形态在 4.19 上成立——我们做的是同一形态 |
| [**awjdxcy/ghostlock-pju110-4.19-ksu**](https://github.com/awjdxcy/ghostlock-pju110-4.19-ksu) | 4.19 的可行性判据；waiter 与 iovstack 的几何关系（他们差 `0x50`，本机 `Δ=0`），我们先前的偏差就是靠它校正的 |
| [**natsuu233/GhostLock-MatePad11**](https://github.com/natsuu233/GhostLock-MatePad11) | 另一台 4.19.157 设备上的移植流程与偏移取法（DBY-W09 / HarmonyOS 4.2） |
| [**Gr1ffend0r/CVE-2026-98260-Xiaomi-17-Pro-Max**](https://github.com/Gr1ffend0r/CVE-2026-98260-Xiaomi-17-Pro-Max)（`docs/KERNELSU.md`） | late-load 形态的对照：`finit_module` 加载 ko、`current->pid != 1` 即越狱模式、root 与 ko 只在本 boot 有效——和本项目的处境 1:1 |

### 生态

| 项目 | 许可 | 关系 |
|---|---|---|
| [KernelSU](https://github.com/tiann/KernelSU) | GPL-2.0 | `ksud` 接口与模块机制的设计参考；自研内核模块**不共享其代码**，仅按同构接口对接 |
| [LSPosed](https://github.com/LSPosed/LSPosed) | GPL-3.0 | 作为模块安装使用，由使用者自行获取 |
| [Zygisk Next](https://github.com/Dr-TSNG/ZygiskNext) | GPL-3.0 | 同上 |
| [AOSP](https://android.googlesource.com/kernel/common) | GPL-2.0 | 4.19 内核结构体与符号推导的基准 |
| Android SDK / NDK | Google 许可 | 仅构建期使用 |

仓库中的常量与符号表来自**作者自有设备**的 OTA 与内核镜像；这些文件（厂商 `boot.img`、
`vmlinux`、设备 dump）不在仓库中，也不提供下载。上述项目也**没有任何二进制或源码副本**
进入本仓库。

## 许可

[MIT](LICENSE)
