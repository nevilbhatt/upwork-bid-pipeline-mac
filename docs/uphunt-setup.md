# UpHunt setup

UpHunt watches Upwork, scores every matching job 0 to 10 against your fit rules, and posts the ones at or above your threshold to the bid sheet within seconds. The live example's exact settings are in `examples/dvij/uphunt-settings.md`.

UpHunt's screens change from time to time. If a step below doesn't match what's on screen, look for the closest equivalent and tell the owner what changed.

## 1. Agree the settings first

Before opening UpHunt, agree these with the owner:

| Setting | Comes from |
|---|---|
| Feed name | Anything clear, e.g. "Shopify: builds and fixes" |
| Include keywords | 40 to 70 words and short phrases a matching job would contain. Build them from the services, platforms and tools in the interview. Avoid short tokens that match inside other words (the live example dropped "sem" and "capi" because they matched "disbursements" and "capital") |
| Excluded client countries | The country STOP in fit-rules.md |
| Min fixed price | The fixed-budget STOP |
| Min hourly rate | Leave empty when the low-rate rule has exceptions (the sheet script and the drafter handle those) |
| Talent location | "Hide US only" (or the owner's own equivalent) if location-restricted jobs exclude them |
| Payment verified only | On, if that's one of their STOPs |
| Scoring prompt | `prompts\uphunt-score.md`, word for word |
| Alert from score | The `fitThreshold` in config.json (default 6) |
| Write and Send steps | Not used. Auto-apply stays **off** |

## 2. Create the feed

1. The owner signs in at uphunt.io (or creates an account). In the left sidebar under **FEEDS**, click **+ New feed** (on a new account: "Create your first feed").
2. **Describe.** Feed name as agreed. In "What jobs do you want?" write two or three sentences on the work they want and the work they skip. This only seeds the first keywords and prompt; both are replaced below. **Next**.
3. **Filter.** UpHunt suggests keywords as grey tags. Click inside the keyword box, type each agreed keyword and press Enter after each. Remove every tag that isn't on the agreed list, so the count matches exactly. Clicking outside the box stops typing from adding tags, so check the box after every few.
4. Still on Filter: next to **Client country** keep **Exclude** selected, open the box, and tick each excluded country. Set **Min fixed price**. Leave Min hourly rate and Client min spent empty unless agreed. **Next**.
5. **Score.** Move the slider until it reads "Show and alert me from score <threshold>". Skip the Telegram and Slack offer. **Next**.
6. **Write.** Leave it; the laptop writes the bids. **Next**.
7. **Send.** Leave auto-apply off. **Create feed**.

## 3. Finish the filter settings

Two settings only appear once the feed exists.

1. Click the feed name in the sidebar, then the **Filter** tab along the top.
2. Under **Client**: next to **Talent location** click **Hide US only** if agreed, and switch on **Payment verified only** if agreed.
3. Click **Save changes** in the bar that appears.
4. Reload and check the keyword count, the excluded countries, the min fixed price and the two switches.

## 4. Set the scoring prompt

1. On the feed page click the **Score** tab. Under **Scoring prompt** is a box headed **Your prompt**.
2. Click in it, press Ctrl+A and delete.
3. Paste the whole of `prompts\uphunt-score.md`. Check the first and last lines arrived.
4. Check the slider still reads the threshold. Click **Save changes**.
5. To see what the scoring does, switch on **Show low scores** above the job list. Each job shows its score.

Whenever `prompts\custom\fit-rules.md` changes: run `setup.ps1 prompts` and paste the new `uphunt-score.md` here again.

## 5. Connect the webhook

The webhook is set once per UpHunt account, not per feed.

1. Run `.\setup.ps1 hook-url`. The full webhook URL (web app URL plus `?k=` and the key) is now on the clipboard. Never paste it into chat or anywhere but UpHunt.
2. In UpHunt's sidebar, in the "Get jobs in seconds" box, click **Webhook**. This opens **Settings > Alerts**.
3. On the **Webhook** card, the owner pastes into **Webhook URL** and clicks **Save**. The badge turns **On** and "Send alerts to this URL" is green.
4. Click **Send test job**. Under the button: "Test sent. Your server answered 200 OK."
5. Within a minute UpHunt's sample job lands at the top of the Jobs tab. If the workers are installed, the drafter scores it and normally marks it Skipped (it's a developer job). If the owner is a developer and it gets drafted, just delete the row.

## Troubleshooting

| What you see | Likely cause | Fix |
|---|---|---|
| No new rows for hours | Webhook off, the trial ended, or the feed is paused | Settings > Alerts: the Webhook card says On; check the plan |
| Test says 200 OK but no row | The URL's key is wrong, or the URL isn't the /exec one | Run `hook-url` again and paste it |
| Good jobs score under the threshold | The scoring prompt was changed or lost | Paste `prompts\uphunt-score.md` again |
| Junk jobs in the feed list | A keyword matches inside other words | Find and remove that keyword |
| Too few jobs a day | Keywords too narrow or the threshold too high | Add keywords; check low scores for good jobs that were hidden |
