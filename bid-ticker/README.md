# Bid Ticker

A small Windows app that watches a Google Sheet and **auto-ticks an "Approved" checkbox on
the newest row**, but only when the row is fresh, and only one row per random 30–60 minutes.
It ships with a dark control-center window to watch and steer it.

![Control center](docs/screenshot.png)

## What it does

```
new row lands ──► fresh (< 5 min) and status = "Ready for review"? ──► tick ✓ ──► rest 30–60 min (random)
                        │ no: too old ──► skip it, wait for the next new row
                        │ no: not ready yet ──► keep watching, tick the moment it's ready (if still fresh)
```

- **Only the newest row is approved**, one at a time, and each row is decided only once.
- **Freshness** is measured from a real timestamp column, not a formula's display text.
- **Ticks you make by hand count too**: they also start a rest.
- **It runs only while the laptop is on.** It starts silently when you log in, and a rest in
  progress carries over a reboot.
- **Every write is re-checked inside Google**, under a lock, before the box is ticked.

## Control center

- A status pill with **Pause / Resume**, and a countdown ring that shows either the rest time left or the time left in the freshness window.
- A **Watch → Fresh → Approve → Rest** stepper.
- A newest-row card with a freshness bar and links to the item and the sheet.
- A **Today** panel with counts, plus a 24-hour timeline of every approval, hand tick and skip.
- The **Pipeline** table: the newest rows with live ages, statuses and checkbox state.
- A filterable **Activity** feed.
- Actions: **Skip rest**, **+10 min**, **Check now**.
- Settings for the rest range, the freshness limit, the required status, how often it checks the
  sheet, dry run, Windows notifications and Start with Windows. Advanced: force-approve, forget
  handled rows.

## Architecture

```
┌──────────── laptop ────────────┐          ┌──────── Google ────────┐
│ engine.py  (stdlib Python)     │  HTTPS   │ Apps Script web app    │
│  ├ rule loop (polls every 15s) │ ───────► │  (build/Code.gs)       │──► the sheet
│  └ 127.0.0.1:<port>  ◄── UI    │  + key   │  peek / tick / headers │
└────────────────────────────────┘          └────────────────────────┘
```

- **No Google Cloud project and no OAuth client.** The bridge runs as the sheet owner's account,
  and only answers requests that carry a random secret key.
- The local UI only accepts commands from itself, so requests from other websites are rejected.

## Setup

Follow **[CLAUDE.md](CLAUDE.md)**. It's written so a Claude Code session can do the whole setup
for a brand-new sheet and Google account. The short version:

```bash
python setup.py init --sheet-url "<sheet URL with #gid=...>" --col id="<ID header>" ...
#   deploy build/Code.gs as an Apps Script web app (Execute as: Me, Access: Anyone) -> /exec URL
python setup.py connect --bridge-url "https://script.google.com/macros/s/<ID>/exec"
python setup.py test
python setup.py install --dry-run      # then turn dry run off in Settings to go live
```

## Repo layout

| Path | Purpose |
|---|---|
| `engine.py` | rule engine + local web server for the UI |
| `ui/index.html` | control center (single file, no build step) |
| `apps-script/Code.gs.template` | Google-side bridge; rendered per sheet by `setup.py init` |
| `apps-script/appsscript.json` | manifest: Sheets-only scope, web app settings |
| `setup.py` | `init / headers / connect / test / install / status / stop / uninstall` |
| `tests/test_logic.py` | 19 offline engine scenarios |
| `tests/test_bridge.js` | 17 offline bridge checks against a mocked spreadsheet (Node) |
| `tests/fake_bridge.js` | local stand-in for the Google web app, for end-to-end tests |
| `tools/make_icon.py` | generates `assets/icon.ico` / `icon.svg` |

Created per install and git-ignored: `config.json` (contains the secret key), `build/`, `data/`
and `assets/`.

## Requirements

- Windows 10/11 or macOS. Linux runs the engine and UI via `python3 engine.py --open`, without
  shortcuts, start at login or notifications.
- Python 3.9+. No pip packages. Windows: a python.org install, so `pythonw.exe` exists.
  macOS: Apple's Command Line Tools Python (`/usr/bin/python3`), python.org or Homebrew.
- A Google account that can edit the sheet.

## macOS

The Google side (Apps Script bridge) is identical. On the Mac, `macos.py` replaces the Windows
pieces:

| Windows | macOS |
|---|---|
| Startup-folder shortcut | LaunchAgent `~/Library/LaunchAgents/com.bidticker.<name>.plist` |
| Desktop / Start Menu shortcut | `~/Applications/<name>.app` (plus a Desktop alias when macOS allows it) |
| Toast notifications | Notification Center (via `osascript`) |
| Edge/Chrome app window | Chrome/Edge/Brave app window, else the default browser |

Keep the folder outside Desktop, Documents and Downloads, because macOS blocks background
processes from reading those. After `init` and `connect`, double-click `install-mac.command`
(or run `bash install-mac.command`). It runs the offline tests, checks the bridge, installs the
launcher and login item, and starts the engine in dry run. The same `python3 setup.py
status / stop / install / uninstall` commands apply.
