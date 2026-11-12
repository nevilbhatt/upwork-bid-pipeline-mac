# Bid video: plan

## The idea

Dvij records one webcam clip of about 55 seconds, once. For every bid, the pipeline builds a video around it: the job's title card, the client's job post scrolling, their website if the post names one, then his proof slides and an end card. The link goes on line 2 of the letter. Script and layout: prompts\loom-script.md.

The model is Ryan Ramshaw's: he sends 10 to 15 automated videos a day, with a generic webcam clip over the client's job post. Two parts of his set-up are deliberately left out:
- **A link made to look like Loom.** His link is his own site with "loom" in the address, so clients think it's a real Loom.
- **An Upwork logo on the page.**

Both make the client believe something that isn't true. The honest parts carry the effect: their job's name and post on screen, and a real person talking.

## How the video is built (per job, automatic)

1. A job lands in the sheet, and the video worker starts alongside the draft worker.
2. A headless browser films:
   - a title card, "For: {job title}";
   - the job post, built as a clean page from the sheet's text (upwork.com is never opened);
   - the client's website, if the post names one.
3. ffmpeg adds Dvij's clip as a round webcam bubble, the three proof slides and the end card. The audio is his own recording.
4. The video gets uploaded, and its link goes into the sheet's Loom Link column.
5. The submit worker puts "A quick hello from me, 55 seconds: {link}" on line 2 of the letter.
6. If any step fails or runs over 4 minutes, the bid goes out as the letter alone. A video never blocks or delays a bid.

## Where the videos live

**Chosen: Loom Business, $18 a month, uploaded automatically.**
- The laptop opens loom.com in a separate browser profile, uploads the MP4 and copies the share link.
- Comments and downloads are switched off on each video.
- An Upwork staff member has said a Loom link in a proposal is fine, as long as the video shows no contact details.
- Risk: Loom's terms ban "robots or similar tools", so Loom could suspend that Loom account. Upwork isn't involved.

**Fallback if Loom blocks it:** Dvij's own video page, clearly branded as his. Nothing on it imitates Loom or Upwork. Upwork's rule only blocks links to places where client and freelancer could talk off Upwork, so the page has no contact details, comments or booking.

## Timing

- The video is built while the letter is drafted, in about 2 to 3 minutes, and the upload takes about 1 more.
- Expected total from job posted to bid sent: about 7 to 9 minutes, against 6 to 8 without a video.

## What Dvij does once

1. Records the clip from the script: webcam only, a plain background, one take of about 55 seconds, saved as an MP4.
2. Approves the three proof slides.
3. Buys Loom Business and logs into it once in the pipeline's browser profile.

## Test before it goes on every bid

- **Split:** drafted bids alternate, one with the video and the next with the letter alone, in the same weeks. Jobs that ask for a video always get one and are left out of the count.
- **Sample, fixed in advance:** 200 bids on each side. That's about 4 weeks at 15 bids a day, and it's enough to tell a jump from about 10% to 20% replies apart from luck.
- **Pass:** video bids get at least 5 points more replies than letter-only bids. Then videos go on every bid.
- **Fail or unclear:** videos stay off. That's one setting.
- Dvij ticks Replied in the sheet whenever a client answers. The sheet records which side each bid was on.
- **Before the test starts:** 3 test videos made from real past jobs. Dvij watches all three.
