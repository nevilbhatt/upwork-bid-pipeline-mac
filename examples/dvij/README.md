# Worked example: Dvij K., Google Ads and Meta Ads

A complete live install, kept as the model for every answer the setup collects. It ran from 30 October 2026: about 15 good jobs a day from UpHunt, drafted in under a minute, approved in the sheet and submitted with a personal video.

This is real material: real results, real client names in the portfolio, and the owner's face and voice in the video assets. Use it to show a new owner what a finished answer looks like. Never copy its facts into another owner's profile, and never use its video assets for anyone else.

| Path | What it is | Where it goes in a new install |
|---|---|---|
| `custom/` | The five owner files: fit rules, letter style, bid rules, profile, closing | `prompts/custom/` (written fresh for each owner) |
| `settings.json` | The non-secret config values this install used | Compare with `config.json` |
| `uphunt-settings.md` | The feed's exact keywords, filters and threshold | `docs/uphunt-setup.md` step 1 |
| `prompts/` | The live built prompts, plus the daily calibration routine, the feed-tuning task and the video scripts | Reference |
| `profile/` | The Upwork profile rewrite pack (title, overview, portfolio, skills) | Reference for profile work |
| `portfolio-kit/` | 17 case studies, each a cover, results and what-we-did image plus copy | Reference for portfolio work |
| `video/` | The saved job page, font, exact transcript, sample job, `video.json` and the prepared assets (`assets/`, with `timeline.json`) | `docs/video-setup.md` step 2 renders this example to check the renderer |
| `video-build-plan.md`, `loom-plan.md` | How the video was planned and how its effect was to be tested | Reference |

Two things this install did differently from the template:

- Its fit rules include a $15/hr stop with a strong-client exception. In the template that rule lives in config (`lowRateMax`, `strongRating`, `strongSpend`) and the sheet script, as well as in the fit rules.
- Its letters open with "Hey {name}! Here's a quick video for you:" and a video link on every bid.
