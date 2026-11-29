#!/usr/bin/env bash
# build_pkg.sh — 把 exploit/ 里的 payload 打包成手机端一键包 dist/PD1981/
set -euo pipefail
cd "$(dirname "$0")/.."

P=dist/PD1981
# preflight：这几个不是仓库内容，需要自行准备
#   exploit/out/ksud.real   ← KernelSU 发布页的 ksud
#   exploit/out/ksu_dev_ok.ko ← exploit/ko 编译产物
#   exploit/syms_static.txt   ← exploit/build/gen_syms.sh 生成
for f in exploit/out/ksud.real exploit/out/ksu_dev_ok.ko exploit/syms_static.txt; do
    [ -f "$f" ] || { echo "缺少 $f，见 README 编译一节"; exit 1; }
done
rm -rf "$P/bin" "$P/sh" "$P/ko"
mkdir -p "$P/bin" "$P/sh" "$P/ko"

# ── 二进制 ──
cp exploit/out/glpd106      "$P/bin/"
cp exploit/out/sud          "$P/bin/"
cp exploit/out/su           "$P/bin/ksu"          # 启动器在设备上叫 ksu
cp exploit/out/ksud.real    "$P/bin/"
cp exploit/out/ksud_bridge  "$P/bin/"
cp exploit/out/ksud_sh      "$P/bin/"
cp exploit/out/bindmnt      "$P/bin/"
cp exploit/out/asu          "$P/bin/"
[ -f exploit/out/kotool ]  && cp exploit/out/kotool  "$P/bin/" || true
[ -f exploit/out/dropuid ] && cp exploit/out/dropuid "$P/bin/" || true

# ── 内核模块 + 符号表 ──
cp exploit/out/ksu_dev_ok.ko "$P/ko/"
cp exploit/syms_static.txt   "$P/ko/"
# ko 指纹：手机端 run.sh 会拿它校验，避免"ko 与设备不匹配"被误当成抽卡没中
( cd "$P/ko" && md5sum ksu_dev_ok.ko | cut -d' ' -f1 > ksu_dev_ok.ko.md5 )

# ── 脚本 ──
for f in root.sh do_root.sh boot_all.sh apply_modules.sh modmount.sh mod_apply.sh \
         mod_mount.sh soft_reboot.sh grant.sh grants.sh check_app_root.sh status.sh kwatch.sh \
         su_module.sh enforce_off.sh fake_enforce.sh mod_chcon.sh; do
    [ -f "exploit/$f" ] && cp "exploit/$f" "$P/sh/"
done

cp exploit/go.sh "$P/run.sh"          # run.sh = go.sh（PC 推包后由它接管）
chmod +x "$P/run.sh" "$P"/sh/*.sh 2>/dev/null || true

cd dist
rm -f PD1981.zip
if command -v zip >/dev/null 2>&1; then
    zip -qr PD1981.zip PD1981
else
    python - <<'PY'
import zipfile, os
with zipfile.ZipFile('PD1981.zip','w',zipfile.ZIP_DEFLATED) as z:
    for root,_,files in os.walk('PD1981'):
        for f in files:
            p=os.path.join(root,f); z.write(p,p)
PY
fi
cd ..
echo "包已生成: dist/PD1981.zip  ($(du -h dist/PD1981.zip | cut -f1))"
echo "目录内容:"
find "$P" -maxdepth 2 -type f | sed 's/^/  /' | sort
