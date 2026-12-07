"""
Bid Ticker setup CLI (Python 3.9+, stdlib only).

  python setup.py init     --sheet-url URL [options]   # write config.json + render build/Code.gs
  python setup.py headers                              # show the tab's headers + sample rows (after deploy)
  python setup.py connect  --bridge-url URL            # save + verify the deployed web app
  python setup.py test                                 # offline logic tests (never touches a sheet)
  python setup.py install  [--dry-run] [--no-autostart] [--no-start]
  python setup.py status
  python setup.py stop
  python setup.py uninstall

Every command is non-interactive so an agent can drive it.
"""
import argparse, json, os, re, secrets, shutil, subprocess, sys, time, urllib.parse, urllib.request

HOME = os.path.dirname(os.path.abspath(__file__))
CONFIG_F = os.path.join(HOME, "config.json")
BUILD = os.path.join(HOME, "build")
IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
if IS_MAC:
    import macos

DEFAULT_COLUMNS = {
    "id": "Ciphertext",          # unique per row (required)
    "postedAt": "Posted At",     # real date/time the item was created (required)
    "status": "Status",          # required (can be any column; set required_status "" to ignore)
    "approved": "Approved",      # the checkbox to tick (required)
    "title": "Title",            # optional display fields
    "score": "Score",
    "feed": "Feed",
    "bid": "Bid",
    "url": "Job URL",
}


def die(msg, code=1):
    print("ERROR: " + msg)
    sys.exit(code)


def load():
    if not os.path.exists(CONFIG_F):
        die("config.json not found - run `python setup.py init --sheet-url <URL>` first")
    with open(CONFIG_F, encoding="utf-8") as f:
        return json.load(f)


def save(cfg):
    tmp = CONFIG_F + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CONFIG_F)


def parse_sheet_url(url):
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9_-]{20,})", url)
    if not m:
        die("could not find a spreadsheet ID in that URL (expected .../spreadsheets/d/<ID>/edit...)")
    g = re.search(r"[#?&]gid=(\d+)", url)
    return m.group(1), (int(g.group(1)) if g else None)


def render(cfg):
    with open(os.path.join(HOME, "apps-script", "Code.gs.template"), encoding="utf-8") as f:
        src = f.read()
    rep = {
        "{{SHEET_ID}}": cfg["sheet_id"],
        "{{TAB_GID}}": "null" if cfg.get("tab_gid") is None else str(int(cfg["tab_gid"])),
        "{{TAB_NAME}}": (cfg.get("tab_name") or "").replace("\\", "\\\\").replace("'", "\\'"),
        "{{KEY}}": cfg["key"],
        "{{HEADER_ROW}}": str(int(cfg.get("header_row", 1))),
        "{{NEWEST}}": cfg.get("newest", "top"),
        "{{PEEK_ROWS}}": str(int(cfg.get("peek_rows", 15))),
        "{{COLUMNS_JSON}}": json.dumps(cfg["columns"], ensure_ascii=False),
    }
    for k, v in rep.items():
        src = src.replace(k, v)
    left = re.findall(r"\{\{[A-Z_]+\}\}", src)
    if left:
        die("unrendered placeholders: " + ", ".join(left))
    os.makedirs(BUILD, exist_ok=True)
    with open(os.path.join(BUILD, "Code.gs"), "w", encoding="utf-8") as f:
        f.write(src)
    shutil.copy(os.path.join(HOME, "apps-script", "appsscript.json"), os.path.join(BUILD, "appsscript.json"))
    return os.path.join(BUILD, "Code.gs")


