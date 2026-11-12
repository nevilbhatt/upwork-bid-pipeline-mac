# Shared timeline and drawing code for the bid video. Used by prepare.py (run once, makes the
# parts that are the same in every video) and bidvideo.py (run per job).
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFilter

import json as _json, os as _os

# Timeline, timed to what the presenter says in their take. The numbers below are the example
# take's; assets/timeline.json (written by the one-time prep step) overrides them for a new take.
_TL = {'duration': 45.97, 'profile': 11.9, 'scroll': [14.0, 15.4], 'job2': 34.1, 'big': 42.4}
try:
    _TL.update(_json.load(open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'assets', 'timeline.json'), encoding='utf-8-sig')))
except FileNotFoundError:
    pass

FPS, W, H = 30, 1920, 1080
DUR = float(_TL['duration'])
NF = int(round(DUR * FPS))          # frames in the whole video
S = 1.25                            # page css px -> video px (the page is shown at 125%)
NAV = 78                            # height of Upwork's top bar in video px
PROF_SCROLL = 1100                  # how far the profile scrolls to reach the portfolio

T_PROFILE = float(_TL['profile'])     # the line that turns to the profile ("You can even see on my profile")
T_SCROLL = tuple(_TL['scroll'])       # the profile scroll down to the portfolio
T_JOB2 = float(_TL['job2'])           # back to the job post ("and I just wanted to say hi")
T_BIG = float(_TL['big'])             # the bubble grows to the centre for the sign-off
XF = 0.35                             # crossfade between pages

# Frames: part A (job post) is made per job, the middle (profile) once, part C (job post) per job.
I_MID = int(np.ceil((T_PROFILE + XF) * FPS))   # first frame that is pure profile
I_C = int(round(T_JOB2 * FPS))                 # first frame of the crossfade back to the job

SMALL, BIG, MARGIN = 330, 600, 44
CAM = 600                 # the face-tracked webcam square is stored at this size


def ease(x):
    x = min(1.0, max(0.0, x))
    return 0.5 - 0.5 * np.cos(np.pi * x)


def job_frame(job, t, t0):
    """The client's job post: long posts scroll gently, short ones get a slow push in."""
    h = job.shape[0]
    if h > H + 40:
        y = int(min(h - H, 1800) * ease((t - t0 - 1.5) / 9.0))
        return job[y:y + H]
    z = 1 + 0.045 * ease((t - t0) / 12.0)
    cw, ch = int(W / z), int(H / z)
    x0, y0 = int((W - cw) * 0.38), int((H - ch) * 0.42)
    return cv2.resize(np.ascontiguousarray(job[y0:y0 + ch, x0:x0 + cw]), (W, H), interpolation=cv2.INTER_AREA)


def blend(a, b, k):
    return cv2.addWeighted(a, 1 - k, b, k, 0)


def bubble_geom(t):
    """Bubble bottom right over the job post, bottom left over the profile, big in the centre at the end."""
    k = ease((t - T_BIG) / 0.7)
    d = int(SMALL + (BIG - SMALL) * k)
    right, left = W - MARGIN - SMALL / 2, MARGIN + SMALL / 2
    side = ease((t - T_PROFILE + 0.1) / 0.6) * (1 - ease((t - T_JOB2 + 0.1) / 0.6))
    bx = right * (1 - side) + left * side
    cx = bx * (1 - k) + (W / 2) * k
    cy = (H - MARGIN - SMALL / 2) * (1 - k) + (H / 2 + 20) * k
    return d, int(cx - d / 2), int(cy - d / 2), k


_masks = {}
def _masks_for(d):
    if d not in _masks:
        m = Image.new('L', (d * 4, d * 4), 0)
        ImageDraw.Draw(m).ellipse([0, 0, d * 4 - 1, d * 4 - 1], fill=255)
        m = np.asarray(m.resize((d, d), Image.LANCZOS), np.float32)[..., None] / 255
        sh = Image.new('L', (d + 80, d + 80), 0)
        ImageDraw.Draw(sh).ellipse([40, 46, d + 40, d + 46], fill=150)
        sh = np.asarray(sh.filter(ImageFilter.GaussianBlur(16)), np.float32)[..., None] / 255
        ring = Image.new('L', (d * 4, d * 4), 0)
        ImageDraw.Draw(ring).ellipse([0, 0, d * 4 - 1, d * 4 - 1], outline=255, width=20)
        ring = np.asarray(ring.resize((d, d), Image.LANCZOS), np.float32)[..., None] / 255
        _masks[d] = (m, sh, ring)
    return _masks[d]


def add_bubble(bg, cam, t):
    """Put the round webcam bubble (cam: CAM x CAM RGB) on the frame. Works on the bubble area only."""
    d, x, y, k = bubble_geom(t)
    out = bg.copy() if k <= 0 else (bg.astype(np.float32) * (1 - 0.5 * k)).astype(np.uint8)
    m, sh, ring = _masks_for(d)
    sx, sy = max(0, x - 40), max(0, y - 40)
    reg = out[sy:y - 40 + d + 80, sx:x - 40 + d + 80].astype(np.float32)
    shc = sh[sy - (y - 40):sy - (y - 40) + reg.shape[0], sx - (x - 40):sx - (x - 40) + reg.shape[1]]
    out[sy:sy + reg.shape[0], sx:sx + reg.shape[1]] = (reg * (1 - 0.55 * shc)).astype(np.uint8)
    c = cv2.resize(cam, (d, d), interpolation=cv2.INTER_AREA).astype(np.float32)
    c = c * (1 - ring) + 255 * ring
    r = out[y:y + d, x:x + d].astype(np.float32)
    out[y:y + d, x:x + d] = (r * (1 - m) + c * m).astype(np.uint8)
    return out


def fade_out(frame, t):
    if t > DUR - 0.4:
        return (frame.astype(np.float32) * max(0.0, (DUR - t) / 0.4)).astype(np.uint8)
    return frame
