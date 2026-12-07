# Installation Guide — upwork-bidding-expert Skill

A Claude Code skill that drafts winning Upwork proposals, client replies, Boosted Messages, and follow-ups. Built from months of tested patterns, real case studies, and Upwork Trust & Safety compliance rules.

---

## What's in this skill

```
upwork-bidding-expert/
├── SKILL.md         # Main skill entry — operating posture, output format, final checklist
├── PATTERNS.md      # 9 winning proposal patterns (diagnostic, credibility-dense, short-handwritten, etc.)
├── CASE_STUDIES.md  # Verified case study library (real brands, real numbers, vertical matching)
├── COMPLIANCE.md    # Upwork ToS firewall (no "call", no em-dashes, no WhatsApp, no external links)
├── SCALING.md       # Multi-profile and $100K MRR scaling playbook
└── INSTALL.md       # This file
```

---

## Install the skill (Claude Code)

### Option A — User-level install (available across all projects)

```bash
# Create the skills directory if it doesn't exist
mkdir -p ~/.claude/skills

# Copy the skill folder in
cp -R /path/to/upwork-bidding-expert ~/.claude/skills/

# Verify
ls ~/.claude/skills/upwork-bidding-expert/
```

### Option B — Project-level install (only this repo)

```bash
# From the project root
mkdir -p .claude/skills
cp -R /path/to/upwork-bidding-expert .claude/skills/
```

### After installation

Restart Claude Code (or start a new session). The skill is auto-discovered — you don't need to enable it manually.

Verify it loaded by asking Claude in any new session:
```
What skills do you have available?
```

You should see `upwork-bidding-expert` listed with its description.

---

## How to use it

The skill triggers automatically whenever you:
- Paste an Upwork job post
- Share a client message that needs a reply
- Ask to "draft a proposal" or "write a bid"
- Share pre-screening questions from a client
- Ask about Upwork profile descriptions or Boosted Messages
- Mention Upwork compliance, Trust & Safety, or account safety

### Example triggers that will activate the skill

- "New job post: [pasted brief]"
- "Draft me a proposal for this"
- "Client replied, how should I respond?"
- "Write me a Boosted Message with subject line"
- "Is this safe to send on Upwork?"
- "Update my Upwork profile description"
- "Pre-screening questions, need short answers"

### Manual invocation (if needed)

If the skill doesn't trigger automatically, invoke it:
```
Use the upwork-bidding-expert skill to draft a proposal for this: [paste brief]
```

---

## What the skill will output

For every proposal request, you'll get:

```
**JOB SNAPSHOT** (2-3 line read of what the client actually wants)

**BID DECISION: BID / BOOST / SKIP**
Reply probability: __/10
Competition heat: Low / Medium / High
Red flags: [list or "none"]

---

**FINAL PROPOSAL (ready to paste)**
[The actual proposal text]

---

**Compliance check** (verifies none of the banned items are present)

**Optional follow-up** (one message if client replies but stalls)

**Notes (internal)** (1-2 lines on what would shift if budget/vertical changed)
```

For client-question replies, Boosted Messages, or follow-ups, the output skips the snapshot and goes straight to the drafted text.

---

## Keeping the skill current

The case study library (`CASE_STUDIES.md`) is where new wins go. When you close a new client and have real numbers to cite in future bids:

1. Open `CASE_STUDIES.md`
2. Add a new entry under the matching vertical section:
   ```
   ### BrandName
   - URL: https://brand.com/
   - Vertical: [niche]
   - Numbers: [metric] | [metric] | [metric]
   - Strategy descriptor: [one line]
   - Best for briefs about: [list]
   ```
3. If you've picked up a new vertical, add a new section header
4. Also remove it from the "WHAT NEVIL HASN'T WORKED" list if applicable

The compliance firewall (`COMPLIANCE.md`) rules shouldn't change unless Upwork's policy updates — if they do (watch for Trust & Safety emails), update the HARD BANS list.

---

## Safety reminders built into the skill

- Nevil's account is on Trust & Safety thin ice (one more flag = permanent ban)
- NO browser automation on Upwork (no Claude in Chrome extension on Upwork tabs)
- ALL copy-paste goes into Upwork manually, in a regular browser
- The MCP for Upwork, if used, is READ-ONLY (never auto-submit)
- The skill will decline to generate off-platform contact, Google Forms, Loom links, etc.

---

## Questions or updates

If a proposal the skill generated loses, you can tell the next session:
```
This proposal lost. The pattern was [X]. The brief was [Y]. What should I change?
```

And ask Claude to iterate — then update `PATTERNS.md` with what you learned.

If a proposal the skill generated wins, tell Claude:
```
This one won. Here's the brief and here's the proposal. Add any new patterns to the library.
```

The skill improves as you feed it real wins and losses.
