# Writing the five prompt files

The drafter's prompt is built by `setup.ps1 prompts` from `prompts/templates/draft.md.template` plus five files you write for the owner in `prompts/custom/`. The same `fit-rules.md` also becomes UpHunt's scoring prompt, so the feed and the drafter always judge jobs the same way.

Write `{{OWNER_FIRST}}` wherever the owner's first name belongs. `{{OWNER_NAME}}` and `{{OWNER_HEADLINE}}` work too. The live example for every file is in `examples/dvij/custom/`.

## fit-rules.md

The most important file. It decides which jobs are worth a bid. Keep this shape:

1. **One opening paragraph**: "Score how well this Upwork job fits <who they are, where they're based, what hours they cover>. Score 0 to 10. Score the work itself. The description wins over the skill tags."
2. **STEP 1. STOPS.** "Check these first. If one applies, give the score shown and stop." One line per hard stop, each with its score (0 for "never", 1 for "not for us", 2 or 3 for "wrong kind of work"). Write each stop with its edges: what does count and what doesn't. For example: `"Preferred" is not a stop.` These edge lines are what stop the model from over-skipping.
3. **STEP 2. BANDS.** "If no stop applies, give the highest band that fits the job." One line per score from 10 down to 4, each describing real jobs in the owner's words.
4. **NEVER LOWER A SCORE FOR:** a list of things that must not count against a job (budget apart from the stops, client spend, a new client, number of proposals, a request for a video or a call, and so on). Without this list, models mark down good jobs for weak reasons.
5. **The threshold line**: "6 or more is a fit. 5 or less is not." It must agree with `fitThreshold` in config.json.

Test it with `setup.ps1 try-draft` on posts the owner would and wouldn't bid on, and adjust until every decision matches theirs.

## profile.md

The only facts a letter or screening answer may claim. Title, rate, certifications, years, results with exact numbers, services, and a standing offer if there is one. End with what's **not** true ("No named clients. No Upwork reviews yet. Never invent a case study."). The drafter must never claim anything that isn't here.

## letter-style.md

Rules for the body only. The code adds the greeting, the video line and the closing, so this file never covers those. Start with the length and shape ("exactly two paragraphs, 60 to 90 words in total"), then one bullet per rule: what paragraph 1 does, what paragraph 2 does, whether credentials appear, no links or contact details (Upwork forbids them), formatting and punctuation bans, banned phrases, and the spelling. Name any agency or company that must never be mentioned.

## bid-rules.md

How to pick the amount. Hourly: their range and how to land within the client's range. Fixed: whether to bid the budget. What to do when no budget is given. Make these standing rules so the bid never needs a note: the owner sees it in the Bid column anyway.

## letter-close.txt

The fixed text after the body, ending with the sign-off. Plain text, no placeholders needed. It's the same on every letter.

## After any change

```
.\setup.ps1 prompts
```

The workers read the prompts fresh for each job, so changes apply to the next job. If `fit-rules.md` changed, paste the new `prompts\uphunt-score.md` into UpHunt's Score tab.
