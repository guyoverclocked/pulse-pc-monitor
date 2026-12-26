#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
tools=${TOOLS:-/tmp/build-tools/android-15}
platform=${PLATFORM:-/tmp/platform/android-35/android.jar}
zxing=${ZXING:-/tmp/deps/zxing.jar}
compiler=${ECJ:-/tmp/ecj.jar}
build=$(mktemp -d)
mkdir "$build/classes" "$build/dex" "$build/res" "$build/res/drawable-nodpi"
cp web/192.png "$build/res/drawable-nodpi/icon.png"
"$tools/aapt2" compile --dir "$build/res" -o "$build/res.zip"
"$tools/aapt2" link -I "$platform" --manifest android/AndroidManifest.xml -A web -o "$build/app.apk" "$build/res.zip"
java -jar "$compiler" -1.8 -bootclasspath "$platform:$tools/core-lambda-stubs.jar" -classpath "$zxing" -d "$build/classes" android/*.java
"$tools/d8" --lib "$platform" --min-api 26 --output "$build/dex" "$zxing" "$build"/classes/app/pulse/pcmonitor/*.class
zip -jq "$build/app.apk" "$build/dex/classes.dex"
"$tools/zipalign" -f 4 "$build/app.apk" "$build/aligned.apk"
key=${KEYSTORE:-/tmp/pulse-test.p12}
export KSPASS=${KSPASS:-android}
if [ ! -f "$key" ]; then
    keytool -genkeypair -keystore "$key" -storepass:env KSPASS -alias pulse -keyalg RSA -keysize 2048 -validity 3650 -dname "CN=Pulse local build"
fi
"$tools/apksigner" sign --ks "$key" --ks-pass env:KSPASS --out Pulse.apk "$build/aligned.apk"
"$tools/apksigner" verify --verbose Pulse.apk
