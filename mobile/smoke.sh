#!/usr/bin/env bash
# CI only: install the APK on an emulator shaped like a small budget phone and see it open.
set -euo pipefail
apk=$1
mkdir -p smoke-out
adb shell wm size 720x1612
adb shell wm density 320
adb install "$apk"
adb shell am start -W -n rw.mteas.home/.MainActivity
for _ in $(seq 1 30); do
  sleep 3
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || continue
  adb pull /sdcard/ui.xml smoke-out/ui.xml >/dev/null
  grep -q 'Link this phone to a home' smoke-out/ui.xml && break
done
adb exec-out screencap -p > smoke-out/link.png
adb logcat -d > smoke-out/logcat.txt
grep -q 'Link this phone to a home' smoke-out/ui.xml || { echo 'the app did not show its first screen'; exit 1; }
if grep -q 'FATAL EXCEPTION' smoke-out/logcat.txt; then echo 'the app crashed'; exit 1; fi
