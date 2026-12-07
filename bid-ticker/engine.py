"""
Bid Ticker engine - watches the newest row of a Google Sheet tab and ticks an
"Approved" checkbox on fresh rows, one at a time, with a random rest between ticks.

Runs only while this computer is on. Python 3.9+ stdlib only.
Serves the control-center UI on http://127.0.0.1:<port>/.

All per-sheet configuration lives in config.json (created by `python setup.py init`).
"""
import json, os, random, subprocess, sys, threading, time, traceback, urllib.parse, urllib.request, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.1.0"
HOME = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HOME, "data")
os.makedirs(DATA, exist_ok=True)
STATE_F = os.path.join(DATA, "state.json")
LOG_F = os.path.join(DATA, "activity.jsonl")
CONFIG_F = os.path.join(HOME, "config.json")
IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
if IS_MAC:
    import macos


def _read(path, default=""):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return default


def load_config():
    cfg = {}
    try:
        with open(CONFIG_F, encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception:
        pass
    # legacy fallback (url.txt / key.txt next to engine.py)
    cfg.setdefault("bridge_url", _read(os.path.join(HOME, "url.txt")))
    cfg.setdefault("key", _read(os.path.join(HOME, "key.txt")))
    cfg.setdefault("name", "Bid Ticker")
    cfg.setdefault("port", 47821)
    cfg.setdefault("sheet_url", "")
    cfg.setdefault("link_label", "Open job")
    cfg.setdefault("settings", {})
    return cfg


CFG = load_config()
BRIDGE_URL, BRIDGE_KEY, PORT = CFG["bridge_url"], CFG["key"], int(CFG["port"])
APP_NAME = CFG["name"]
SHEET_URL = CFG["sheet_url"]
STARTUP_LNK = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup", f"{APP_NAME}.lnk")
PYTHONW = os.path.join(os.path.dirname(sys.executable), "pythonw.exe") if IS_WIN else sys.executable

DEFAULT_SETTINGS = {
    "cooldown_min": 30,        # minutes
    "cooldown_max": 60,        # minutes
    "fresh_minutes": 5.0,      # act only if the row's timestamp is younger than this
    "poll_seconds": 15,        # while watching
    "cooldown_poll_seconds": 30,
    "required_status": "Ready for review",   # blank = any status
    "dry_run": False,
    "notify": True,
}
for _k, _v in CFG["settings"].items():          # config.json can override defaults
    if _k in DEFAULT_SETTINGS:
        DEFAULT_SETTINGS[_k] = type(DEFAULT_SETTINGS[_k])(_v)


def now_ms():
    return int(time.time() * 1000)


def fmt_dur(ms):
    s = max(0, int(ms // 1000))
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"


class Engine:
    def __init__(self):
        self.lock = threading.RLock()
        self.wake = threading.Event()
        st = {}
        try:
            with open(STATE_F, encoding="utf-8") as f:
                st = json.load(f)
        except Exception:
            pass
        self.settings = {**DEFAULT_SETTINGS, **st.get("settings", {})}
        self.paused = st.get("paused", False)
        self.cooldown_until = st.get("cooldown_until", 0)
        self.cooldown_total = st.get("cooldown_total", 0)
        self.handled = st.get("handled", [])          # row ids already decided (ticked / skipped)
        self.our_ticks = st.get("our_ticks", [])
        self.last_tick = st.get("last_tick")           # {id,title,at,row,by}
        self.prev_approved = {}                        # id -> bool (from last poll)
        self.rows = []
        self.meta = {}
        self.server_now = None
        self.phase = "starting"
        self.decision = "Starting up..."
        self.last_poll_ok = None
        self.last_poll_ms = None
        self.last_error = None
        self.consecutive_errors = 0
        self.started_at = now_ms()
        self.force_tick = False
        self.quit = False
        self.log("info", f"Engine v{VERSION} started")
        if self.cooldown_until > now_ms():
            self.log("info", f"Resuming rest period - {fmt_dur(self.cooldown_until - now_ms())} left")

    # ---------- persistence ----------
    def save(self):
        with self.lock:
            st = {
                "settings": self.settings, "paused": self.paused,
                "cooldown_until": self.cooldown_until, "cooldown_total": self.cooldown_total,
                "handled": self.handled[-300:], "our_ticks": self.our_ticks[-300:],
                "last_tick": self.last_tick,
            }
        tmp = STATE_F + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f, indent=1)
        os.replace(tmp, STATE_F)

    def log(self, kind, msg, **extra):
        ev = {"t": now_ms(), "kind": kind, "msg": msg, **extra}
        with open(LOG_F, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        return ev

    def recent_log(self, n=200):
        try:
            with open(LOG_F, encoding="utf-8") as f:
                lines = f.readlines()[-n:]
            return [json.loads(l) for l in lines if l.strip()][::-1]
        except Exception:
            return []

    def stats(self):
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000
        c = {"tick": 0, "manual": 0, "stale": 0}
        for ev in self.recent_log(2000):
            if ev["t"] >= today and ev["kind"] in c:
                c[ev["kind"]] += 1
        return {"ticks_today": c["tick"], "manual_today": c["manual"], "stale_today": c["stale"]}

    # ---------- bridge ----------
    def call(self, **params):
        q = urllib.parse.urlencode({"key": BRIDGE_KEY, **params})
        req = urllib.request.Request(f"{BRIDGE_URL}?{q}", headers={"User-Agent": "BidTicker/" + VERSION})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=45) as r:
            raw = r.read().decode("utf-8")
        self.last_poll_ms = int((time.time() - t0) * 1000)
        try:
            return json.loads(raw)
        except ValueError:
            raise RuntimeError("bridge returned a web page instead of JSON - check the deployment access is 'Anyone' and the script is authorized")

    # ---------- notifications ----------
    def notify(self, title, body):
        if not self.settings.get("notify"):
            return
        if IS_MAC:
            try:
                macos.notify(title, body)
            except Exception:
                pass
            return
        if not IS_WIN:
            return
        t = title.replace("'", "''")
        b = body.replace("'", "''")[:200]
        ps = (
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null;"
            "$x=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
            f"$n=$x.GetElementsByTagName('text');$n.Item(0).AppendChild($x.CreateTextNode('{t}'))>$null;$n.Item(1).AppendChild($x.CreateTextNode('{b}'))>$null;"
            "$id='{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
            "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show([Windows.UI.Notifications.ToastNotification]::new($x))"
        )
        try:
            subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps], creationflags=0x08000000)
        except Exception:
            pass

    # ---------- core ----------
    def start_cooldown(self, reason):
        mins = random.uniform(float(self.settings["cooldown_min"]), float(self.settings["cooldown_max"]))
        self.cooldown_total = int(mins * 60000)
        self.cooldown_until = now_ms() + self.cooldown_total
        self.log("cooldown", f"Resting {mins:.1f} min ({reason})", minutes=round(mins, 1))

    def mark_handled(self, jid):
        if jid and jid not in self.handled:
            self.handled.append(jid)

    def do_tick(self, r, forced=False):
        if self.settings["dry_run"] and not forced:
            self.log("dry", f"[DRY RUN] Would approve row {r['row']}: {r['title'][:80]}", id=r["id"], title=r["title"], url=r.get("url"))
            self.mark_handled(r["id"])
            self.start_cooldown("dry run")
            return True
        params = {"action": "tick", "id": r["id"], "requireNewest": "1"}
        if not forced and self.settings.get("required_status"):
            params["requireStatus"] = self.settings["required_status"]
        res = self.call(**params)
        if res.get("ok"):
            self.our_ticks.append(r["id"])
            self.mark_handled(r["id"])
            self.last_tick = {"id": r["id"], "title": r["title"], "at": now_ms(), "row": res.get("row"),
                              "by": "force" if forced else "auto", "url": r.get("url")}
            self.prev_approved[r["id"]] = True
            age = (self.server_now - r["postedAt"]) / 60000 if r.get("postedAt") and self.server_now else None
            self.log("tick", f"Approved row {res.get('row')}: {r['title'][:80]}", id=r["id"], title=r["title"],
                     url=r.get("url"), age_min=round(age, 2) if age is not None else None,
                     verified=res.get("verified"), forced=forced)
            self.notify("Approved", r["title"])
            self.start_cooldown("after approval")
            return True
        err = res.get("error", "unknown")
        if err == "already ticked":
            self.mark_handled(r["id"])
            self.log("skip", f"Row already ticked by someone else: {r['title'][:80]}", id=r["id"])
        else:
            self.log("error", f"Approval refused: {err}", id=r["id"])
        return False

    def step(self):
        data = self.call(action="peek")
        if not data.get("ok"):
            raise RuntimeError(data.get("error", "bad response"))
        rows = data.get("rows", [])            # newest first
        snow = data.get("now") or now_ms()
        with self.lock:
            self.rows, self.server_now, self.meta = rows, snow, data.get("meta", {})
            self.last_poll_ok, self.last_error, self.consecutive_errors = now_ms(), None, 0

            # --- detect hand-made ticks (start a fresh rest period) ---
            for r in rows:
                was = self.prev_approved.get(r["id"])
                if was is False and r["approved"] and r["id"] not in self.our_ticks:
                    self.mark_handled(r["id"])
                    self.last_tick = {"id": r["id"], "title": r["title"], "at": now_ms(), "row": r["row"], "by": "hand", "url": r.get("url")}
                    self.log("manual", f"Hand tick detected on row {r['row']}: {r['title'][:80]}", id=r["id"], title=r["title"], url=r.get("url"))
                    self.notify("Hand tick detected", "Rest restarted - " + r["title"])
                    self.start_cooldown("hand tick")
            self.prev_approved = {r["id"]: r["approved"] for r in rows}

            top = rows[0] if rows and rows[0].get("id") else None

            if self.force_tick:
                self.force_tick = False
                if top and not top["approved"]:
                    self.log("info", "Force approve requested from control center")
                    self.do_tick(top, forced=True)
                else:
                    self.log("error", "Force approve ignored - newest row missing or already ticked")
                self.save()
                return

            if self.paused:
                self.phase, self.decision = "paused", "Paused - not approving anything"
                return
            if now_ms() < self.cooldown_until:
                self.phase = "cooldown"
                self.decision = f"Resting - next approval allowed in {fmt_dur(self.cooldown_until - now_ms())}"
                return
            if not top:
                self.phase, self.decision = "watching", "No rows yet - waiting for one"
                return

            age_ms = snow - top["postedAt"] if top.get("postedAt") else None
            limit_ms = float(self.settings["fresh_minutes"]) * 60000
            if top["id"] in self.handled:
                self.phase, self.decision = "watching", "Newest row already handled - waiting for a new one to land"
                return
            if top["approved"]:
                self.mark_handled(top["id"])
                self.log("skip", f"Newest row already ticked - skipping: {top['title'][:80]}", id=top["id"])
                self.phase, self.decision = "watching", "Newest row was already ticked - waiting for a new one"
                self.save()
                return
            if age_ms is None:
                self.phase, self.decision = "watching", "Newest row has no timestamp yet"
                return
            if age_ms > limit_ms:
                self.mark_handled(top["id"])
                self.log("stale", f"Newest row is {fmt_dur(age_ms)} old (> {self.settings['fresh_minutes']:g} min) - skipping, waiting for next",
                         id=top["id"], title=top["title"], age_min=round(age_ms / 60000, 2))
                self.phase, self.decision = "watching", "Newest row too old - waiting for a new one"
                self.save()
                return
            req = self.settings.get("required_status")
            if req and top["status"] != req:
                self.phase = "drafting"
                self.decision = f"Fresh row, status \"{top['status'] or 'blank'}\" - waiting for \"{req}\" ({fmt_dur(limit_ms - age_ms)} left in window)"
                return
            self.phase, self.decision = "ticking", "Fresh & ready - approving now"
            self.do_tick(top)
            self.save()

    def loop(self):
        while not self.quit:
            try:
                self.step()
            except Exception as e:
                with self.lock:
                    self.consecutive_errors += 1
                    self.last_error = str(e)[:300]
                    self.phase = "offline"
                    self.decision = f"Can't reach the sheet ({self.last_error[:80]}) - retrying"
                    if self.consecutive_errors in (1, 5, 20) or self.consecutive_errors % 100 == 0:
                        self.log("error", f"Read failed ({self.consecutive_errors}x): {self.last_error}")
            with self.lock:
                if self.phase == "offline":
                    wait = min(120, 10 * self.consecutive_errors)
                elif self.phase in ("cooldown", "paused"):
                    wait = max(5, int(self.settings["cooldown_poll_seconds"]))
                    if self.phase == "cooldown":
                        wait = min(wait, max(1, (self.cooldown_until - now_ms()) / 1000 + 0.5))
                else:
                    wait = max(5, int(self.settings["poll_seconds"]))
            self.wake.wait(wait)
            self.wake.clear()

    # ---------- api ----------
    def snapshot(self):
        with self.lock:
            phase, decision = self.phase, self.decision
            if self.paused:
                phase, decision = "paused", "Paused - not approving anything"
            elif phase == "paused":
                phase, decision = "watching", "Resumed - checking the newest row..."
            elif phase == "watching" and self.cooldown_until > now_ms():
                phase = "cooldown"
            return {
                "version": VERSION, "name": APP_NAME, "link_label": CFG["link_label"],
                "phase": phase, "decision": decision, "paused": self.paused,
                "now": now_ms(), "server_now": self.server_now, "meta": self.meta,
                "cooldown_until": self.cooldown_until, "cooldown_total": self.cooldown_total,
                "rows": self.rows[:8], "handled": self.handled[-50:], "last_tick": self.last_tick,
                "settings": self.settings, "last_poll_ok": self.last_poll_ok, "last_poll_ms": self.last_poll_ms,
                "last_error": self.last_error, "started_at": self.started_at, "stats": self.stats(),
                "autostart": autostart_enabled(), "sheet_url": SHEET_URL,
                "platform": "mac" if IS_MAC else "win" if IS_WIN else "other",
                "bridge_ok": bool(BRIDGE_URL and BRIDGE_KEY),
            }

    def command(self, cmd, body):
        with self.lock:
            if cmd == "pause":
                self.paused = True; self.log("info", "Paused from control center")
            elif cmd == "resume":
                self.paused = False; self.log("info", "Resumed from control center")
            elif cmd == "skip_cooldown":
                self.cooldown_until = 0; self.log("info", "Rest skipped from control center")
            elif cmd == "extend":
                m = float(body.get("minutes", 10))
                self.cooldown_until = max(self.cooldown_until, now_ms()) + int(m * 60000)
                self.cooldown_total += int(m * 60000)
                self.log("info", f"Rest extended by {m:g} min")
            elif cmd == "force_tick":
                self.force_tick = True
            elif cmd == "check_now":
                pass
            elif cmd == "reset_handled":
                self.handled = []; self.log("info", "Handled-rows memory cleared")
            elif cmd == "settings":
                s = dict(self.settings)
                for k, v in body.items():
                    if k in DEFAULT_SETTINGS:
                        s[k] = type(DEFAULT_SETTINGS[k])(v) if not isinstance(DEFAULT_SETTINGS[k], bool) else bool(v)
                if s["cooldown_min"] > s["cooldown_max"]:
                    s["cooldown_min"], s["cooldown_max"] = s["cooldown_max"], s["cooldown_min"]
                self.settings = s
                self.log("info", "Settings updated: " + ", ".join(f"{k}={v}" for k, v in body.items()))
            elif cmd == "autostart":
                if not (IS_WIN or IS_MAC):
                    return {"ok": False, "error": "Start at login is only available on Windows and macOS"}
                set_autostart(bool(body.get("on")))
                self.log("info", "Start at login " + ("enabled" if body.get("on") else "disabled"))
            elif cmd == "quit":
                self.log("info", "Engine stopped from control center")
                self.quit = True
            else:
                return {"ok": False, "error": "unknown command"}
        self.save()
        self.wake.set()
        return {"ok": True}


