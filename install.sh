#!/usr/bin/env bash
# Ubuntu runtime setup. Run as the ordinary account that owns the browser profile.
set -euo pipefail
cd "$(dirname "$0")"
case ${1:-} in
    ''|--check) ;;
    *) echo "Usage: ./install.sh [--check]"; exit 2 ;;
esac
[[ $EUID != 0 ]] || { echo 'Run as the desktop user, without sudo.'; exit 1; }
. /etc/os-release
echo "$PRETTY_NAME / $(uname -m)"
cat /sys/class/dmi/id/product_name 2>/dev/null || true
sha256sum -c Pebble.apk.sha256
browser=$(command -v google-chrome || command -v chromium || command -v chromium-browser || true)
echo "Browser: ${browser:-Chrome or Chromium required}"
echo "Account groups: $(id -nG)"
packages=(adb android-sdk-platform-tools-common xvfb openbox xdotool python3-pil python3-qrcode xauth)
missing=()
for pkg in "${packages[@]}"; do
    if [[ $(dpkg-query -W -f='${db:Status-Status}' "$pkg" 2>/dev/null || true) != installed ]]; then
        missing+=("$pkg")
    fi
done
if (( ${#missing[@]} )); then
    echo "Missing runtime packages: ${missing[*]}"
    apt-get -s install --no-install-recommends "${missing[@]}"
else
    echo 'All runtime packages are present.'
fi
if [[ -z $browser ]]; then
    echo 'Install Chrome or Chromium first. No browser or snap is installed automatically.'
    exit 1
fi
[[ ${1:-} != --check ]] || exit 0
if (( ${#missing[@]} )); then
    sudo apt-get install --no-install-recommends "${missing[@]}"
fi
python3 -c 'import qrcode; from PIL import ImageGrab, features; assert features.check_feature("xcb"), "Pillow needs XCB support"'
if ! id -nG | grep -qw plugdev; then
    echo 'If adb reports insufficient permissions, check plugdev membership and USB device rules.'
fi
echo 'Ready. Connect the Kindle and run ./start.sh --show-locked'
echo 'To check battery state use ./power.py status'
