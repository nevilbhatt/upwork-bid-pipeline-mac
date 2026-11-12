# UpHunt settings for the example install

Live values as of 5 November 2026, when the feed was set up again on a new UpHunt account.

| Where | Setting | Value |
|---|---|---|
| Feed | Name | Paid Ads: Google and Meta |
| Filter | Include keywords (63) | google ads, adwords, google ad, gads, ppc, pay per click, pay-per-click, paid search, search ads, search campaign, google shopping, shopping ads, shopping campaign, performance max, pmax, demand gen, youtube ads, display ads, remarketing, retargeting, merchant center, product feed, local services ads, local services, microsoft ads, bing ads, meta ads, meta ad, meta campaign, meta marketing, facebook ads, facebook ad, fb ads, facebook advertising, facebook campaign, fb campaign, facebook marketing, instagram ads, instagram campaign, paid social, paid media, paid ads, paid advertising, paid acquisition, performance marketing, growth marketing, media buyer, media buying, ad campaign, ads manager, ad account, ads account, app installs, roas, conversion tracking, facebook pixel, meta pixel, conversions api, ga4, google analytics, tag manager, gtm, callrail |
| Filter | Left out on purpose | sem and capi: UpHunt matched them inside other words ("disbursements", "capital") and pulled in accounting and finance jobs |
| Filter | Job type, platform | Any; Upwork |
| Filter | Min hourly rate | Empty (the $15/hr rule has exceptions, so the AI and the sheet handle it) |
| Filter | Min fixed price | $200 |
| Filter | Client country, Exclude | Afghanistan, Bangladesh, Bhutan, Cambodia, India, Indonesia, Kenya, Laos, Maldives, Myanmar, Nepal, Pakistan, Philippines, Sri Lanka, Vietnam |
| Filter | Talent location | Hide US only |
| Filter | Min spent, rating, reviews | Empty |
| Filter | Payment verified only | On |
| Score | Scoring prompt | `prompts/uphunt-score.md` (the fit rules plus the $15/hr stop) |
| Score | Alert me from score | 6 |
| Write, Send | Proposal prompt, auto-apply | Not used; auto-apply off |
| Settings > Alerts | Webhook | The web app URL plus `?k=` and the hook key; "Send alerts to this URL" on |

UpHunt against Vollna, from the trials: UpHunt's AI scoring and webhook had no per-job credits on the trial, and its payload carries everything the drafter needs. Vollna's trial ran out of webhook credits in about a day, and its free RSS feed has no client data or screening questions.
