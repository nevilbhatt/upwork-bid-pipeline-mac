# Makes and uploads the bid video for one job. No AI is involved: the only thing that changes
# per job is the client's job post behind the presenter. Everything else is fixed in assets/.
# Per-person settings live in video.json next to this file (see video.example.json).
#
#   python bidvideo.py render JOB.json OUT.mp4            make the video only
#   python bidvideo.py upload VIDEO.mp4 TOKEN_FILE         upload and print the share link
#   python bidvideo.py make JOB.json OUT_DIR TOKEN_FILE    render, then upload
#   python bidvideo.py share HASHED_ID TOKEN_FILE          share link for a video already uploaded
#   python bidvideo.py captions HASHED_ID TOKEN_FILE       replace Wistia's automatic transcript with the exact one
#   python bidvideo.py check URL                           scan a share page for contact details
#
# Always prints one line of JSON: {"ok": true, ...} or {"ok": false, "error": "..."}.
# Upwork is never opened: the job page is built from a saved copy with every outside request blocked.
import sys, os, json, re, time, uuid, subprocess, datetime, urllib.request, urllib.error
import numpy as np, cv2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from vcore import *

ASSETS = os.path.join(HERE, 'assets')
TEMPLATE = os.path.join(HERE, 'job.mhtml')
FONT = os.path.join(HERE, 'neue-montreal-variable.woff2')
FILL_JS = os.path.join(HERE, 'fill-page.js')
_SETTINGS = {}
try:
    _SETTINGS = json.load(open(os.path.join(HERE, 'video.json'), encoding='utf-8-sig'))
except FileNotFoundError:
    pass
UPLOAD_NAME = _SETTINGS.get('uploadName') or 'A quick hello'
# Words that must never appear on the page a client sees (agency names, surnames, and so on).
FORBIDDEN = [w for w in (_SETTINGS.get('forbiddenWords') or []) if w]
WISTIA_VERSION = '2026-09'


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return 'ffmpeg'


# ---------- job data: sheet row (+ full UpHunt alert in raw) -> what the page shows ----------

TIERS = {
    'expert': {'label': 'Expert', 'text': 'I am willing to pay higher rates for the most experienced freelancers'},
    'intermediate': {'label': 'Intermediate', 'text': 'I am looking for a mix of experience and value'},
    'entry': {'label': 'Entry level', 'text': 'I am looking for freelancers with the lowest rates'},
}
DURATIONS = [(r'more.?than.?6|6.?\+|over.?6', 'More than 6 months'), (r'3.?(to|-).?6', '3 to 6 months'),
             (r'1.?(to|-).?3', '1 to 3 months'), (r'less.?than.?1|under.?1|week', 'Less than 1 month')]
WORKLOADS = [(r'more.?than.?30|full.?time|30\+', 'More than 30 hrs/week'),
             (r'less.?than.?30|part.?time|as.?needed', 'Less than 30 hrs/week')]


def find_key(obj, pattern, depth=0):
    if not isinstance(obj, dict) or depth > 4:
        return None
    for k, v in obj.items():
        if re.search(pattern, k, re.I) and isinstance(v, (str, int, float)):
            return str(v)
        inner = find_key(v, pattern, depth + 1)
        if inner:
            return inner
    return None


def money(v):
    try:
        n = float(str(v).replace(',', '').replace('$', ''))
        return f'${n:,.2f}' if n > 0 else None
    except (TypeError, ValueError):
        return None


def posted_text(iso):
    try:
        t = datetime.datetime.fromisoformat(str(iso).replace('Z', '+00:00'))
        mins = max(1, round((datetime.datetime.now(datetime.timezone.utc) - t).total_seconds() / 60))
    except Exception:
        return None
    if mins < 60:
        return '1 minute ago' if mins == 1 else f'{mins} minutes ago'
    h = round(mins / 60)
    return '1 hour ago' if h == 1 else f'{h} hours ago'