def bridge(cfg, **params):
    if not cfg.get("bridge_url"):
        die("no bridge_url yet - deploy build/Code.gs as a web app, then run `python setup.py connect --bridge-url <URL>`")
    q = urllib.parse.urlencode({"key": cfg["key"], **params})
    req = urllib.request.Request(cfg["bridge_url"] + "?" + q, headers={"User-Agent": "BidTicker-setup"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read().decode("utf-8", "replace")
    except Exception as e:
        die(f"could not reach the web app: {e}")
    try:
        return json.loads(raw)
    except ValueError:
        low = raw.lower()
        hint = ("Google returned a sign-in/permission page. The deployment's 'Who has access' must be 'Anyone', "
                "and the script must be authorized (run the `authorize` function once in the editor).")
        if "moved" in low or "accounts.google" in low or "signin" in low:
            die(hint)
        die("web app did not return JSON (first 300 chars):\n" + raw[:300] + "\n\n" + hint)


def cmd_init(a):
    old = {}
    if os.path.exists(CONFIG_F):
        with open(CONFIG_F, encoding="utf-8") as f:
            old = json.load(f)
    sid, gid = parse_sheet_url(a.sheet_url)
    cols = dict(old.get("columns") or DEFAULT_COLUMNS)
    for spec in a.col or []:
        if "=" not in spec:
            die(f"--col expects field=Header Text, got {spec!r}")
        k, v = spec.split("=", 1)
        if k not in DEFAULT_COLUMNS:
            die(f"unknown field {k!r}; valid: {', '.join(DEFAULT_COLUMNS)}")
        cols[k] = v.strip()
    cfg = {
        "name": a.name or old.get("name", "Bid Ticker"),
        "port": a.port or old.get("port", 47821),
        "sheet_url": a.sheet_url,
        "sheet_id": sid,
        "tab_gid": None if a.tab_name else (a.gid if a.gid is not None else gid),
        "tab_name": a.tab_name or "",
        "header_row": a.header_row or old.get("header_row", 1),
        "newest": a.newest or old.get("newest", "top"),
        "peek_rows": old.get("peek_rows", 15),
        "columns": cols,
        "link_label": a.link_label or old.get("link_label", "Open job"),
        "key": old.get("key") if (old.get("key") and not a.new_key and old.get("sheet_id") == sid) else secrets.token_urlsafe(24),
        "bridge_url": old.get("bridge_url", "") if old.get("sheet_id") == sid else "",
        "settings": old.get("settings", {}),
    }
    for k in ("cooldown_min", "cooldown_max", "fresh_minutes", "poll_seconds"):
        v = getattr(a, k)
        if v is not None:
            cfg["settings"][k] = v
    if a.required_status is not None:
        cfg["settings"]["required_status"] = a.required_status
    if cfg["tab_gid"] is None and not cfg["tab_name"]:
        print("NOTE: no gid in the URL and no --tab-name: the bridge will use the FIRST tab of the spreadsheet.")
    save(cfg)
    path = render(cfg)
    print(f"Wrote config.json (key kept private, never commit it)")
    print(f"Rendered {path}  ->  paste/push THIS file into the Apps Script project")
    print(f"  sheet_id={sid}  tab_gid={cfg['tab_gid']}  tab_name={cfg['tab_name']!r}  newest={cfg['newest']}  header_row={cfg['header_row']}")
    print(f"  columns={json.dumps(cols)}")
    if old.get("key") and cfg["key"] != old.get("key"):
        print("NOTE: a NEW key was generated - the deployed script must be updated with the new build/Code.gs")


def cmd_headers(a):
    cfg = load()
    d = bridge(cfg, action="headers")
    if not d.get("ok"):
        die(d.get("error", "headers failed"))
    print(f"Spreadsheet: {d['spreadsheet']}\nTab: {d['tab']}   (last row {d['lastRow']})")
    print("All tabs: " + ", ".join(f"{t['name']} (gid {t['gid']})" for t in d["tabs"]))
    print("\nHeaders (column letter: text):")
    for i, h in enumerate(d["headers"]):
        if h:
            n, s = i + 1, ""
            while n:
                n, r = divmod(n - 1, 26); s = chr(65 + r) + s
            print(f"  {s}: {h}")
    print("\nCurrent mapping:")
    for k, v in cfg["columns"].items():
        print(f"  {k:9s} -> {v!r}  {'OK' if v in d['headers'] else 'NOT FOUND'}")
    if d.get("sample"):
        print("\nFirst data rows (as displayed):")
        for row in d["sample"]:
            print("  " + " | ".join(str(x)[:25] for x in row[:14]))


def cmd_connect(a):
    cfg = load()
    url = a.bridge_url.strip()
    if not re.match(r"^https://script\.google\.com/macros/s/[^/]+/exec$", url) and not os.environ.get("BIDTICKER_ALLOW_ANY_URL"):
        die("bridge URL should look like https://script.google.com/macros/s/<DEPLOYMENT_ID>/exec  (use the /exec URL, not /dev)")
    cfg["bridge_url"] = url
    save(cfg)
    p = bridge(cfg, action="ping")
    if not p.get("ok"):
        die(f"ping failed: {p.get('error')}  (unauthorized = key in build/Code.gs differs from config.json; re-push build/Code.gs and create a new version)")
    print("ping OK")
    bad = bridge(dict(cfg, key="wrong-key"), action="ping")
    print("wrong key rejected" if bad.get("error") == "unauthorized" else f"WARNING: wrong key not rejected: {bad}")
    d = bridge(cfg, action="peek")
    if not d.get("ok"):
        die(f"peek failed: {d.get('error')}\nFix the column mapping with `python setup.py init --sheet-url ... --col field=Header`, re-push build/Code.gs, then connect again.")
    m = d["meta"]
    print(f"peek OK - '{m['spreadsheet']}' / tab '{m['tab']}', newest at {m['newest']}, approve column {m['approvedColumn']}")
    now = d["now"]
    for r in d["rows"][:6]:
        age = f"{(now - r['postedAt']) / 60000:7.1f} min" if r["postedAt"] else "   no time"
        print(f"  row {r['row']:>4}  {age}  approved={str(r['approved']):5s}  status={r['status'][:18]:18s}  {r['title'][:50]}")
    if d["rows"] and all(r["postedAt"] is None for r in d["rows"]):
        print("WARNING: no row has a readable timestamp - check the postedAt column holds real date/time values")
    print("\nConnected. Next: `python setup.py test` then `python setup.py install --dry-run`")


def cmd_test(a):
    r = subprocess.run([sys.executable, os.path.join(HOME, "tests", "test_logic.py")])
    sys.exit(r.returncode)


def pythonw():
    if not IS_WIN:
        return sys.executable
    pw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return pw if os.path.exists(pw) else sys.executable


def ps(script):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                          capture_output=True, text=True)


def shortcuts(cfg):
    name = cfg.get("name", "Bid Ticker")
    desk = ps("[Environment]::GetFolderPath('Desktop')").stdout.strip()
    progs = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs")
    return {
        "desktop": (os.path.join(desk, f"{name}.lnk"), "--open"),
        "startmenu": (os.path.join(progs, f"{name}.lnk"), "--open"),
        "startup": (os.path.join(progs, "Startup", f"{name}.lnk"), ""),
    }


def make_lnk(path, args, cfg):
    eng = os.path.join(HOME, "engine.py")
    s = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{path}');$s.TargetPath='{pythonw()}';"
         f"$s.Arguments='\"{eng}\" {args}'.Trim();$s.WorkingDirectory='{HOME}';"
         f"$s.IconLocation='{os.path.join(HOME, 'assets', 'icon.ico')}';$s.Description='{cfg.get('name')} control center';$s.Save()")
    r = ps(s)
    if r.returncode:
        die("shortcut failed: " + r.stderr)
    print("  created " + path)


