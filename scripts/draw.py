"""画字：字幕、标题条、信息卡、封面。画好后直接叠到 YUV 画面上，不经过浏览器。"""
import re
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from common import H, W, Stop, font_file

YEL, WHITE, RED = (249, 233, 30), (255, 255, 255), (255, 138, 122)
SUB_Y, SUB_L, SUB_R, SUB = .735, .06, .84, 80   # 字幕避开抖音右侧按钮和底部文案
_c = {}


def font(size):
    if size not in _c: f, i = font_file(); _c[size] = ImageFont.truetype(f, size, index=i)
    return _c[size]


def rich(t, words=(), base=WHITE):
    """[[文字, 颜色]]：words 里的词标黄；另支持 *黄* 和 ~红~。"""
    out = []
    for p in re.split(r'(\*[^*]+\*|~[^~]+~)', t):
        if not p: continue
        if p[0] == '*' and len(p) > 2: out.append((p[1:-1], YEL)); continue
        if p[0] == '~' and len(p) > 2: out.append((p[1:-1], RED)); continue
        ws = sorted((w for w in words if w), key=len, reverse=True)
        for q in re.split('(' + '|'.join(map(re.escape, ws)) + ')', p) if ws else [p]:
            if q: out.append((q, YEL if q in ws else base))
    return out


def width(parts, size): return sum(font(size).getlength(t) for t, _ in parts)


def fit(parts, size, maxw):
    while size > 30 and width(parts, size) > maxw: size -= 2
    return size


def line(d, parts, size, cx, cy, stroke):
    x = cx - width(parts, size) / 2; s = round(size * stroke); bold = max(1, round(size * .016))  # 字再描粗一点，手机上更清楚
    for pas in (1, 0):  # 先描边后填字，相邻字的黑边不会压住字
        xx = x
        for t, c in parts: d.text((xx, cy), t, font=font(size), fill=c if not pas else (0, 0, 0), anchor='lm', stroke_width=s + bold if pas else bold, stroke_fill=(0, 0, 0) if pas else c); xx += font(size).getlength(t)


def new(): im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); return im, ImageDraw.Draw(im)


def pack(im):
    """裁到有字的区域，转成 BT.709 的 YUV420 和透明度。"""
    x0, y0, x1, y1 = im.getbbox() or (0, 0, 2, 2); x0 &= ~1; y0 &= ~1; x1 = min(x1 + 1 & ~1, W); y1 = min(y1 + 1 & ~1, H)
    a = np.asarray(im.crop((x0, y0, x1, y1))).astype(np.float32); al = a[..., 3] / 255; r, g, b = (a[..., i] for i in range(3))
    y = .2126 * r + .7152 * g + .0722 * b; Y = 16 + y * 219 / 255; U = 128 + (b - y) / 1.8556 * 224 / 255; V = 128 + (r - y) / 1.5748 * 224 / 255
    half = lambda z: z.reshape(z.shape[0] // 2, 2, z.shape[1] // 2, 2).mean((1, 3)); ah = half(al); w = np.maximum(ah, 1e-6)
    return dict(x=x0, y=y0, w=x1 - x0, h=y1 - y0, Y=Y * al, a=1 - al, U=half(U * al) , V=half(V * al), ah=1 - ah)


def blend(fr, o):
    Y = fr[:W * H].reshape(H, W); q = W * H; U = fr[q:q + q // 4].reshape(H // 2, W // 2); V = fr[q + q // 4:].reshape(H // 2, W // 2); x, y, w, h = o['x'], o['y'], o['w'], o['h']
    for p, c, a, X, Z, ww, hh in ((Y, o['Y'], o['a'], x, y, w, h), (U, o['U'], o['ah'], x // 2, y // 2, w // 2, h // 2), (V, o['V'], o['ah'], x // 2, y // 2, w // 2, h // 2)):
        s = p[Z:Z + hh, X:X + ww]; s[:] = (s * a + c + .5).astype(np.uint8)


def subtitle(t, hl):
    im, d = new(); p = rich(t, hl); maxw = W * (SUB_R - SUB_L); line(d, p, fit(p, SUB, maxw), W * (SUB_L + SUB_R) / 2, SUB_Y * H, .07); return pack(im)


def title(t):
    im, d = new(); p = rich(t, base=(255, 238, 0)); s = fit(p, 90, W * .84); w = width(p, s) / 2 + s * .45; cy = .105 * H
    d.rounded_rectangle((W / 2 - w, cy - s * .85, W / 2 + w, cy + s * .85), s * .2, fill=(0, 0, 0, 115)); line(d, p, s, W / 2, cy, .06); return pack(im)


def card(c):
    """胸前描边字：title 大字，text 第二行，source 小字出处。"""
    im, d = new(); rows = [(rich(c['title'], base=YEL), 92, .075)] if c.get('title') else []
    if c.get('text'): rows.append((rich(c['text']), 72, .075))
    if c.get('source'): rows.append((rich(c['source'], base=(213, 221, 216)), 40, .1))
    rows = [(p, fit(p, s, W * .9), k) for p, s, k in rows]; y = .69 * H - sum(s * 1.32 for _, s, _ in rows)
    for p, s, k in rows: line(d, p, s, W / 2, y + s * .66, k); y += s * 1.32
    return pack(im)


def cover(yuv, cv, dst):
    import cv2
    Y = yuv.astype(np.float32); y = (Y[:W * H].reshape(H, W) - 16) * 255 / 219; q = W * H; up = lambda z: cv2.resize(z.reshape(H // 2, W // 2) - 128, (W, H)) * 255 / 224
    u, v = up(Y[q:q + q // 4]), up(Y[q + q // 4:]); rgb = np.stack([y + 1.5748 * v, y - .1873 * u - .4681 * v, y + 1.8556 * u], -1).clip(0, 255).astype(np.uint8)
    im = Image.fromarray(rgb).convert('RGBA'); la, d = new(); L = [(rich(t, base=WHITE if i != 1 else (255, 238, 0)), 0) for i, t in enumerate(cv['lines'])]
    L = [(p, fit(p, 144, W * .82)) for p, _ in L]; w = max(width(p, s) for p, s in L) / 2 + 60; h = sum(s * 1.2 for _, s in L); y = .53 * H
    d.rounded_rectangle((W / 2 - w, y - 40, W / 2 + w, y + h + 40), 22, fill=(0, 0, 0, 166))
    for p, s in L: line(d, p, s, W / 2, y + s * .6, .06); y += s * 1.2
    if cv.get('badge'): s = 64; bw = font(s).getlength(cv['badge']); d.rounded_rectangle((54, 96, 54 + bw + 36, 96 + 92), 14, fill=(230, 0, 18)); d.text((72, 142), cv['badge'], font=font(s), fill=WHITE, anchor='lm')
    Image.alpha_composite(im, la).convert('RGB').save(dst, quality=93)


def check(pj):
    if not 1 <= len(pj['cover']['lines']) <= 3: raise Stop('封面要 1–3 行字。')
    font(40)