def page_job(row):
    raw = row.get('raw')
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = None
    raw = raw if isinstance(raw, dict) else {}
    client = raw.get('client') or {}
    loc = client.get('location') or {}
    jtype = str(raw.get('jobType') or row.get('type') or '').upper()
    jtype = 'FIXED' if 'FIX' in jtype else 'HOURLY'
    b = raw.get('budget') or {}
    lo = hi = None
    if jtype == 'FIXED':
        lo = money(b.get('fixedPrice'))
    else:
        lo, hi = money(b.get('hourlyMin')), money(b.get('hourlyMax'))
    if not lo and not hi:   # older rows: read the sheet's budget text, e.g. "$15 to $40/hr" or "$500 fixed"
        nums = re.findall(r'\$\s*([\d,]+(?:\.\d+)?)', str(row.get('budget') or ''))
        if nums:
            lo = money(nums[0]); hi = money(nums[1]) if len(nums) > 1 else None
    skills = [s.get('name') for s in raw.get('skills') or [] if isinstance(s, dict) and s.get('name')]
    if not skills:
        skills = [s.strip() for s in str(row.get('skills') or '').split(',') if s.strip()]
    tier_raw = str(raw.get('contractorTier') or '').lower()
    tier = TIERS['expert'] if 'expert' in tier_raw else TIERS['intermediate'] if 'inter' in tier_raw else TIERS['entry'] if 'entry' in tier_raw else None
    d = find_key(raw.get('jobDetails'), 'duration')
    w = find_key(raw.get('jobDetails'), 'workload|hours|engagement')
    verified = row.get('verified') or ('Yes' if client.get('paymentMethodVerified') is True else '')
    rating = row.get('rating') if row.get('rating') not in (None, '') else (client.get('stats') or {}).get('score')
    return {
        'title': row.get('title') or raw.get('title') or '',
        'url': row.get('url') or raw.get('jobUrl') or '',
        'type': jtype,
        'budgetMin': lo, 'budgetMax': hi,
        'postedText': posted_text(row.get('posted') or raw.get('publishTime')),
        'description': raw.get('description') or row.get('description') or '',
        'skills': skills,
        'country': row.get('country') or loc.get('country') or '',
        'city': loc.get('city') or None,
        'rating': str(rating) if rating not in (None, '') else '',
        'verified': 'Yes' if str(verified).lower() in ('yes', 'true') else 'No',
        'tier': tier,
        'duration': next((lab for p, lab in DURATIONS if d and re.search(p, d, re.I)), None),
        'workload': next((lab for p, lab in WORKLOADS if w and re.search(p, w, re.I)), None),
    }


# ---------- the job post screenshot ----------

def render_job_page(job, png_path):
    from pathlib import Path
    from playwright.sync_api import sync_playwright
    fill = open(FILL_JS, encoding='utf-8').read().split('\n', 2)[2]
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            p = b.new_page(viewport={'width': 1536, 'height': 864}, device_scale_factor=1.25)
            p.route(re.compile(r'^https?:'), lambda route: route.abort())
            p.goto(Path(TEMPLATE).as_uri(), wait_until='load', timeout=60000)
            if os.path.exists(FONT):
                import base64
                b64 = base64.b64encode(open(FONT, 'rb').read()).decode()
                p.evaluate("""(b64) => { const st = document.createElement('style');
                  st.textContent = `@font-face{font-family:"Neue Montreal";src:url(data:font/woff2;base64,${b64}) format("woff2");font-weight:200 800;font-style:normal}`;
                  document.head.appendChild(st); }""", b64)
            p.evaluate(fill, job)
            p.wait_for_timeout(900)
            p.screenshot(path=png_path, full_page=True)
        finally:
            b.close()


# ---------- the video ----------

