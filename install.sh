#!/usr/bin/env bash
# Ubuntu runtime setup. Run as the ordinary account that owns the browser profile.
set -euo pipefail
cd "$(dirname "$0")"
check=0
browser_mode=0
for option in "$@"; do
    case $option in
        --check) check=1 ;;
        --browser) browser_mode=1 ;;
        *) echo 'Usage: ./install.sh [--check] [--browser]'; exit 2 ;;
    esac
done
[[ $EUID != 0 ]] || { echo 'Run as the desktop user, without sudo.'; exit 1; }
. /etc/os-release
echo "$PRETTY_NAME / $(uname -m)"
cat /sys/class/dmi/id/product_name 2>/dev/null || true
sha256sum -c Pebble.apk.sha256
browser=$(command -v google-chrome || command -v chromium || command -v chromium-browser || true)
if (( browser_mode )); then echo "Browser: ${browser:-Chrome or Chromium required}"; fi
echo "Account groups: $(id -nG)"
packages=(adb android-sdk-platform-tools-common xdotool python3-pil python3-tk x11-xserver-utils)
if (( browser_mode )); then packages+=(xvfb openbox python3-qrcode xauth); fi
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
if [[ $browser_mode == 1 && -z $browser ]]; then
    echo 'Install Chrome or Chromium first. No browser or snap is installed automatically.'
    exit 1
fi
(( !check )) || exit 0
if (( ${#missing[@]} )); then
    sudo apt-get install --no-install-recommends "${missing[@]}"
fi
python3 -c 'import tkinter; from PIL import ImageGrab, features; assert features.check_feature("xcb"), "Pillow needs XCB support"'
if ! id -nG | grep -qw plugdev; then
    echo 'If adb reports insufficient permissions, check plugdev membership and USB device rules.'
fi
echo 'Ready. In the X session run ./share.sh --show-locked or ./share.sh --select --show-locked'
echo 'To check battery state use ./power.py status'
