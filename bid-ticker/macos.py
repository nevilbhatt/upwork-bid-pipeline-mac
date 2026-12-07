"""
macOS integration for Bid Ticker (stdlib only).

  - Start at login   -> a LaunchAgent in ~/Library/LaunchAgents
  - Launcher         -> a small .app in ~/Applications (plus a Desktop alias when allowed)
  - Notifications    -> Notification Center via osascript
  - Control center   -> a Chrome/Edge/Brave app window, or the default browser

Used by engine.py and setup.py. Nothing here runs on Windows.
"""
import os, plistlib, re, shlex, shutil, subprocess, sys

IS_MAC = sys.platform == "darwin"


def _slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "app"


def _safe(name):
    return re.sub(r'[/:\\]+', "-", name).strip() or "Bid Ticker"


def label(name):
    return "com.bidticker." + _slug(name)


def agent_path(name):
    return os.path.expanduser(f"~/Library/LaunchAgents/{label(name)}.plist")


def app_path(name):
    return os.path.expanduser(f"~/Applications/{_safe(name)}.app")


def desktop_link(name):
    return os.path.expanduser(f"~/Desktop/{_safe(name)}.app")


# ---------- start at login ----------
def autostart_enabled(name):
    return os.path.exists(agent_path(name))


def set_autostart(name, home, on, python=None):
    """Write or remove the LaunchAgent. It takes effect at the next login; the running engine is left alone."""
    path = agent_path(name)
    if not on:
        if os.path.exists(path):
            os.remove(path)
        return path
    data = os.path.join(home, "data")
    os.makedirs(data, exist_ok=True)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    log = os.path.join(data, "launchd.log")
    plist = {
        "Label": label(name),
        "ProgramArguments": [python or sys.executable, os.path.join(home, "engine.py")],
        "WorkingDirectory": home,
        "RunAtLoad": True,
        "ProcessType": "Background",
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }
    with open(path, "wb") as f:
        plistlib.dump(plist, f)
    return path


# ---------- launcher app ----------
def make_app(name, home, python=None):
    """Create ~/Applications/<name>.app, a tiny bundle that starts the engine (if needed) and opens the window."""
    app = app_path(name)
    macos_dir = os.path.join(app, "Contents", "MacOS")
    res_dir = os.path.join(app, "Contents", "Resources")
    os.makedirs(macos_dir, exist_ok=True)
    os.makedirs(res_dir, exist_ok=True)
    info = {
        "CFBundleName": name,
        "CFBundleDisplayName": name,
        "CFBundleIdentifier": label(name) + ".launcher",
        "CFBundleExecutable": "launcher",
        "CFBundleIconFile": "icon",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.1.0",
        "CFBundleVersion": "1.1.0",
        "LSUIElement": True,
    }
    with open(os.path.join(app, "Contents", "Info.plist"), "wb") as f:
        plistlib.dump(info, f)
    launcher = os.path.join(macos_dir, "launcher")
    with open(launcher, "w", encoding="utf-8") as f:
        f.write("#!/bin/bash\n"
                f"cd {shlex.quote(home)} || exit 1\n"
                f"nohup {shlex.quote(python or sys.executable)} {shlex.quote(os.path.join(home, 'engine.py'))} --open >/dev/null 2>&1 &\n")
    os.chmod(launcher, 0o755)
    icns = os.path.join(home, "assets", "icon.icns")
    if os.path.exists(icns):
        shutil.copy(icns, os.path.join(res_dir, "icon.icns"))
    os.utime(app, None)                      # nudge Finder to refresh the icon
    made = [app]
    link = desktop_link(name)                # best effort: macOS may deny Desktop access to the terminal
    try:
        if os.path.islink(link):
            os.remove(link)
        if not os.path.exists(link):
            os.symlink(app, link)
            made.append(link)
    except OSError:
        pass
    return made


def remove_app(name):
    gone = []
    link = desktop_link(name)
    try:
        if os.path.islink(link):
            os.remove(link); gone.append(link)
    except OSError:
        pass
    app = app_path(name)
    if os.path.isdir(app):
        shutil.rmtree(app, ignore_errors=True); gone.append(app)
    return gone


# ---------- notifications ----------
def notify(title, body):
    script = ["-e", "on run argv", "-e", "display notification (item 2 of argv) with title (item 1 of argv)", "-e", "end run"]
    subprocess.Popen(["/usr/bin/osascript", *script, title[:120], body[:200]],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---------- control-center window ----------
BROWSERS = (
    "Google Chrome.app/Contents/MacOS/Google Chrome",
    "Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "Brave Browser.app/Contents/MacOS/Brave Browser",
    "Chromium.app/Contents/MacOS/Chromium",
)


def open_window(url, profile_dir):
    """Open the UI as a standalone app window when a Chromium browser is installed. Returns False if none is."""
    for root in ("/Applications", os.path.expanduser("~/Applications")):
        for rel in BROWSERS:
            exe = os.path.join(root, rel)
            if os.path.exists(exe):
                subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={profile_dir}", "--window-size=1240,900",
                                  "--no-first-run", "--no-default-browser-check"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                return True
    return False
