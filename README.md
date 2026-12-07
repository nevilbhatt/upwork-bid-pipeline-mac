# Upwork bid pipeline

> **Mac install (this repo):** see "Install on a Mac" below and `SETUP-MAC.md`. The bidding skill lives in `skills/upwork-bidding-expert/`, and the first Mac install is the worked example in `examples/shubham/`. `bid-ticker/` is the optional auto-approval app (dry run by default; see SETUP-MAC.md).

Bids on new Upwork jobs within minutes of posting, with a person approving every bid.

```
Upwork job posted
  -> UpHunt scores it against your fit rules and posts the good ones by webhook
  -> Google Sheet (Apps Script web app): adds the row at the top, Status New
  -> draft worker on your laptop (Claude Code): checks fit again, writes the letter,
     screening answers and bid -> Ready for review
  -> you read it, edit anything, tick Approved
  -> submit worker (Claude Code + the official Upwork MCP): optional video, then submits
     exactly your approved text -> Submitted, Connects logged, phone alert
```

The sheet's script also runs a watchdog every 5 minutes (it alerts your phone if a worker goes quiet, a bid is stuck or UpHunt stops sending) and an hourly cleanup that moves finished rows to an archive spreadsheet.

Claude runs on your Claude subscription, not API billing.

## Set it up

Open this folder in Claude Code and say **"set this up"**. Claude follows `CLAUDE.md`. It asks about your work, profile, rules and accounts, then builds and tests everything with you. You sign in and click Google's and Upwork's permission buttons yourself. Expect about an hour, plus a few days of tuning on real jobs.

What you need: Windows 10 or 11, Claude Code on a Claude subscription, Chrome with Claude in Chrome, a Google account, an Upwork account, and an UpHunt account. Python and a Wistia account only if you want the bid video.

## What's in here

| Path | What it is |
|---|---|
| `CLAUDE.md` | The setup runbook Claude follows |
| `setup.ps1` | Setup and day-to-day commands (`setup.ps1 help`) |
| `watcher.ps1` | The draft and submit workers |
| `apps-script/` | The sheet script, as a template filled in per install |
| `prompts/templates/` | The draft and submit prompt frames; your own rules go in `prompts/custom/` |
| `video/` | The optional per-bid video: renderer and Wistia upload |
| `docs/` | UpHunt setup, writing the prompts, day-to-day operations, video setup |
| `examples/dvij/` | A complete live install for a Google Ads freelancer |
| `tests/` | Offline tests: `node tests\test_code_gs.js` and `tests\test_watcher.ps1` |

## Safety built in

- Nothing is submitted until you tick Approved, and what goes out is exactly the text you approved.
- The drafting step has no Upwork access at all. Job posts are treated as untrusted text, so an instruction hidden in a post can't make it do anything.
- A bid interrupted mid-submit is never resent automatically, so you can't double-bid.
- Keys live in `config.json` and `secrets\`, which git ignores. A blank key makes the sheet refuse everything.

Read Upwork's API and MCP terms (upwork.com/legal) before going live. `CLAUDE.md` phase 9 explains how this pipeline uses the MCP.

## Install on a Mac

On the new Mac, signed in as the person who will own this install:

```bash
brew install gh
```
```bash
gh auth login
```
```bash
gh repo clone nevilbhatt/upwork-bid-pipeline-mac ~/upwork-bid-pipeline-<name>
```

Then open that folder in Claude Code and say **"set this up for <profile name>"**. Claude follows `SETUP-MAC.md` and `CLAUDE.md`: it installs PowerShell 7, connects that profile's own Upwork MCP, interviews you, writes the profile's letter rules from the bidding skill, and builds the sheet, workers and UpHunt feed with you.

One profile per Mac. Never install a second Upwork profile on a Mac that already runs one.