def state(cfg):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{cfg.get('port', 47821)}/api/state", timeout=3) as r:
            return json.loads(r.read())
    except Exception:
        return None


def cmd_install(a):
    cfg = load()
    if not cfg.get("bridge_url"):
        die("run `python setup.py connect --bridge-url <URL>` first")
    subprocess.run([sys.executable, os.path.join(HOME, "tools", "make_icon.py")], check=True)
    if a.dry_run:
        st_f = os.path.join(HOME, "data", "state.json")
        os.makedirs(os.path.dirname(st_f), exist_ok=True)
        st = {}
        if os.path.exists(st_f):
            with open(st_f, encoding="utf-8") as f:
                st = json.load(f)
        st.setdefault("settings", {})["dry_run"] = True
        with open(st_f, "w", encoding="utf-8") as f:
            json.dump(st, f, indent=1)
        print("Dry run ON - it will log what it would approve and never touch the sheet. Turn it off in Settings.")
    if IS_WIN:
        sc = shortcuts(cfg)
        make_lnk(*sc["desktop"], cfg)
        make_lnk(*sc["startmenu"], cfg)
        if not a.no_autostart:
            make_lnk(*sc["startup"], cfg)
    elif IS_MAC:
        name = cfg.get("name", "Bid Ticker")
        for p in macos.make_app(name, HOME):
            print("  created " + p)
        if not a.no_autostart:
            print("  created " + macos.set_autostart(name, HOME, True) + "  (start at login)")
    else:
        print("No shortcuts/autostart on this OS. Start with:  python3 engine.py --open")
    if a.no_start:
        return
    if state(cfg):
        print("Engine already running - restart it (`python setup.py stop`, then install again) to load new code/config.")
    else:
        flags = 0x00000008 | 0x00000200 if IS_WIN else 0   # DETACHED_PROCESS | NEW_PROCESS_GROUP
        if IS_WIN:
            subprocess.Popen([pythonw(), os.path.join(HOME, "engine.py"), "--open"], cwd=HOME, creationflags=flags, close_fds=True)
        else:                                   # detach so the engine outlives this terminal
            subprocess.Popen([pythonw(), os.path.join(HOME, "engine.py"), "--open"], cwd=HOME, close_fds=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        for _ in range(20):
            time.sleep(1)
            s = state(cfg)
            if s and s.get("last_poll_ok"):
                break
        s = state(cfg)
        if not s:
            die("engine did not start - see data/crash.log")
        print(f"Engine running on http://127.0.0.1:{cfg.get('port', 47821)}/  phase={s['phase']}  -> {s['decision']}")
        if s.get("last_error"):
            print("  last error: " + s["last_error"])


def cmd_status(a):
    cfg = load()
    s = state(cfg)
    if not s:
        print("Engine NOT running")
        return
    print(f"{s['name']} v{s['version']}  phase={s['phase']}  paused={s['paused']}  dry_run={s['settings']['dry_run']}")
    print(f"  {s['decision']}")
    print(f"  today: {s['stats']}   autostart={s['autostart']}   last_error={s['last_error']}")


def cmd_stop(a):
    cfg = load()
    if not state(cfg):
        print("Engine not running")
        return
    req = urllib.request.Request(f"http://127.0.0.1:{cfg.get('port', 47821)}/api/cmd/quit", data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=5).read()
    for _ in range(30):
        time.sleep(1)
        if not state(cfg):
            print("Engine stopped")
            return
    print("Engine still running after 30 s (it exits after its current wait) - check again shortly")


def cmd_uninstall(a):
    cfg = load()
    cmd_stop(a)
    if IS_WIN:
        for path, _ in shortcuts(cfg).values():
            if os.path.exists(path):
                os.remove(path); print("  removed " + path)
    elif IS_MAC:
        name = cfg.get("name", "Bid Ticker")
        if macos.autostart_enabled(name):
            print("  removed " + macos.set_autostart(name, HOME, False))
        for p in macos.remove_app(name):
            print("  removed " + p)
    print("Shortcuts removed. config.json and data/ were kept; delete the folder to remove everything.")


def main():
    p = argparse.ArgumentParser(description="Bid Ticker setup")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init", help="write config.json and render build/Code.gs")
    i.add_argument("--sheet-url", required=True)
    i.add_argument("--gid", type=int, help="tab gid (defaults to the #gid in the URL)")
    i.add_argument("--tab-name", help="select the tab by name instead of gid")
    i.add_argument("--header-row", type=int)
    i.add_argument("--newest", choices=["top", "bottom"])
    i.add_argument("--col", action="append", metavar="FIELD=Header", help="map a field to a header, repeatable")
    i.add_argument("--name", help="app/shortcut name (unique per instance)")
    i.add_argument("--port", type=int, help="local UI port (unique per instance)")
    i.add_argument("--link-label", help='label for the row link button, e.g. "Open on Upwork"')
    i.add_argument("--new-key", action="store_true", help="rotate the shared secret")
    i.add_argument("--cooldown-min", dest="cooldown_min", type=float)
    i.add_argument("--cooldown-max", dest="cooldown_max", type=float)
    i.add_argument("--fresh-minutes", dest="fresh_minutes", type=float)
    i.add_argument("--poll-seconds", dest="poll_seconds", type=float)
    i.add_argument("--required-status", dest="required_status", help='"" = any status')
    i.set_defaults(f=cmd_init)
    sub.add_parser("headers", help="list the tab's headers via the deployed bridge").set_defaults(f=cmd_headers)
    c = sub.add_parser("connect", help="save + verify the web app URL")
    c.add_argument("--bridge-url", required=True)
    c.set_defaults(f=cmd_connect)
    sub.add_parser("test", help="offline logic tests").set_defaults(f=cmd_test)
    n = sub.add_parser("install", help="shortcuts, autostart, start engine")
    n.add_argument("--dry-run", action="store_true")
    n.add_argument("--no-autostart", action="store_true")
    n.add_argument("--no-start", action="store_true")
    n.set_defaults(f=cmd_install)
    sub.add_parser("status").set_defaults(f=cmd_status)
    sub.add_parser("stop").set_defaults(f=cmd_stop)
    sub.add_parser("uninstall").set_defaults(f=cmd_uninstall)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
