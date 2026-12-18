#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if [[ $EUID == 0 ]]; then echo 'Run as your normal desktop user.'; exit 1; fi
if [[ ${1:-} == --setup ]]; then
    ./install.sh
    shift
elif [[ ${1:-} == --build ]]; then
    if [[ ! -x /usr/lib/jvm/java-17-openjdk-$(dpkg --print-architecture)/bin/javac ]] ||
       ! command -v aapt >/dev/null || ! command -v apksigner >/dev/null ||
       [[ ! -r /usr/lib/android-sdk/platforms/android-23/android.jar || ! -r /usr/lib/android-sdk/build-tools/debian/lib/dx.jar ]]; then
        echo "Missing build dependencies. See the Java and Android package list in start.sh."
        # openjdk-17-jdk-headless aapt apksigner dalvik-exchange android-sdk-platform-23
        exit 1
    fi
    export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-$(dpkg --print-architecture)
    export PATH="$JAVA_HOME/bin:$PATH"
    dir=$(mktemp -d)
    trap 'rm -rf "$dir"' EXIT
    jar=/usr/lib/android-sdk/platforms/android-23/android.jar
    mkdir "$dir/classes"
    javac --release 8 -classpath "$jar" -d "$dir/classes" Viewer.java
    java -cp /usr/lib/android-sdk/build-tools/debian/lib/dx.jar com.android.dx.command.Main --dex --output="$dir/classes.dex" "$dir/classes"
    aapt package -f -M AndroidManifest.xml -I "$jar" -F "$dir/viewer.apk"
    (cd "$dir" && aapt add viewer.apk classes.dex)
    if [[ ! -e local.jks ]]; then
        keytool -genkeypair -keystore local.jks -storetype JKS -storepass localbuild -keypass localbuild -alias viewer -keyalg RSA -keysize 2048 -validity 3650 -dname CN=LocalPebble
    fi
    apksigner sign --ks local.jks --ks-pass pass:localbuild --key-pass pass:localbuild --min-sdk-version 15 --v1-signing-enabled true --out Pebble.apk "$dir/viewer.apk"
    apksigner verify --min-sdk-version 15 Pebble.apk
    sha256sum Pebble.apk > Pebble.apk.sha256
    rm -rf "$dir"
    trap - EXIT
    echo 'APK built and signed. Run bash start.sh to update the viewer and start the desktop.'
    exit 0
fi
mode=normal
if [[ ${1:-} == --show-locked ]]; then
    mode=overlay
    echo "This mode can dismiss the Kindle swipe lock and expose the interactive desktop."
    shift
fi
if [[ ${1:-} == --power-test ]]; then
    export PEBBLE_POWER_TEST=1
    shift
fi
url=${1:-}
[[ -z $url || $url == https://* ]] || { echo 'Use an HTTPS address, or omit for the test page.'; exit 1; }
if [[ ! -f Pebble.apk ]]; then echo 'Copy the signed Pebble.apk from the ThinkPad, or run bash start.sh --build.'; exit 1; fi
sha256sum -c Pebble.apk.sha256
browser=$(command -v google-chrome || command -v chromium || command -v chromium-browser) || { echo 'Install Chrome or Chromium first.'; exit 1; }
if [[ $(adb -d shell getprop ro.product.model | tr -d '\r') != KFOT ]]; then
    echo 'Connect the KFOT over USB with ADB enabled, then rerun bash start.sh.'; exit 1
fi
# Stock ICS uses the legacy APK transfer protocol.
installed=$(adb -d shell dumpsys package local.pebble.display | tr -d '\r' | awk '/versionCode=/{print $1;exit}')
if [[ $installed != versionCode=5 ]]; then
    adb -d install --no-streaming -r Pebble.apk
fi
unset WAYLAND_DISPLAY SESSION_MANAGER DBUS_SESSION_BUS_ADDRESS
exec xvfb-run -a -s '-screen 0 1024x600x24 -nolisten tcp -noreset' python3 -u display.py "$browser" "$url" "$mode"
