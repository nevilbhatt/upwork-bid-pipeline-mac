# Prep step spec: from one recording to video\assets\

The original prep script was built in a chat sandbox and isn't in this repo. Build it with the owner from this spec as `video\prepare.py`, run it once per recording, and commit nothing it produces (it's the owner's face and voice; `video\assets\` is git-ignored).

`bidvideo.py render` reads the files below. Their exact shapes come from `vcore.py` and `bidvideo.py render()`. The live example of every file is in `examples\dvij\video\`.

## Inputs

- The take: webcam video and screen recording, ideally as two files from OBS, both 30 fps. If there's only one file with the bubble already in it, crop the webcam region out of it.
- The owner's spoken script (helps check the transcript).

## Outputs (all in video\assets\ unless noted)

| File | Shape | How to make it |
|---|---|---|
| `timeline.json` | `{"duration": s, "profile": s, "scroll": [s, s], "job2": s, "big": s}` | Transcribe the audio with word timings (for example faster-whisper). `profile` = the start of the line that turns to the profile; `scroll` = when the profile scroll starts and ends; `job2` = the start of the line back on the job post; `big` = the start of the sign-off, when the bubble grows to the centre; `duration` = the end of the last word plus about 0.5 s |
| `cam.mp4` | 600 x 600, 30 fps, at least `duration` long, face centred | Detect the face in each webcam frame (OpenCV's DNN face detector works), smooth the centre and size over about half a second so the crop doesn't jitter, crop a square around it and scale to 600 |
| `audio.m4a` | AAC, the whole take | `ffmpeg -i take -vn -c:a aac -b:a 160k audio.m4a`, trimmed to the same start as the video |
| `middle.mp4` | 1920 x 1080, 30 fps, frames `I_MID` to `I_C` of the final video, **with the bubble already drawn** | `I_MID = ceil((profile + 0.35) * 30)`, `I_C = round(job2 * 30)`. For each frame in that range: the screen recording's profile at that moment (scaled to 1920 x 1080), then `vcore.add_bubble(frame, cam_frame, t)` |
| `prof-top.png` | 1920 x 1080 | The first profile frame (the top of the profile), used for the crossfade into the profile |
| `prof-port.png` | 1920 x 1080 | The last profile frame before `job2` (the portfolio), used for the crossfade back to the job |
| `manifest.json` | `{"frames": NF, "mid": [I_MID, I_C], "fps": 30}` | For reference; `NF = round(duration * 30)` |
| `video\captions.srt` | SRT | The exact transcript from the word timings, corrected by the owner. Wistia's own transcript mishears names and jargon; `bidvideo.py captions` replaces it with this one |

`vcore.py` reads `timeline.json` when it loads. So write `timeline.json` first, then import `vcore` and take `I_MID`, `I_C` and `NF` from it rather than working them out by hand.

## Acceptance

1. `python video\bidvideo.py render examples\dvij\video\sample-job.json work\test.mp4` prints `"ok": true` and makes a video of `duration` seconds.
2. The owner watches it: the bubble is centred on their face the whole way, the cut into the profile and back lands on the right words, and the audio is in sync.
3. Render two more jobs, one with a long description and one short, and check the job page scrolls (long) or slowly pushes in (short).
