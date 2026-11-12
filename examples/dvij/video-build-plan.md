# Bid video: build plan

## How each video is made

1. **Dvij records once, in OBS (free).** One take of about 45 seconds: his webcam as a round bubble in the bottom-left corner, his screen behind it.
   - 0 to 14s: a sample Upwork job post on screen (any job).
   - 14 to 32s: his real Upwork profile. He scrolls to the portfolio and points at each piece as he names it.
   - 32 to 45s: back on the sample job post.
2. **Cut points found once.** The recording is transcribed once with word timings to get the exact second where each section starts. Every job uses the same cue sheet.
3. **Per job, automatic, in seconds:**
   - Fill the saved Upwork job page template with that job's title, description, budget, skills, country and posted time.
   - Take one full-page screenshot in a headless browser.
   - Pan down the screenshot with ffmpeg to cover 0 to 14s and 32 to 45s.
   - Lay it over the recording everywhere except the webcam bubble and the real profile section.
4. **Upload and link.** The video is uploaded (host to be decided) and the link goes into the letter.
5. **Safety net.** If anything fails or takes over 3 minutes, the bid goes out without a video.

## The template

- **What Dvij saves once:** one Upwork job page as a single file (Chrome: Ctrl+S, "Webpage, Single File", or the SingleFile extension).
- **What gets removed before use:** scripts, his Connects balance and anything else specific to his logged-in session.
- **What changes per job:** only the job's own data. Fields the alert doesn't give (client spend, client name) are hidden, never invented.
- Upwork itself is never opened by the automation.

## Before recording (court conditions)

1. **The Google Partner line:** confirm the badge is visible on the live profile, or cut the line.
2. **The opening line:** say something true about a still page, e.g. "So I've pulled up your job post here."
3. **The results line** must name results that are actually in the portfolio, e.g. "This toy store, 23 times return on ad spend. And this one, we took their ROAS from 2.9 to 5.15."

## Testing

- Every other bid goes out without a video, and Dvij ticks Replied in the sheet when a client answers.
- After 200 bids each way, keep the video only if it clearly wins (see loom-plan.md).
