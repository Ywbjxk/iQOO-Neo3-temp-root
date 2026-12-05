# iQOO Neo3 临时 Root

在 **vivo iQOO Neo3 5G（V1981A / PD1981）** 上取得一次性 `uid=0`：不解锁 Bootloader、
不刷机、不改 boot 分区，**重启即失效**。

> Android 12 · 内核 `4.19.125-perf+` · 固件 `PD1981_A_8.17.30`

这是针对**单一固件**的实验性实现，不是通用 root 工具。换机型或固件需要重新适配，
本项目不提供跨设备的偏移表。

---

## 能力

| 能做 | 说明 |
|---|---|
| 临时 root | `uid=0` + 全 caps，重启后消失，每次开机执行一次 |
| 模块叠加 | 模块的 `system/` 以 overlayfs 叠加到 `/system`，真实分区零写入 |
| 模块生态 | 内核模块加载后，可配合 KernelSU 管理器、Zygisk、LSPosed 使用 |
| 证书 | 可把自定义 CA 叠加进系统证书目录，供抓包等场景使用 |

| 不做 | 原因 |
|---|---|
| 持久化 root | Bootloader 锁定，boot 分区不可写，所有改动只在内存 |
| 跨固件通用 | 符号与结构体偏移随固件变化，换版本即失效 |
| 稳定必中 | 非确定性利用；未命中会重启，重试即可 |

---

## 使用

**有电脑**：双击 `一键提权.bat`（校验 → 推送 → 执行 → 自检）。

**没电脑**（Shizuku 无线调试模式）：

```sh
sh /sdcard/Download/phone/go.sh
```

**已有 shell**：

```sh
sh /data/local/tmp/boot_all.sh
```

每次开机执行一次；重启后需重新执行，这是设计如此，不做持久化与开机自启。

---

## 目录

```
exploit/        设备端脚本与源码（入口 run.sh / go.sh）
exploit/ko/     内核模块源码
app/            手机端 App（Java，aapt2 + javac + d8 直接构建）
tools/          打包、符号处理与适配工具
一键提权.bat    PC 入口
```

---

## 构建

需要 Android NDK（r26d）与 SDK build-tools。仓库**不含**预编译产物、厂商固件和第三方二进制。

```sh
bash exploit/build/build_all.sh   # 用户态产物
bash exploit/ko/build30.sh        # 内核模块
bash tools/build_pkg.sh           # 设备端包 dist/PD1981/
bash tools/build_app.sh           # 手机端 APK
```

`build_pkg.sh` 需要三样仓库外的东西：KernelSU 发布页的 `ksud`、针对本机内核编译的
`.ko`、以及从目标固件提取的符号表。脚本会检查并提示缺哪一项。

---

## 已知限制

- 仅在该机型 / Android 12 / `4.19.125-perf+` 上验证；
- 利用为非确定性，失败可能触发重启，属预期；
- 重启失效，不做持久化；
- 部分应用启用证书固定，抓包需自行处理。

---

## 安全与免责

本项目涉及内核层提权，可能导致设备异常、数据丢失或失去保修。

- 仅用于**你本人持有**的设备，以及合法授权的安全研究；
- 不要在主力机、有重要数据或保修期内的设备上尝试；
- 不得用于他人设备、绕过付费内容或任何违法用途；
- 若厂商发布修复，本项目在新固件上失效属正常现象。

问题请走 GitHub Issues；涉及可能被滥用的细节，请用 Security Advisory 私下报告。

---

## 致谢

本项目的实现参考了 4.19 内核上若干公开的 root 项目与移植经验，以及以下开源项目：

| 项目 | 许可 | 关系 |
|---|---|---|
| [KernelSU](https://github.com/tiann/KernelSU) | GPL-2.0 | 模块机制与 `ksud` 接口的设计参考，未共享代码 |
| [LSPosed](https://github.com/LSPosed/LSPosed) | GPL-3.0 | 作为模块使用，需自行获取 |
| [Zygisk Next](https://github.com/Dr-TSNG/ZygiskNext) | GPL-3.0 | 同上 |
| [AOSP](https://android.googlesource.com/kernel/common) | GPL-2.0 | 内核结构体与符号推导的基准 |

仓库中的常量与符号表来自作者自有设备的 OTA 与内核镜像；厂商固件、设备 dump、
签名密钥与任何第三方二进制均**不在**本仓库中，也不提供下载。

## 许可

[MIT](LICENSE)
