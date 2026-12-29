#!/usr/bin/env bash
# CI only, on an emulator shaped like a small budget phone: install, link, turn voice on (the
# speech model loads and the microphone opens), press HELP, see the alert arrive and be accepted,
# restart. The APK here points at mobile/smoke_server.py.
set -euo pipefail
apk=$1
mkdir -p smoke-out
python3 mobile/smoke_server.py > smoke-out/server.log 2>&1 &
server=$!
finish() {
  adb logcat -d > smoke-out/logcat.txt || true
  kill "$server" || true
}
trap finish EXIT

# wait until a text is on screen; `see TEXT` leaves the centre of that element in $at
see() {
  for _ in $(seq 1 30); do
    sleep 2
    adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || continue
    adb pull /sdcard/ui.xml smoke-out/ui.xml >/dev/null
    if at=$(python3 - "$1" <<'PY'
import re, sys, xml.etree.ElementTree as ET
for n in ET.parse("smoke-out/ui.xml").iter("node"):
    if sys.argv[1] in (n.get("text"), n.get("content-desc"), n.get("class")):
        x1, y1, x2, y2 = map(int, re.findall(r"\d+", n.get("bounds")))
        print((x1 + x2) // 2, (y1 + y2) // 2)
        break
else:
    sys.exit(1)
PY
    ); then return 0; fi
  done
  echo "not on screen: $1"
  adb exec-out screencap -p > smoke-out/failed.png
  return 1
}
tap() { see "$1"; adb shell input tap $at; }
shot() { adb exec-out screencap -p > "smoke-out/$1.png"; }

adb shell wm size 720x1612
adb shell wm density 320
adb install "$apk"
adb shell am start -W -n rw.mteas.home/.MainActivity

see 'Link this phone to a home'
shot 1-link
tap android.widget.EditText
adb shell input text dev_smoke_token
adb shell input keyevent 111 # close the keyboard
tap 'Link this phone'
see 'Smoke Home'
see 'HELP'
shot 2-home
tap 'This phone'
tap 'Turn on voice and claps'
tap 'While using the app' # Android's own microphone question
see 'Listening'
shot 2b-listening
tap 'Back'
see 'Listening'
see 'HELP'
adb shell input tap $at
sleep 3
shot 3-countdown
see 'Help is coming'
shot 4-accepted
grep -q 'DISPATCH activated danger dev_smoke_token' smoke-out/server.log

# the code and the alert survive the app being closed
adb shell am force-stop rw.mteas.home
adb shell am start -W -n rw.mteas.home/.MainActivity
see 'Smoke Home'
see 'Help is coming'
see 'Listening' # the choice is kept
shot 5-reopened

adb logcat -d > smoke-out/logcat.txt
if grep -q 'FATAL EXCEPTION' smoke-out/logcat.txt; then echo 'the app crashed'; exit 1; fi
if grep -q 'dev_smoke_token' smoke-out/logcat.txt; then
  # our own `input text` command may be logged by Android; the app itself must not write the code
  if grep 'dev_smoke_token' smoke-out/logcat.txt | grep -qE 'Capacitor|chromium'; then
    echo 'the app wrote the device code to the log'; exit 1
  fi
fi
