# -*- coding: utf-8 -*-
"""生成 一键提权.bat（GBK + CRLF）。改文案就改这里，别再手写 bat。"""
import io

bat = r'''@echo off
cd /d "%~dp0"
setlocal enabledelayedexpansion
title PD1981 临时 root - 只提权

rem ===== 固定配置（改这里之前先看 run.sh 头部的说明）=====
set "KO=exploit\out\ksu_dev_ok.ko"
set "KO_MD5=55806dba31402b068e9bb035527de1a7"
set "TMPD=%TEMP%\pd1981"
if not exist "%TMPD%" mkdir "%TMPD%" >nul 2>nul

echo ================================================
echo   PD1981 临时 root - 只提权
echo   只做提权：不挂载、不授权、不动你装的模块
echo   手机插 USB + 打开 USB 调试，双击本文件
echo ================================================
echo.

where adb >nul 2>nul
if errorlevel 1 (
    echo [x] 找不到 adb，请确认 adb 在 PATH 里
    goto :end
)

rem ===== 设备选择：本机只有一台在线才继续（插了多台时 adb 会报 more than one device）=====
set "SER="
set "MULTI="
for /f "skip=1 tokens=1,2" %%a in ('adb devices') do (
    if "%%b"=="device" (
        if defined SER ( set "MULTI=%%a" ) else set "SER=%%a"
    )
)
if defined MULTI (
    echo [x] 检测到多台设备在线（%SER% / !MULTI!），adb 无法确定目标
    echo     请只保留 PD1981 一台，或先 adb -s 手动指定
    goto :end
)
if not defined SER (
    echo [x] 没有在线设备，检查 USB 调试授权
    goto :end
)
echo [OK] 目标设备：%SER%
set "ADB=adb -s %SER%"

rem ===== 一键包：唯一真源是 dist\PD1981，bat 只负责推送 + 重试 =====
rem  逻辑都在手机端 run.sh 里（PC 和手机两条路线共用一个实现，避免再次不同步）。
if not exist "dist\PD1981\run.sh" (
    echo [x] 缺少 dist\PD1981\run.sh
    echo     先跑一次 tools/build_pkg.sh 再双击本文件
    goto :end
)
set "KO=dist\PD1981\ko\ksu_dev_ok.ko"
if not exist "%KO%" (
    echo [!] 找不到 %KO%
) else (
    for /f "usebackq delims=" %%h in (`powershell -NoProfile -Command "(Get-FileHash -Algorithm MD5 -LiteralPath '%KO%').Hash.ToLower()"`) do set "H=%%h"
    echo [i] 包内 ko 指纹：!H!
    if exist "dist\PD1981\ko\ksu_dev_ok.ko.md5" (
        set /p EXP=<"dist\PD1981\ko\ksu_dev_ok.ko.md5"
        if /i not "!H!"=="!EXP!" echo [!] 与包内 .md5 不一致（!EXP!）—— 包可能被手工改过
    )
)
echo.

rem ===== 命令行参数透传给 run.sh（--modules / --su）=====
set "RUNARGS="
if not "%*"=="" for %%a in (%*) do (
    if /i "%%a"=="--modules" set "RUNARGS=!RUNARGS! --modules"
    if /i "%%a"=="--su"      set "RUNARGS=!RUNARGS! --su"
)

echo [1/3] 等待设备...
%ADB% wait-for-device
adb devices
echo.

echo [2/3] 推送一键包到 /sdcard/PD1981（约 7.5MB，首次慢一点）...
%ADB% shell "rm -rf /sdcard/PD1981" >nul 2>nul
%ADB% push "dist\PD1981" "/sdcard/" >nul || ( echo    [x] 推送失败：dist\PD1981 -^> /sdcard/ & goto :pushfail )
%ADB% shell "sed -i 's/\r$//' /sdcard/PD1981/run.sh /sdcard/PD1981/sh/*.sh" >nul 2>nul
%ADB% shell "ls /sdcard/PD1981/sh" > "%TMPD%\sh.txt" 2>&1
findstr /c:"grants.sh" "%TMPD%\sh.txt" >nul
if errorlevel 1 (
    echo    [x] 包不完整（缺 grants.sh），重新打包后再试
    goto :pushfail
)
echo    完成：run.sh + bin/ + ko/ + sh/
echo.

echo [3/3] 执行提权（每轮约 1-2 分钟，别拔线）...
echo       手机端会自己判断"本 boot 是否已提权"，已提权会自动跳过抽卡
echo.
set TRY=0
set RB=0

set RB=0

:attempt
set /a TRY+=1
echo.
echo ---------- 第 !TRY! 轮 ----------
rem 设备端脚本输出是 UTF-8，而本窗口默认 936（GBK）→ 中文会显示成乱码。
rem 只在调用设备脚本这一小段切到 65001，回来立刻切回。
chcp 65001 >nul
%ADB% shell "sh /sdcard/PD1981/run.sh!RUNARGS!"
set BOOTRC=%errorlevel%
chcp 936 >nul
echo.
rem run.sh 的退出码：0 成功 / 2 自检失败 / 3 缺文件 / 4 本 boot 未命中
if "!BOOTRC!"=="2" goto :envfail
if "!BOOTRC!"=="3" goto :envfail

rem ===== 校验 1：root 本身 =====
%ADB% shell "/data/local/tmp/ksu -c id" > "%TMPD%\id.txt" 2>&1
findstr /c:"uid=0" "%TMPD%\id.txt" >nul
if errorlevel 1 goto :notok

rem ===== 校验 2：内核侧初始化完成 =====
%ADB% shell "cat /sys/module/kernelsu/parameters/init_stage" > "%TMPD%\st.txt" 2>&1
findstr /c:"5" "%TMPD%\st.txt" >nul
if errorlevel 1 goto :notok

goto :success

:notok
echo [.] 本轮未成功
if !TRY! GEQ 8 goto :fail_hard

%ADB% get-state >nul 2>nul
if errorlevel 1 (
    echo [.] 设备已重启（抽卡未中），等它回来...
    %ADB% wait-for-device
    timeout /t 30 >nul
    goto :attempt
)

rem 本 boot 的机会用完了：同一 boot 反复抽会崩机，所以直接重启换一次机会，
rem 不让你手按电源。连续重启 6 次仍不中才停下（那基本不是运气问题）。
set /a RB+=1
if !RB! GEQ 6 goto :too_many
echo [.] 本 boot 机会已用完 -> 自动重启换下一轮（第 !RB! 次）
%ADB% reboot
if errorlevel 1 (
    echo [x] adb reboot 被拒（系统可能异常），请长按电源键 10 秒后重跑
    goto :end
)
timeout /t 8 >nul
%ADB% wait-for-device
timeout /t 40 >nul
:waitboot
%ADB% shell getprop sys.boot_completed 2>nul | findstr /c:"1" >nul
if errorlevel 1 (
    timeout /t 10 >nul
    goto :waitboot
)
goto :attempt

:too_many
echo [x] 自动重启 !RB! 次仍未命中 —— 这多半不是运气问题
echo     检查：USB 线/口、adb 是否稳定、ko 与本机内核是否匹配
goto :end

:success
echo 结果校验通过
echo.
echo     root       :
type "%TMPD%\id.txt"
echo     init_stage :
type "%TMPD%\st.txt"
echo.
echo [OK] 成功（第 !TRY! 轮命中）：临时 root 就绪
echo.
echo 接下来（在手机上做）：
echo   1. 授权 App ：管理器 - 超级用户 - 打开开关
echo                  （会落盘，重启后自动恢复，不用再点；撤销同理）
echo   2. 核对授权 ：sh /sdcard/PD1981/run.sh --check
echo   3. 装/用模块：管理器 - 模块页；改完跑 sh /data/local/tmp/apply_modules.sh
echo   4. 看状态   ：sh /data/local/tmp/status.sh
echo.
goto :end

:pushfail
echo.
echo [x] 推送阶段失败。
echo     本地缺文件就先跑 tools/build_pkg.sh；设备端失败先确认 adb devices 在线。
goto :end

:envfail
echo.
echo [x] 手机端 run.sh 报环境错误（自检不通过 / 缺文件），不是抽卡问题。
echo     看上面 run.sh 的输出；日志在 /data/local/tmp/PD1981/run.log
echo     常见：/data/local/tmp 空间不足、包没推全、机型不是 arm64。
goto :end

:fail_hard
echo.
echo [x] 连续 3 轮未命中。重启手机后再双击本文件。

:end
echo.
pause
'''

# ko 指纹按当前文件现算（硬编码会过期，P138 那轮就因此误导过）
try:
    import hashlib
    _h = hashlib.md5(open('exploit/out/ksu_dev_ok.ko','rb').read()).hexdigest()
    bat = __import__('re').sub(r'set "KO_MD5=[0-9a-f]{32}"', 'set "KO_MD5=%s"' % _h, bat, count=1)
except OSError:
    pass

data = bat.replace('\r\n', '\n').replace('\n', '\r\n')
with io.open('一键提权.bat', 'wb') as f:
    f.write(data.encode('gbk'))
print('bytes=', len(data.encode('gbk')), 'CRLF=', data.count('\r\n'))