def make_shortcut(path, args):
    script = os.path.join(HOME, "engine.py")
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{path}');"
          f"$s.TargetPath='{PYTHONW}';$s.Arguments='\"{script}\" {args}'.Trim();$s.WorkingDirectory='{HOME}';"
          f"$s.IconLocation='{os.path.join(HOME, 'assets', 'icon.ico')}';$s.Description='{APP_NAME} control center';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=0x08000000, check=True)


def autostart_enabled():
    if IS_MAC:
        return macos.autostart_enabled(APP_NAME)
    return IS_WIN and os.path.exists(STARTUP_LNK)


def set_autostart(on):
    if IS_MAC:
        macos.set_autostart(APP_NAME, HOME, on)
        return
    if on:
        make_shortcut(STARTUP_LNK, "")
    elif os.path.exists(STARTUP_LNK):
        os.remove(STARTUP_LNK)


ENGINE = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path
        if p == "/api/state":
            return self._send(200, ENGINE.snapshot())
        if p == "/api/log":
            return self._send(200, ENGINE.recent_log(1000))
        if p in ("/", "/index.html"):
            with open(os.path.join(HOME, "ui", "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if p.startswith("/assets/"):
            fp = os.path.join(HOME, "assets", os.path.basename(p))
            if os.path.exists(fp):
                ct = "image/x-icon" if fp.endswith(".ico") else "image/svg+xml" if fp.endswith(".svg") else "application/octet-stream"
                with open(fp, "rb") as f:
                    return self._send(200, f.read(), ct)
        self._send(404, {"error": "not found"})

    def do_POST(self):
        # Only accept same-origin calls from the local UI (blocks other websites).
        origin = self.headers.get("Origin", "")
        if origin and origin not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return self._send(403, {"error": "forbidden"})
        p = urllib.parse.urlparse(self.path).path
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        if p.startswith("/api/cmd/"):
            return self._send(200, ENGINE.command(p.rsplit("/", 1)[1], body))
        self._send(404, {"error": "not found"})


def open_window():
    url = f"http://127.0.0.1:{PORT}/"
    if IS_WIN:
        prof = os.path.join(DATA, "window-profile")
        for exe in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")):
            if os.path.exists(exe):
                subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={prof}", "--window-size=1240,900",
                                  "--no-first-run", "--no-default-browser-check"])
                return
    if IS_MAC and macos.open_window(url, os.path.join(DATA, "window-profile")):
        return
    webbrowser.open(url)


def already_running():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/state", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    global ENGINE
    want_window = "--open" in sys.argv
    if already_running():
        if want_window:
            open_window()
        return
    if not (BRIDGE_URL and BRIDGE_KEY):
        print("config.json is missing bridge_url/key - run `python setup.py init` and `python setup.py connect` first.")
    ENGINE = Engine()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if want_window:
        open_window()
    try:
        ENGINE.loop()
    except KeyboardInterrupt:
        pass
    finally:
        ENGINE.save()
        srv.shutdown()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        with open(os.path.join(DATA, "crash.log"), "a", encoding="utf-8") as f:
            f.write(datetime.now().isoformat() + "\n" + traceback.format_exc() + "\n")
        raise
