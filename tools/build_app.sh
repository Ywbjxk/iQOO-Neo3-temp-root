#!/usr/bin/env bash
# build_app.sh —— 手工构建 PD1981 一键提权 App（不依赖 Gradle 联网）
#
# 只用本机已有的 Android build-tools：aapt2 / javac / d8 / apksigner
# 依赖：dev.rikka.shizuku {api,aidl,shared,provider} 13.1.5（已在 Gradle 缓存里）
#
# 产物：dist/app/PD1981-OneKey.apk
set -euo pipefail
cd "$(dirname "$0")/.."

SDK=${ANDROID_SDK:-"$LOCALAPPDATA/Android/Sdk"}
BT="$SDK/build-tools/35.0.0"
AJAR="$SDK/platforms/android-35/android.jar"
APKSIGNER="$BT/apksigner.bat"
# 签名密钥放 keystore/（会进仓库）：以前放 dist/ghost/，清一次构建产物就把密钥清了，
# 结果每个构建机生成新密钥、APK 签名对不上、手机得卸载重装。
KS=keystore/ghost.keystore
KSPASS=${KSPASS:-ghost123}
if [ ! -f "$KS" ]; then
    echo "==> 生成签名密钥 $KS（只需一次，之后请提交到仓库）"
    mkdir -p "$(dirname "$KS")"
    keytool -genkeypair -keystore "$KS" -storetype PKCS12 -alias ghost \
            -keyalg RSA -keysize 2048 -validity 10000 \
            -storepass "$KSPASS" -keypass "$KSPASS" \
            -dname "CN=PD1981, O=local, C=CN" >/dev/null 2>&1
fi

B=app/build
OUT=dist/app
mkdir -p "$B/jars" "$B/classes" "$B/dex" "$OUT" app/assets

[ -f "$AJAR" ] || { echo "!! 缺 android.jar: $AJAR"; exit 1; }

echo "==> 1/6 取出 Shizuku 的 classes.jar"
CACHE="$HOME/.gradle/caches/modules-2/files-2.1/dev.rikka.shizuku"
for a in api aidl shared provider; do
    src=$(find "$CACHE/$a" -name "*.aar" | head -1)
    [ -n "$src" ] || { echo "!! 找不到 $a 的 aar（先让 Gradle 拉过一次依赖）"; exit 1; }
    rm -rf "$B/jars/$a" && mkdir -p "$B/jars/$a"
    ( cd "$B/jars/$a" && python -c "import zipfile,sys;zipfile.ZipFile(sys.argv[1]).extract('classes.jar')" "$src" )
done
# Windows 上 javac 的 classpath 分隔符是 ;（不是 :）
JARS="$B/jars/api/classes.jar;$B/jars/aidl/classes.jar;$B/jars/shared/classes.jar;$B/jars/provider/classes.jar"

echo "==> 2/6 准备 assets（把 dist/PD1981 打进去，App 首次运行自己解包）"
rm -rf app/assets/pkg
mkdir -p app/assets
cp -r dist/PD1981 app/assets/pkg
# 包指纹：App 每次启动比一次，不一致就把内置包重解到 /sdcard/PD1981
# （否则改了 run.sh 的旧手机永远用的是第一次解出来的那份）
# 指纹覆盖整个包（含 sh/*.sh）：只算 run.sh + ko 的话，改了脚本不会让手机端重新解包
( cd app/assets/pkg && find . -type f ! -name pkgstamp.txt -print0 \
    | sort -z | xargs -0 md5sum | md5sum | cut -d' ' -f1 > pkgstamp.txt )
echo "     内置包体积：$(du -sh app/assets/pkg | cut -f1)  指纹：$(cat app/assets/pkg/pkgstamp.txt)"

echo "==> 3/6 aapt2 link"
# ${applicationId} 是 Gradle 占位符，手工构建要替换成真实包名
sed 's/${applicationId}/com.pd1981.onekey/g' app/AndroidManifest.xml > "$B/AndroidManifest.xml"
"$BT/aapt2.exe" link -o "$B/base.apk" \
    -I "$AJAR" \
    --manifest "$B/AndroidManifest.xml" \
    -A app/assets \
    --min-sdk-version 26 --target-sdk-version 33 \
    --version-code 1 --version-name 1.0

echo "==> 4/6 javac"
rm -rf "$B/classes" && mkdir -p "$B/classes"
find app/src -name "*.java" > "$B/srcs.txt"
# 注意：不能用 -bootclasspath（那样 JDK 的 LambdaMetafactory 就没了，lambda 编不过），
#      改成把 android.jar 放 classpath 最前面。
javac -encoding UTF-8 -source 8 -target 8 -nowarn \
      -classpath "$AJAR;$JARS" \
      -d "$B/classes" @"$B/srcs.txt" 2>&1 | grep -E "error|错误" | head -20 || true
[ -f "$B/classes/com/pd1981/onekey/MainActivity.class" ] || { echo "!! javac 失败"; exit 1; }

echo "==> 5/6 d8（含 Shizuku 库）"
rm -rf "$B/dex" && mkdir -p "$B/dex"
find "$B/classes" -name "*.class" > "$B/cls.txt"
"$BT/d8.bat" --lib "$AJAR" --min-api 26 --output "$B/dex" \
    @"$B/cls.txt" "$B/jars/api/classes.jar" "$B/jars/aidl/classes.jar" \
    "$B/jars/shared/classes.jar" "$B/jars/provider/classes.jar"

echo "==> 6/6 塞 dex + 签名"
# classes.dex 追加到包尾：不动已有条目 → resources.arsc 的对齐不会被破坏
python - "$B/base.apk" "$B/dex/classes.dex" "$OUT/PD1981-OneKey-unsigned.apk" <<'PY'
import sys, zipfile
base, dex, out = sys.argv[1:4]
data = open(dex, 'rb').read()
with zipfile.ZipFile(base) as z, zipfile.ZipFile(out, 'w') as o:
    for i in z.infolist():
        ni = zipfile.ZipInfo(i.filename, date_time=i.date_time)
        ni.compress_type = i.compress_type
        ni.external_attr = i.external_attr
        ni.create_system = i.create_system
        o.writestr(ni, z.read(i.filename))
    ni = zipfile.ZipInfo('classes.dex', date_time=(2026, 11, 26, 0, 0, 0))
    ni.compress_type = zipfile.ZIP_DEFLATED
    o.writestr(ni, data)
print('apk 组装完成')
PY

"$APKSIGNER" sign --ks "$KS" --ks-key-alias ghost \
    --ks-pass "pass:$KSPASS" --key-pass "pass:$KSPASS" \
    --v1-signing-enabled true --v2-signing-enabled true \
    "$OUT/PD1981-OneKey-unsigned.apk"
mv -f "$OUT/PD1981-OneKey-unsigned.apk" "$OUT/PD1981-OneKey.apk"
"$APKSIGNER" verify "$OUT/PD1981-OneKey.apk"

echo
echo "包已生成：$OUT/PD1981-OneKey.apk ($(du -h "$OUT/PD1981-OneKey.apk" | cut -f1))"
