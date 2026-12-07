# CLAUDE.md — set up Bid Ticker for a new sheet and a new Google account

You are setting up **Bid Ticker** on the user's Windows laptop. It watches the newest row of
a Google Sheet tab and ticks an "Approved" checkbox on rows that are fresh enough, one at a
time, then rests a random 30–60 min. It has two halves:

| Part | Where it runs | What it is |
|---|---|---|
| **Bridge** | Google Apps Script web app, owned by the Google account that can edit the sheet | `apps-script/Code.gs.template`, rendered to `build/Code.gs` by `setup.py init` |
| **Engine + control center** | This laptop (Python, stdlib only) | `engine.py` + `ui/index.html`, installed by `setup.py install` |

The engine only runs while the laptop is on. The bridge does nothing on its own: it only
answers requests that carry the secret key from `config.json`.

**Every sheet and account is different. Never reuse a previous install's sheet ID, gid, key,
deployment URL or column names.** The steps below stay the same, but you have to look up
every value again.

---

## Hard rules

1. **Align with the user before you build.** Ask the questions in Step 1 as a numbered list in chat,
   and tell the user they can answer in any format. Don't use a timed form, because the user may
   need longer to answer. Keep asking until every answer is clear.
2. **Never type passwords, 2FA codes or payment details**, and never click Google's consent
   **Allow** button yourself. Ask the user to sign in and approve. You may open the pages
   and click everything else.
3. **Never test the tick on live data.** Use the offline tests, then `install --dry-run`.
   Only go live after the user says so.
4. **Never commit `config.json`, `build/`, `data/` or `.clasp.json`.** They contain the secret
   key and personal data, and `.gitignore` already excludes them.
5. **Use the right browser profile.** If the user has several Chrome profiles or Google accounts,
   check the account avatar on every Google page before acting on it.

---

## Step 1 — Ask the user (numbered, in chat)

1. **The sheet URL**, opened on the exact tab to watch. The URL includes `#gid=<number>`.
2. **Which Google account** will own the bridge? It must be able to **edit** the sheet.
   Also ask whether it's a Google Workspace (company) account, because admins sometimes block
   "Anyone" web apps (see Troubleshooting).
3. **Where do new rows appear?** Right under the header (**top**) or appended at the end (**bottom**)?
4. **Which columns hold:**
   - a **unique ID per row**
   - the **real creation timestamp**: a date/time value, *not* a "5 min ago" formula
   - the **status**
   - the **checkbox to tick**

   If the user isn't sure, deploy first and run `python setup.py headers`. It lists every
   header with its column letter and shows sample rows.
5. **Rules:**
   - the freshness limit (default 5 min)
   - the rest range (default 30–60 min)
   - the required status (default `Ready for review`; use `""` to accept any status)
   - whether ticking a box by hand should also start a rest (it always does)
6. **App name.** This becomes the shortcut and window title. If more than one instance will
   run on the same laptop, each needs a unique name **and** a unique port.
7. **Start with Windows?** (default: yes)
8. **The link button label** for each row (e.g. "Open on Upwork").

Then state your own decisions in one line each, for example: "I'll detect new rows by the ID
column and measure age from the timestamp column."

---

## Step 2 — Prerequisites on the laptop

- **Python 3.9+ from python.org**, with `pythonw.exe` next to `python.exe`. Don't use a
  sandbox or agent virtualenv's Python, because the shortcuts must keep working after your
  session ends. Find a real install with `py -0p`. Use that interpreter for every command below.
- **Node** is optional; it's only needed for `tests/test_bridge.js` and for `clasp`.
- Put the repo somewhere permanent, e.g. `%LOCALAPPDATA%\BidTicker-<name>`. The shortcuts
  point into this folder, so don't use a temp directory.

```bash
git clone <repo-url> "$LOCALAPPDATA/BidTicker-<name>"
cd "$LOCALAPPDATA/BidTicker-<name>"
```

## Step 3 — Render the bridge for THIS sheet

