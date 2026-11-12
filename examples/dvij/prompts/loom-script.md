# Bid video: the one-time script and the per-job layout

Dvij records one clip, once. It never names a job, so it works on every bid. The pipeline makes each video personal by changing what plays behind him: a title card with the job's name, the client's own job post, and their website if the post names one.

## The video, about 45 seconds

| Time | Behind Dvij (changes per job) | Dvij's webcam bubble (same every time) |
|---|---|---|
| 0 to 8s | Title card "For: {job title}" over their job post, which scrolls slowly | Bottom left |
| 8 to 14s | Their website if the post names one, otherwise their post keeps scrolling | Bottom left |
| 14 to 32s | Dvij's Upwork portfolio pieces, then the Google Partner badge (fixed, timed to his take) | Bottom left |
| 32 to 45s | Back to their post, then the end card "For {first name}" | Centre, larger at the end |

## The script Dvij records once (about 120 words, about 45 seconds)

Built on Ryan Ramshaw's script. It's casual, it's short, it talks over what's on screen ("here", "over here", "just here"), the proof is shown rather than read out, and it ends with "just wanted to say hi" and "shoot me a message". Record it in one take, chatting, while you point at the screen. The slides behind you are fixed, so the "here" moments always line up.

```
[0 to 8s | their post scrolling, title card "For: {job title}"]
Hey, how's it going? Dvij here. So I'm just going through your job post here. Looks really interesting, and it's right up my street.

[8 to 14s | their post keeps scrolling]
Me and my team do exactly this, every day. Eight years, 150 plus projects.

[14 to 32s | Dvij's Upwork profile: portfolio piece 1 (KindtoKidz, 23.34x ROAS), then piece 2 (Evelaniq, 2.90x to 5.15x), then the Google Partner badge]
And if you head over to my profile, like here, you can see a couple of our results. This toy store, 23 times return on ad spend. And this one, we took their ROAS from 2.9 to 5.15. We're a Google Partner too, that's the badge just here.

[32 to 45s | back to their post, end card: "For {first name}"]
I just wanted to send you this quick video so you can see there's a real person behind the proposal, and say hi. Shoot me a message, I'd love to work with you on this. Speak soon.
```

### Ryan's original, for comparison

> Hey, how's it going? So I'm just going through your job post here. Looks very interesting. I have direct experience working on these types of projects. And if you actually head over to my profile, like here, you can see that I've never had a bad review. I've done a lot of work on Upwork. You can even see real examples of me building automations right here... I'm also the number one ranked person for automation on Upwork, so I would love to work with you. I just wanted to send you this little video so you can see I was a real person and just say hi, but yeah, shoot me a message and I would love to work with you. Speak soon.

What changed from Ryan's, and why:
- **"Head over to my profile" stays, but points at the portfolio pieces, not reviews.** The profile is new, so there are no reviews to show yet. The screen shows only the portfolio section, so the empty review count never appears.
- **No ranking line.** There isn't a true one yet. The portfolio does that job.

## Before recording: put the proof on Upwork

The court's condition: the client must be able to check every claim on Upwork.
1. Make sure the first two portfolio pieces on the Dvij K. profile are KindtoKidz (23.34x ROAS) and Evelaniq (ROAS 2.90x to 5.15x). Both clients agreed to be named.
2. Add the Google Partner badge to the profile, if Upwork allows it, or name it in the overview.
3. Only then record the clip. The screen recording for 14 to 32s is taken once from the live profile.

## Why it's built this way

- **It never names the job, the client or their industry,** so one recording fits every bid. The job's name is on the title card, not in the audio.
- **Every line stays true whatever plays behind it.**
  - "That's your job post behind me" is always true, because the first 8 seconds always show their post.
  - "I've read it" is true, because Dvij reviews every bid before it goes out.
  - It never says "I'm scrolling through it right now" or "I made this just for you".
- **The personal part is visual:** their job's name, their post and their website. That's what makes the client feel it's aimed at them, the same way Ryan Ramshaw's version works.
- **The link line is honest about what the video is:** a short hello from a real person, not a custom plan.
- **The specific insight stays in the letter.** The video proves there's a real, experienced person behind the bid; the letter proves he read the brief. The closing line sends them back to it.
- **The proof is Dvij's own, from his profile kit.** There's no "never had a bad review" claim, because the profile is new.
- **The close offers something concrete:** the free audit from his profile ("three to five places your budget could be leaking").

## The three proof slides (made once, reused)

1. **KindtoKidz (toy store):** 23.34x ROAS. Portfolio piece 1.
2. **Evelaniq (DTC brand):** ROAS from 2.90x to 5.15x. Portfolio piece 2.
3. **Google Partner,** plus a still of a reporting dashboard with the client details blurred.

Only real figures from the profile go on these slides. If any figure changes on the profile, the slide changes with it.

## The letter line that carries the link

Line 1 of the letter stays the hook, under the existing letter rules. Line 2 is always:

```
A quick hello from me, 55 seconds: {video link}
```

## What the pipeline does for each job

1. When a job arrives, the video worker starts at the same time as the draft worker, so the video adds little or no delay.
2. A headless browser films the title card and their job post, built as a clean page from the sheet's text (upwork.com is never opened), plus their website if the post names one.
3. ffmpeg puts Dvij's clip in a round bubble on top, adds the proof slides and the end card, and uses his recorded audio.
4. The finished MP4 is uploaded and its link goes into the sheet. The submit worker puts it on line 2 of the letter.
5. If any step fails, the bid goes out as the letter alone, so a video never delays or blocks a bid.
