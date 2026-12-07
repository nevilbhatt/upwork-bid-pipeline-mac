"""Generate assets/icon.svg + assets/icon.ico (stdlib only)."""
import os, struct, zlib, math
HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(HOME, "assets"); os.makedirs(A, exist_ok=True)

open(os.path.join(A, "icon.svg"), "w").write(
 '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
 '<stop offset="0" stop-color="#3ddc97"/><stop offset="1" stop-color="#1b9c6a"/></linearGradient></defs>'
 '<rect width="64" height="64" rx="16" fill="url(#g)"/><path d="M17 33l10 10 20-22" fill="none" stroke="#06140e" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/></svg>')

def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx-ax, by-ay; t = max(0, min(1, ((px-ax)*dx+(py-ay)*dy)/(dx*dx+dy*dy)))
    return math.hypot(px-ax-t*dx, py-ay-t*dy)

def png(n):
    rows = []
    s = n/64
    for y in range(n):
        row = bytearray([0])
        for x in range(n):
            fx, fy = (x+.5)/s, (y+.5)/s
            # rounded rect r=16
            r = 16; cx = min(max(fx, r), 64-r); cy = min(max(fy, r), 64-r)
            d = math.hypot(fx-cx, fy-cy) - r
            a = max(0, min(1, .5 - d*s))
            t = (fx+fy)/128
            col = [int(0x3d+(0x1b-0x3d)*t), int(0xdc+(0x9c-0xdc)*t), int(0x97+(0x6a-0x97)*t)]
            cd = min(seg_dist(fx, fy, 17, 33, 27, 43), seg_dist(fx, fy, 27, 43, 47, 21)) - 3.5
            ca = max(0, min(1, .5 - cd*s))
            col = [int(c*(1-ca) + k*ca) for c, k in zip(col, (6, 20, 14))]
            row += bytes(col + [int(a*255)])
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 9)
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t+d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0)) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")

sizes = [16, 32, 48, 256]; imgs = [png(n) for n in sizes]
hdr = struct.pack("<HHH", 0, 1, len(sizes)); off = 6 + 16*len(sizes); dirs = b""
for n, im in zip(sizes, imgs):
    dirs += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(im), off); off += len(im)
open(os.path.join(A, "icon.ico"), "wb").write(hdr + dirs + b"".join(imgs))
# macOS: .icns for the launcher app (PNG-compressed entries)
ic = b"".join(t + struct.pack(">I", len(d) + 8) + d for t, d in ((b"ic07", png(128)), (b"ic08", imgs[3]), (b"ic09", png(512))))
open(os.path.join(A, "icon.icns"), "wb").write(b"icns" + struct.pack(">I", len(ic) + 8) + ic)
print("icons ok")