```bash
python setup.py init --sheet-url "<URL with #gid=...>" \
  --newest top \
  --col id="<ID header>" --col postedAt="<timestamp header>" \
  --col status="<status header>" --col approved="<checkbox header>" \
  --col title="<title header>" --col url="<link header>" \
  --name "Bid Ticker" --port 47821 --link-label "Open job" \
  --fresh-minutes 5 --cooldown-min 30 --cooldown-max 60 --required-status "Ready for review"
```

- The header names must match the sheet **exactly**. They are case-sensitive, and leading and trailing spaces are trimmed.
- Optional display fields are `title`, `score`, `feed`, `bid` and `url`. If one doesn't exist in this
  sheet, point it at a header that does, or give it a name that doesn't exist. Optional fields are
  ignored when missing, but **required** ones (`id`, `postedAt`, `status`, `approved`) cause an error.
- To pick the tab by name instead of gid, use `--tab-name "Sheet1"`. If the header isn't in row 1,
  use `--header-row N`.
- `init` creates a new random secret key and writes `config.json` and `build/Code.gs`.
  Re-running `init` for the same sheet keeps the key, so a deployed script keeps working.
  `--new-key` changes the key, and then you must redeploy.

Verify the render offline (optional):

```bash
cp build/Code.gs build/_c.js && node --check build/_c.js && rm build/_c.js
node tests/test_bridge.js build/Code.gs      # 17 checks against a mocked sheet
```

## Step 4 — Deploy the bridge as a web app (pick A or B)

The account doing this **must be the one chosen in Step 1** and must have edit access to the sheet.

### A. Through the browser (always works)

1. Open <https://script.google.com/home/projects/create> while signed in as that account.
   Check the avatar.
2. Rename the project, e.g. "Bid Ticker Bridge – <name>".
3. Select everything in `Code.gs` and replace it with the full contents of **`build/Code.gs`**.
   The easiest way is to copy it to the clipboard
   (`powershell -Command "Get-Content -Raw build/Code.gs | Set-Clipboard"`), click into the editor,
   then press Ctrl+A and Ctrl+V. Save with Ctrl+S.
4. *(Recommended)* Project Settings → tick "Show appsscript.json manifest file in editor". Then
   replace `appsscript.json` with `build/appsscript.json`, which limits the permission to Sheets only.
5. Choose the `authorize` function in the toolbar and click **Run**. Google shows a permission dialog.
   **Hand over to the user**: they choose the account and, if they see "Google hasn't verified this app",
   click Advanced → Go to … → **Allow**. Afterwards the execution log should say
   `Authorized. Spreadsheet: "…", tab: "…"`. The tab name must be the right one.
6. Click **Deploy → New deployment**, then the gear icon → **Web app**:
   - Execute as: **Me (<account>)**
   - Who has access: **Anyone**

   Click **Deploy**, and authorize again if asked (the user clicks Allow).
7. Copy the **Web app URL**. It ends in **`/exec`**.

### B. With clasp (CLI)

```bash
# one-time: the user must turn ON "Google Apps Script API" at https://script.google.com/home/usersettings
npx @google/clasp login                 # opens a browser; the USER signs in as the chosen account
npx @google/clasp create --type standalone --title "Bid Ticker Bridge - <name>" --rootDir build
npx @google/clasp push -f               # uploads build/Code.gs + build/appsscript.json
npx @google/clasp open                  # then run `authorize` in the editor (step A5); the user clicks Allow
npx @google/clasp deploy -d "v1"        # prints a deployment ID
# Web app URL = https://script.google.com/macros/s/<DEPLOYMENT_ID>/exec
```

clasp v3 renamed some commands (`create-script`, `create-deployment`, `update-deployment`).
Check `npx @google/clasp --help` if a command isn't found. The manifest already sets
`executeAs: USER_DEPLOYING` and `access: ANYONE_ANONYMOUS`.

## Step 5 — Connect and verify

```bash
python setup.py connect --bridge-url "https://script.google.com/macros/s/<ID>/exec"
python setup.py headers       # confirms every mapped column shows OK
```

`connect` checks that ping works, that a wrong key is rejected, and that peek succeeds. It then
prints the newest rows with their **age in minutes**.

**Sanity-check those ages with the user.** For example, a row posted "3 min ago" should show
about 3.0. If the ages are hours off, or all show `no time`, the timestamp column is text rather
than a real date/time, or it's in the wrong timezone. Fix it in the sheet (Format → Number →
Date time) or point `postedAt` at a column that holds real dates.

