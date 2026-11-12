# The bid video (optional)

Each bid can carry a short personal video. The owner records one take of about 45 seconds, once. For every job, `video/bidvideo.py` puts that client's job post on screen behind the owner's webcam bubble, renders an MP4 in under a minute, uploads it to Wistia and puts the share link into the letter. No AI is involved in the video, and Upwork itself is never opened: the job page is rebuilt from a saved copy with every outside request blocked.

If any part fails or takes longer than `videoTimeoutSeconds`, the bid goes out without the video and the video line is removed from the letter.

## What the take looks like

About 45 seconds, webcam as a round bubble over the screen:

| Part | On screen | The owner says (example) |
|---|---|---|
| Opening | Any Upwork job post | "Hey, how's it going? Sam here. So I'm just going through your job post here..." |
| Profile | Their own Upwork profile, scrolling down to the portfolio | "You can even see on my profile, like over here, ..." and names two or three portfolio results |
| Close | Back on the job post | "...and I just wanted to say hi. I'd love to work with you. Speak soon." |

The opening and closing must be true for every job (they talk about "your job post" without naming anything in it). Every result named must be visible in the portfolio. `examples/dvij/prompts/loom-script-takes.md` and `loom-script.md` are the live example's scripts; `examples/dvij/video/captions.srt` is its exact transcript.

## Setting it up

1. **Python.** `python -m venv video\.venv`, then `video\.venv\Scripts\pip install -r video\requirements.txt`, then `video\.venv\Scripts\python -m playwright install chromium`. Set `pythonExe` in config.json to the full path of `video\.venv\Scripts\python.exe`.
2. **Check the renderer with the example.** Copy everything in `examples\dvij\video\` into `video\` and run `video\.venv\Scripts\python video\bidvideo.py render examples\dvij\video\sample-job.json work\test.mp4`. It must print `"ok": true`. Then delete the copied files again; they're the example owner's.
3. **Wistia.** The owner creates a Wistia account (the free plan works). In Account Settings > API Access they create a token with upload and read/write permission. Save it as `secrets\wistia-token.txt` (the folder is git-ignored). Optionally put a Wistia project id in `wistiaProjectId`.
4. **The saved job page.** Signed in to Upwork in Chrome, the owner opens any job post and saves it with Ctrl+S as "Webpage, Single File". Save it as `video\job.mhtml`. Also copy Upwork's `Neue Montreal` web font from the page into `video\neue-montreal-variable.woff2` (or take it from the example). `video\fill-page.js` fills this page with each job; Upwork's page structure changes now and then, so check its selectors against the saved page and update them if needed.
5. **Record the take** as above, ideally with the webcam and the screen as separate files (OBS can record both).
6. **The prep step.** Build it with the owner from `video\PREP-SPEC.md`. It turns the recording into `video\assets\` (the webcam bubble, the profile section, the audio, two profile stills, the timings) and the exact transcript `video\captions.srt`.
7. **video\video.json** from `video\video.example.json`: the Wistia title (`uploadName`) and any words that must never appear on the page a client sees (`forbiddenWords`).
8. **Test.** Render a real job with `render`, watch it with the owner, then `make` it once to upload, and run `bidvideo.py check <share link>`. The check must show no contact details and no forbidden words.
9. **Turn it on.** `setup.ps1 set letter.videoLine "Here's a quick video for you:"` (their own wording), `setup.ps1 set videoEnabled true`, then `setup.ps1 prompts` so the drafter's letter shape matches.

To test whether video helps, `videoShare` 0.5 sends it on half of all bids (the same job always lands on the same side). Track replies for each half before deciding.
