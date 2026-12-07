#!/bin/bash
# Bid Ticker for macOS: double-click this file (or run `bash install-mac.command`) to install and start it.
# Safe to run again: it restarts the engine with the current code and config.
cd "$(dirname "$0")" || exit 1

ok_python() { [ -x "$1" ] && "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; }

PY=""
if xcode-select -p >/dev/null 2>&1 && ok_python /usr/bin/python3; then PY=/usr/bin/python3; fi
if [ -z "$PY" ]; then
  for c in /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if ok_python "$c"; then PY="$c"; break; fi
  done
fi
if [ -z "$PY" ]; then
  echo "Python 3.9+ was not found on this Mac."
  echo "A macOS dialog will now offer to install Apple's Command Line Tools (they include Python)."
  echo "Click Install, wait for it to finish, then run this file again."
  xcode-select --install 2>/dev/null
  exit 1
fi
echo "Using $("$PY" --version) at $PY"

if [ ! -f config.json ]; then
  echo "config.json is missing. Run:  $PY setup.py init --sheet-url <URL> ...  then  $PY setup.py connect --bridge-url <URL>"
  exit 1
fi

echo; echo "== Offline logic tests =="
"$PY" setup.py test || { echo "Tests failed, nothing was installed."; exit 1; }

echo; echo "== Checking the Google bridge =="
"$PY" setup.py headers || { echo "The bridge check failed, nothing was installed."; exit 1; }

echo; echo "== Installing =="
"$PY" setup.py stop >/dev/null 2>&1
if [ -f data/state.json ]; then
  "$PY" setup.py install            # keep the current dry-run setting
else
  "$PY" setup.py install --dry-run  # first install always starts in dry run
fi
echo; "$PY" setup.py status
echo
echo "Done. Open it any time from ~/Applications (Spotlight: the app name)."
