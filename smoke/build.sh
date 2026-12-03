#!/data/data/com.termux/files/usr/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
FRAMEWORK_RES=${ANDROID_FRAMEWORK_RES:-/system/framework/framework-res.apk}
OUT="$ROOT/build"
STAGE="$OUT/stage"
APK="$OUT/hello-arm64-v8a.apk"
KEYSTORE="$OUT/debug.keystore"

for tool in clang aapt2 zipalign apksigner zip unzip keytool patchelf; do
    command -v "$tool" >/dev/null 2>&1 || { echo "Missing tool: $tool" >&2; exit 1; }
done
test -r "$FRAMEWORK_RES" || { echo "Missing Android framework resources: $FRAMEWORK_RES" >&2; exit 1; }
mkdir -p "$OUT"
CC=clang
if command -v ccache >/dev/null 2>&1; then CC="$(command -v ccache) $CC"; fi
$CC --unwindlib=none --target=aarch64-linux-android24 \
    -shared -fPIC -O2 -Wall -Wextra -Werror -Wl,--no-undefined \
    "$ROOT/src/smoke.c" -L/system/lib64 -landroid -llog -o "$OUT/libsmoke.so" >"$OUT/clang.log" 2>&1 || { cat "$OUT/clang.log" >&2; exit 1; }
patchelf --remove-rpath "$OUT/libsmoke.so"
aapt2 link -o "$OUT/unsigned.apk" --manifest "$ROOT/AndroidManifest.xml" \
    --min-sdk-version 24 --target-sdk-version 35 --version-code 1 --version-name 1.0 \
    -I "$FRAMEWORK_RES" >"$OUT/aapt2.log" 2>&1 || { cat "$OUT/aapt2.log" >&2; exit 1; }
rm -rf "$STAGE"
mkdir -p "$STAGE/lib/arm64-v8a"
unzip -q "$OUT/unsigned.apk" -d "$STAGE"
cp "$OUT/libsmoke.so" "$STAGE/lib/arm64-v8a/libsmoke.so"
(
    cd "$STAGE"
    zip -q -X -r -0 "$OUT/unsigned-with-lib.apk" .
)
zipalign -f -p 4 "$OUT/unsigned-with-lib.apk" "$OUT/aligned.apk" >"$OUT/zipalign.log" 2>&1 || { cat "$OUT/zipalign.log" >&2; exit 1; }
if [ ! -f "$KEYSTORE" ]; then
    keytool -genkeypair -keystore "$KEYSTORE" -storepass android -keypass android \
        -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \
        -dname "CN=Android Debug,O=Android,C=US" >"$OUT/keytool.log" 2>&1 || { cat "$OUT/keytool.log" >&2; exit 1; }
fi
apksigner sign --ks "$KEYSTORE" --ks-pass pass:android --key-pass pass:android \
    --out "$APK" "$OUT/aligned.apk" >"$OUT/apksigner.log" 2>&1 || { cat "$OUT/apksigner.log" >&2; exit 1; }
apksigner verify --verbose "$APK" >"$OUT/verify.log" 2>&1 || { cat "$OUT/verify.log" >&2; exit 1; }
unzip -Z1 "$APK" | grep -q '^lib/arm64-v8a/libsmoke.so$' || { echo "ARM64 library missing from APK" >&2; exit 1; }
printf 'APK=%s\nABI=arm64-v8a\nACTIVITY=android.app.NativeActivity\nTAG=%s\nMESSAGE=SMOKE_VISIBLE_MESSAGE=%s\n' "$APK" "FullCodeSmoke" "Hola mundo"
cat "$OUT/verify.log"
