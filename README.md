# iQOO Neo3 临时 Root

在 **vivo iQOO Neo3 5G（V1981A / PD1981）** 上取得一次性 `uid=0`：不解锁 Bootloader、
不刷机、不改 boot 分区，**重启即失效**。

> 内核 `4.19.125-perf+` · 已在 Android 12 / 固件 `PD1981_A_8.17.30` 上验证

运行条件只有两条：**机型**与**内核版本**。Android 版本、固件号、架构不再作为门槛
（只在自检里显示）。但偏移量是按验证过的内核提取的固定值 —— 若某个固件重编过内核，
抽卡会不中，这属于预期，不是安装问题。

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

## 下载

手机端 App：[Releases](https://github.com/Ywbjxk/iQOO-Neo3-temp-root/releases) → `PD1981-OneKey.apk`。

App 自带全部所需文件（约 7.6 MB），装好后不需要再往手机里放任何东西，也不需要电脑。

## 使用

1. 安装 App，点「① 申请 Shizuku 权限」，在 Shizuku 弹窗里点允许；
2. 点「② 提权（只挂载，不重启）」，等日志跑完 —— 这一步不会重启任何东西；
3. 到 KernelSU 管理器里装你想装的模块；
4. 回到 App，点「③ 软重启（应用模块 / Zygisk）」，**你自己点才会重启**。

成功标志：`uid=0`、`overlay=1`、`certs` 大于 100、`/system/bin/su` 存在。

关于第 4 步：

- 软重启只重启 zygote（所有 App 闪一下，本界面会闪退，属正常），root 不丢；
- 它让 Zygisk / LSPosed 这类注入型模块生效，也会重建 overlay；
- **带 `system/` 文件的模块，如果是在②之后才装的，软重启不会把它的文件挂进去** ——
  这种改动要整机重启后重新点②才算真正应用（overlay 一个 boot 只能挂一次，重挂有硬复位风险，脚本会主动跳过）；
- 少数情况下系统判定 zygote 启动失败，会变成整机重启，root 随之丢失 —— 所以没有做自动重启，全部由你决定。

**前置条件**：Shizuku 必须已安装并处于运行状态。未 root 的设备，Shizuku 每次开机都要
用电脑 adb（无线调试）拉起一次 —— 这一步 App 替代不了。已 root 的设备可让 Shizuku 以 root 启动。

**有电脑**：双击 `一键提权.bat`（校验 → 推送 → 执行 → 自检），效果与 App 的②相同（只挂载，不重启）。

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

- 仅在该机型 / 内核 `4.19.125-perf+` 上验证；Android 版本与固件号不作门槛，但固件重编过内核时抽不中属正常；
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