def render(row, out_mp4):
    t0 = time.time()
    work = os.path.splitext(out_mp4)[0]
    png = work + '-job.png'
    render_job_page(page_job(row), png)
    job = np.asarray(Image.open(png).convert('RGB'))
    if job.shape[1] != W:
        raise RuntimeError(f'job page rendered at {job.shape[1]} px wide, expected {W}')
    prof_top = np.asarray(Image.open(os.path.join(ASSETS, 'prof-top.png')).convert('RGB'))
    prof_port = np.asarray(Image.open(os.path.join(ASSETS, 'prof-port.png')).convert('RGB'))
    ff = ffmpeg_exe()
    cam = subprocess.Popen([ff, '-loglevel', 'error', '-i', os.path.join(ASSETS, 'cam.mp4'), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                           stdout=subprocess.PIPE)
    mid = subprocess.Popen([ff, '-loglevel', 'error', '-i', os.path.join(ASSETS, 'middle.mp4'), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen([ff, '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                            '-i', os.path.join(ASSETS, 'audio.m4a'), '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'veryfast',
                            '-crf', '20', '-pix_fmt', 'yuv420p', '-c:a', 'copy', '-movflags', '+faststart', '-shortest', out_mp4],
                           stdin=subprocess.PIPE)
    camsize, fsize = CAM * CAM * 3, W * H * 3
    c = None
    try:
        for i in range(NF):
            t = i / FPS
            buf = cam.stdout.read(camsize)
            if len(buf) == camsize:
                c = np.frombuffer(buf, np.uint8).reshape(CAM, CAM, 3)
            if c is None:
                raise RuntimeError('webcam asset is empty')
            if I_MID <= i < I_C:
                buf = mid.stdout.read(fsize)
                if len(buf) != fsize:
                    raise RuntimeError(f'profile asset ended early at frame {i}')
                frame = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
            else:
                if i < I_MID:
                    bg = job_frame(job, t, 0)
                    if t >= T_PROFILE:
                        bg = blend(bg, prof_top, ease((t - T_PROFILE) / XF))
                else:
                    bg = job_frame(job, t, T_JOB2)
                    if t < T_JOB2 + XF:
                        bg = blend(prof_port, bg, ease((t - T_JOB2) / XF))
                frame = add_bubble(np.ascontiguousarray(bg), c, t)
            enc.stdin.write(fade_out(frame, t).tobytes())
        enc.stdin.close()
        if enc.wait() != 0:
            raise RuntimeError('ffmpeg could not encode the video')
    finally:
        for proc in (cam, mid):
            proc.kill()
            proc.wait()
        if enc.poll() is None:
            enc.kill()
    size = os.path.getsize(out_mp4)
    if size < 500_000:
        raise RuntimeError(f'video is suspiciously small ({size} bytes)')
    return {'path': out_mp4, 'job_png': png, 'seconds': round(time.time() - t0, 1), 'bytes': size}


# ---------- Wistia ----------

def _request(method, url, token, body=None, headers=None, timeout=120):
    h = {'Authorization': 'Bearer ' + token}
    h.update(headers or {})
    req = urllib.request.Request(url, data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'replace')


def _find_link(obj):
    """The share link from Wistia's reply: a https://<account>.wistia.com/s/<id> address."""
    found = []
    def walk(o):
        if isinstance(o, str):
            found.append(o)
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(obj)
    for v in found:
        if re.fullmatch(r'https://[A-Za-z0-9-]+\.wistia\.com/s/[A-Za-z0-9_-]+/?', v):
            return v
    return None


def read_token(token_file):
    token = open(token_file, encoding='utf-8-sig').read().strip()
    if not re.fullmatch(r'[A-Za-z0-9]{20,}', token):
        raise RuntimeError('the token file does not hold a Wistia token')
    return token


def upload(mp4, token_file, project_id=None, record=None):
    token = read_token(token_file)
    boundary = uuid.uuid4().hex
    parts = []
    def field(name, value):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    field('name', UPLOAD_NAME)
    if project_id:
        field('project_id', project_id)
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="hello.mp4"\r\nContent-Type: video/mp4\r\n\r\n'.encode())
    parts.append(open(mp4, 'rb').read())
    parts.append(f'\r\n--{boundary}--\r\n'.encode())
    status, text = _request('POST', 'https://upload.wistia.com/', token, b''.join(parts),
                            {'Content-Type': f'multipart/form-data; boundary={boundary}'}, timeout=300)
    if status != 200:
        raise RuntimeError(f'upload failed ({status}): {text[:300]}')
    media = json.loads(text)
    hid = media.get('hashed_id')
    if not hid:
        raise RuntimeError('upload gave no media id: ' + text[:300])
    if record:  # so a retry after a timeout reuses this upload instead of sending a second copy
        with open(record, 'w', encoding='utf-8') as f:
            json.dump({'hashed_id': hid}, f)
    return share(hid, token)


def share(hid, token):
    if not re.fullmatch(r'[A-Za-z0-9]{4,40}', str(hid)):
        raise RuntimeError('not a Wistia media id')
    hdr = {'X-Wistia-API-Version': WISTIA_VERSION, 'Content-Type': 'application/json', 'Accept': 'application/json'}
    link, how = None, 'share_link'
    status, text = _request('PUT', f'https://api.wistia.com/modern/medias/{hid}/share_link', token,
                            json.dumps({'visibility': 'unlocked'}).encode(), hdr)
    if status == 200:
        try:
            link = _find_link(json.loads(text))
        except ValueError:
            pass
        if not link:
            s2, t2 = _request('GET', f'https://api.wistia.com/modern/medias/{hid}/share_link', token, None, hdr)
            if s2 == 200:
                try:
                    link = _find_link(json.loads(t2))
                except ValueError:
                    pass
    share_error = None if link else f'share link ({status}): {text[:200]}'
    if not link:
        link, how = f'https://fast.wistia.net/embed/iframe/{hid}', 'embed_fallback'
    return {'url': link, 'hashed_id': hid, 'link_type': how, 'share_error': share_error}


# ---------- the exact transcript ----------
# Wistia's free plan always adds a computer transcript, which mishears names and jargon. The audio
# is the same in every video, so the exact transcript (captions.srt) replaces it. Wistia makes its
# own a few minutes after upload, so this keeps trying for a while and then adds ours if none came.

def captions(hid, token, wait_minutes=20, every=60):
    if not re.fullmatch(r'[A-Za-z0-9]{4,40}', str(hid)):
        raise RuntimeError('not a Wistia media id')
    srt = open(os.path.join(HERE, 'captions.srt'), encoding='utf-8').read()
    hdr = {'X-Wistia-API-Version': WISTIA_VERSION, 'Content-Type': 'application/json', 'Accept': 'application/json'}
    body = json.dumps({'caption_file': srt}).encode()
    start = time.time()
    last = ''
    while True:
        status, text = _request('PUT', f'https://api.wistia.com/modern/medias/{hid}/captions/eng', token, body, hdr)
        if status == 200:
            return {'captions': 'replaced', 'after_seconds': round(time.time() - start)}
        last = f'{status}: {text[:200]}'
        if status != 404:
            raise RuntimeError('caption replace failed ' + last)
        if time.time() - start > wait_minutes * 60:
            break
        time.sleep(every)
    status, text = _request('POST', f'https://api.wistia.com/modern/medias/{hid}/captions', token,
                            json.dumps({'caption_file': srt, 'language': 'eng'}).encode(), hdr)
    if status != 200:
        raise RuntimeError(f'caption add failed {status}: {text[:200]}')
    return {'captions': 'added', 'after_seconds': round(time.time() - start)}


# ---------- contact details check on the page a client sees ----------

CONTACT_PATTERNS = [
    ('email', r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'),
    ('phone', r'(?<![\w.])\+?\d[\d ()-]{8,}\d(?![\w.])'),
    ('off-platform', r'(?i)linkedin|calendly|whatsapp|wa\.me|skype|telegram|instagram\.com|facebook\.com/(?!tr)'),
]


def check(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=60) as r:
        html = r.read().decode('utf-8', 'replace')
    text = re.sub(r'(?is)<(script|style|noscript)\b.*?</\1>', ' ', html)
    text = re.sub(r'(?s)<[^>]+>', ' ', text)
    text = re.sub(r'\s+', ' ', text)
    hits = []
    for label, pat in CONTACT_PATTERNS:
        for m in re.finditer(pat, text):
            hits.append(f'{label}: {m.group(0)[:60]}')
    # Forbidden words (video.json) must not appear anywhere in the page source either.
    for w in FORBIDDEN:
        if re.search(re.escape(w), html, re.I):
            hits.append(f'forbidden word in page source: {w}')
    return {'visible_text': text[:600], 'hits': sorted(set(hits))}


def main():
    a = sys.argv[1:]
    try:
        if a[:1] == ['render'] and len(a) == 3:
            out = render(json.load(open(a[1], encoding='utf-8-sig')), a[2])
        elif a[:1] == ['upload'] and len(a) in (3, 4):
            out = upload(a[1], a[2], a[3] if len(a) == 4 else None)
        elif a[:1] == ['make'] and len(a) in (4, 5):
            row = json.load(open(a[1], encoding='utf-8-sig'))
            os.makedirs(a[2], exist_ok=True)
            mp4 = os.path.join(a[2], 'video.mp4')
            out = render(row, mp4)
            out.update(upload(mp4, a[3], a[4] if len(a) == 5 else None, os.path.join(a[2], 'uploaded.json')))
        elif a[:1] == ['share'] and len(a) == 3:
            out = share(a[1], read_token(a[2]))
        elif a[:1] == ['captions'] and len(a) == 3:
            out = captions(a[1], read_token(a[2]))
        elif a[:1] == ['check'] and len(a) == 2:
            out = check(a[1])
        else:
            print(json.dumps({'ok': False, 'error': 'usage: render|upload|make|check, see the top of bidvideo.py'}))
            return 2
    except Exception as e:
        print(json.dumps({'ok': False, 'error': f'{type(e).__name__}: {e}'[:500]}))
        return 1
    out['ok'] = True
    print(json.dumps(out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