If you change the mapping, re-run `init`, then update the deployment. Updating means:
paste/push the new `build/Code.gs`, then **Deploy → Manage deployments → edit (pencil) →
Version: New version → Deploy**. That keeps the same `/exec` URL. A "New deployment" gives you
a new URL, and then you must run `connect` again.

## Step 6 — Test, dry run, go live

```bash
python setup.py test                    # 19 offline engine scenarios, must say ALL PASS
python setup.py install --dry-run       # shortcuts + autostart + start; logs "would approve", never writes
python setup.py status
```

Open the control center from the Desktop shortcut, or go to `http://127.0.0.1:<port>/`. Check that:
- the header shows the right spreadsheet and tab
- the Pipeline table shows the newest rows with sensible live ages
- the ✓ column letter is the checkbox column

Leave it in dry run until a fresh row comes in, and confirm the Activity feed shows
`[DRY RUN] Would approve row …` for the row the user expects.

When the user says go live, turn off **Settings → Dry run** in the UI. The next fresh, ready row
gets ticked. Confirm two things: `Approved row N: …` appears in the Activity feed, **and** the box
is actually ticked in the sheet.

Options: `install --no-autostart` skips Start-with-Windows (you can toggle it later in Settings),
and `install --no-start` only creates the shortcuts.

## Day-2 operations

| Task | Command / action |
|---|---|
| Status | `python setup.py status` |
| Stop | `python setup.py stop`, or the **Stop engine** button |
| Load new code or config | `python setup.py stop`, then `python setup.py install` |
| Remove | `python setup.py uninstall`, then delete the folder (and optionally delete the Apps Script project) |
| Change the key | `init --new-key`, re-push `build/Code.gs` as a **new version**, then restart |
| Second sheet on the same laptop | Separate clone folder, with a different `--name` **and** `--port` |

State lives in `data/state.json`: settings, rest end time, handled row IDs. The log is
`data/activity.jsonl`, and crashes go to `data/crash.log`.

## How the rules work (so you can explain them)

- Each poll reads the newest `peek_rows` rows, newest first. Only the **newest** row can be approved.
- A row is decided **once** (approved, skipped as too old, or skipped as already ticked) and is
  remembered by its ID. It's never re-checked, even if it stays the newest row for hours.
- **Approve when:** not resting, not paused, the row isn't ticked, its age is under the
  freshness limit, and its status equals the required status. If it's fresh but the status
  isn't ready yet, the engine keeps polling and approves the moment the status flips, as long as
  that happens inside the window. Otherwise the row is skipped.
- After every approval, **and after any box ticked by hand**, the engine rests a random
  `cooldown_min`–`cooldown_max` minutes. A rest in progress carries over a restart.
- The bridge **re-checks** that the row is still the newest, not ticked, and has the right status,
  all under a script lock, before it writes.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `connect`: "Google returned a sign-in/permission page" | The deployment access isn't **Anyone**, or the script was never authorized. Redo A5–A6. |
| "Anyone" isn't offered in the deploy dialog | The Workspace admin restricts external sharing of web apps. Ask the admin to allow it, or deploy from a personal Google account that has edit access to the sheet. |
| `unauthorized` | The key in the deployed script ≠ the key in `config.json`. Re-push `build/Code.gs` as a **new version**. |
| `Missing column(s): …  Headers found: …` | Fix `--col` to match one of the listed headers exactly, then re-render and redeploy. |
| `Tab with gid N not found` | Wrong `#gid`. `python setup.py headers` lists every tab with its gid. |
| Ages are wrong or `no time` | The timestamp column is text, not a date. See Step 5. |
| Changes to the script have no effect | You saved but didn't deploy a **New version** on the existing deployment. |
| UI says "Engine not running" | Start it from the shortcut, or run `python setup.py install`. Check `data/crash.log`. |
| Port already in use | Another instance uses that port. Re-run `init --port <other>`, then stop and install again. |
| Occasional "read operation timed out" | Apps Script is sometimes slow. The engine backs off and retries on its own, so you can ignore one-off errors. |
