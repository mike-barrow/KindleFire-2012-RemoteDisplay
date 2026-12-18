#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
[[ $(adb -d shell getprop ro.product.model | tr -d '\r') == KFOT ]] || { echo 'KFOT not detected'; exit 1; }
{
    adb -d shell dumpsys package local.pebble.display | tr -d '\r' | grep -E 'versionName=|versionCode=' || true
    adb -d shell dumpsys window | tr -d '\r' | grep -Ei 'mCurrentFocus=|mFocusedApp=|mShowingLockscreen|mKeyguard|mTopFullscreenOpaqueWindowState|mHoldScreenWindow|mScreenOnFully|mShowWhenLocked|mHideLockScreen|mDismissKeyguard' | head -30 || true
    adb -d shell dumpsys window windows | tr -d '\r' | awk '/Window #[0-9]+ Window/{viewer=0} /local.pebble.display/{viewer=1} viewer && /mAttrs=|mHasSurface|mViewVisibility|mPolicyVisibility|mSystemUiVisibility/{print}' | head -10 || true
    adb -d shell dumpsys power | tr -d '\r' | grep -Ei 'mPowerState=|mScreenOn=|PebbleDisplay|mStayOn' | head -8 || true
    adb -d logcat -d -s PebbleDisplay | tr -d '\r' | grep 'PebbleDisplay' | grep -E 'screenOn=|refused|[Ee]xception|[Pp]ermission|[Dd]enial' | tail -16 || true
    adb -d shell input 2>&1 | head -12 || true
} | tee lock-check.txt
