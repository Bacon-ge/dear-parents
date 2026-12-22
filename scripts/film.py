"""自动排片：配音收紧 → 素材按音量切成短句动作 → 逐句配旁白 → 叠字幕、标题、卡片 → 成片和封面。不用手填任何时间。"""
import hashlib, json, math, os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2, numpy as np
import draw as D
from common import COLOR, FFMPEG, FPS, H, ROOT, W, Stop, ff, han, pcm, phrases, probe, read, run, write

SRC, GAP = 24, .45
NEG = re.compile(r'别|不|没|千万')


# ---------- 旁白 ----------
def tighten(P, i, text):
    """收紧过长停顿，返回声音和每个汉字的新时间。"""
    sr, hop = 48000, 480; x = pcm(P / f'配音/{i}.wav', sr); n = len(x) // hop
    db = 20 * np.log10(np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1)) + 1e-9); q = db < -42; runs = []; k = 0
    while k < n:
        j = k
        if q[k]:
            while j < n and q[j]: j += 1
            runs.append((k * .01, j * .01)); k = j
        else: k += 1
    keep, pos = [], 0.
    for a, b in runs:
        head, tail = a == 0, b >= n * .01 - .011; lim = .12 if head else .3 if tail else .4
        if b - a > lim:
            c1, c2 = (0, b - lim) if head else (a + lim, n * .01) if tail else (a + lim * .55, b - lim * .45)
            keep.append((pos, c1)); pos = c2
    keep = [(a, b) for a, b in keep + [(pos, n * .01)] if b - a > .001]
    def m(t):
        o = 0
        for a, b in keep:
            if t < a: return o
            if t <= b: return o + t - a
            o += b - a
        return o
    y = np.concatenate([x[int(a * sr):int(b * sr)] for a, b in keep]).copy(); f = int(.03 * sr); y[:f] *= np.linspace(0, 1, f); y[-f:] *= np.linspace(1, 0, f)
    ch = [(c, m(a), m(b)) for w, a, b in read(P / f'配音/{i}.json')['words'] for c in han(w)]
    if ''.join(c for c, *_ in ch) != han(text): raise Stop(f'第 {i + 1} 段的配音和稿子对不上，请重跑 voice。')
    return y, ch, len(y) / sr


# ---------- 素材 ----------
def spans(f, th=22):
    """按音量找真正在说话的区间（听写时间会偏半秒）。"""
    x = pcm(f, 16000); db = 20 * np.log10(np.sqrt((x[:len(x) // 320 * 320].reshape(-1, 320) ** 2).mean(1)) * 32768 + 1)
    on = db > max(np.percentile(db, 90) - th, 30); sp = []
    for i in np.where(on)[0]:
        t = i * .02
        if sp and t - sp[-1][1] < .16: sp[-1][1] = t + .02
        else: sp.append([t, t + .02])
    return [(round(float(a), 2), round(float(b), 2)) for a, b in sp if b - a > .12]


def steady(f):
    """背景从第几秒开始变（镜头晃、推近、结尾自己转场）。一直没变就返回总长。正常素材背景差不到 1。"""
    x = np.frombuffer(run(FFMPEG, '-v', 'error', '-i', f, '-an', '-vf', 'fps=24,scale=90:160,format=gray', '-f', 'rawvideo', '-'), np.uint8).reshape(-1, 160, 90)[:, :75].astype(np.float32)
    b = np.concatenate([x[:, :, :14], x[:, :, 76:]], 2).reshape(len(x), -1); d = np.abs(b - np.median(b[:96], 0)).mean(1); t = np.arange(len(d)) / 24
    bad = np.where((d > 5) | ((t > 5) & (d > 1.8)))[0]
    return max(float(t[bad[0]]) - .08, 0) if len(bad) else len(d) / 24


def hands(f):
    """画面下半部（手的位置）动得最厉害时和第一帧差多少，用来发现整条没做手势的素材。"""
    x = np.frombuffer(run(FFMPEG, '-v', 'error', '-i', f, '-an', '-vf', 'fps=4,scale=90:160,format=gray', '-f', 'rawvideo', '-'), np.uint8).reshape(-1, 160, 90)[:, 85:].astype(np.float32)
    return float(np.percentile(np.abs(x - x[0]).mean((1, 2)), 85))


def group(sp, words):
    """把说话区间按台词短句分组：第 g 组区间 ↔ 第 g 句（字数和时长最合拍的分法）。区间不够时合并短句。"""
    K, n = len(sp), len(words)
    if not K: return []
    if n > K:  # 两句连着说没停顿：把短句并起来
        words = [list(w) for w in words]
        while len(words) > K:
            j = min(range(len(words) - 1), key=lambda j: words[j][0] + words[j + 1][0]); words[j] = [words[j][0] + words[j + 1][0], words[j][1] + words[j + 1][1]]; del words[j + 1]
        n = K
    rate = sum(b - a for a, b in sp) / sum(w[0] for w in words); best = {(0, 0): (0, [])}
    for g in range(1, n + 1):
        for e in range(g, K - (n - g) + 1):
            c = [(best[(g - 1, s)][0] + math.log((sp[e - 1][1] - sp[s][0]) / (words[g - 1][0] * rate)) ** 2 - .6 * (sp[s][0] - sp[s - 1][1] if s else 0), s) for s in range(g - 1, e) if (g - 1, s) in best]
            v, s = min(c); best[(g, e)] = (v, best[(g - 1, s)][1] + [(sp[s][0], sp[e - 1][1], words[g - 1][1])])
    return best[(n, K)][1]


def units(P, pj, narr):
    """每条素材 → 若干动作（起止、手势、能不能随便用、对应旁白第几句）。"""
    shots = read(ROOT / 'assets/shots.json')['clips']; Q, pins = [], {}; full = ''.join(han(n['t']) for n in narr); at = np.cumsum([0] + [len(han(n['t'])) for n in narr]).tolist()
    for name, lines in pj['shots'].items():
        f = P / f'素材/{name}.mp4'; use = P / f'素材/{name}.hd.mp4'; use = use if use.exists() else f; words = []
        for line, g in zip(lines, shots[name]['gestures']):
            p = full.find(han(line)); pos = p
            for q in phrases(line):
                words.append((len(han(q)), [(q, g, at.index(pos) if p >= 0 and pos in at else None)])); pos += len(han(q))
        end = min(probe(f)['dur'] - .35, 7.65, steady(f)); sp = [s for s in spans(f) if s[0] < end - .2]
        gs = group([(a, min(b, end)) for a, b in sp], words)
        loud = spans(f, 18); gs = [(s, max([y for x, y in loud if s < y <= e] or [e]) if any(w[1].get('only') == 'pinned' for w in ws) else e, ws) for s, e, ws in gs]  # 数一、数二说完手就变，收得紧一点
        whole = []
        for j, (s, e, ws) in enumerate(gs):
            pre, post = gs[j - 1][1] if j else 0, min(gs[j + 1][0], e + .15 if any(w[1].get('only') == 'pinned' for w in ws) else 99) if j + 1 < len(gs) else end
            only = next((w[1]['only'] for w in ws if w[1].get('only')), ''); u = dict(c=str(use), end=end, tag=ws[0][1]['tag'], final=j + 1 == len(gs))
            if len(ws) > 1: whole.append(dict(u, id=f'{name}#{j}整', s=s, e=e, pre=pre, post=post, only=only))  # 几句连着说的：整段可随便用，拆开的只配原句
            cut = np.cumsum([0] + [sum(len(han(z[0])) for z in [w]) for w in ws]) / sum(len(han(w[0])) for w in ws) * (e - s) + s
            for m, w in enumerate(ws):
                n = w[2]
                if n is not None and n < len(narr) and han(narr[n]['t']) == han(w[0]): pins[n] = len(Q)
                Q.append(dict(u, id=f'{name}#{j}' + (f'.{m}' if len(ws) > 1 else ''), s=float(cut[m]), e=float(cut[m + 1]), pre=pre if not m else float(cut[m]), post=post if m + 1 == len(ws) else float(cut[m + 1]), only='pinned' if len(ws) > 1 else only, final=u['final'] and m + 1 == len(ws)))
        Q += whole
    if len([q for q in Q if not q['only']]) < 3: raise Stop('能用的动作太少：素材里几乎没听到说话声，或者素材条数不够。请检查 clips。')
    return Q, pins


def match(Q, pins, N, off):
    tmp = tempfile.mkdtemp(prefix='parents-')
    try: return _match(Q, pins, N, off, tmp)
    except BaseException: shutil.rmtree(tmp, ignore_errors=True); raise  # 解码后的画面有几个 GB，出错也要清掉


def _match(Q, pins, N, off, tmp):
    """逐句配动作（束搜索）：语速接近、同素材连着用、接缝姿势接近、同一手势 15 秒内不重复。"""
    names = list(dict.fromkeys(q['c'] for q in Q))
    if shutil.disk_usage(tmp).free < len(names) * 7e8 + 1e9: raise Stop('磁盘空间不够，请先腾出几个 GB。')
    def dec(c):
        f = os.path.join(tmp, str(names.index(c))); ff('-i', c, '-an', '-vf', f'fps={SRC},scale={W}:{H}:flags=lanczos,format=yuv420p', '-f', 'rawvideo', f)
        return c, np.memmap(f, np.uint8, 'r').reshape(-1, W * H * 3 // 2)
    with ThreadPoolExecutor(2) as ex: raw = dict(ex.map(dec, names))
    small = {c: np.stack([f[:W * H].reshape(H, W)[8::16, 8::16].astype(np.float32).ravel() for f in r]) for c, r in raw.items()}
    fr = lambda q, t: min(max(int(t * SRC + .5), 0), int(q['end'] * SRC), len(raw[q['c']]) - 1)
    A = lambda q, E, S2, t: q['e'] + (t - E) * min(1, max(q['post'] - q['e'] - .06, .02) / max(S2 - E, .01))
    B = lambda q, E, S2, t, s=None: s - (S2 - t) if s is not None and s > q['s'] else q['s'] - (S2 - t) * min(1, max(q['s'] - q['pre'] - .06, 0) / max(S2 - E, .01))
    memo = {}
    def joint(k1, k2, E, S2, s=None):
        key = (k1, k2, round(E, 2), round(s or 0, 2))
        if key not in memo:
            a, b = Q[k1], Q[k2]; best = (1e9, E); E0 = max(E, S2 - .1) if s and s > b['s'] else E
            for t in np.arange(E0, S2 + .001, 1 / FPS):
                d = np.abs(small[a['c']][fr(a, A(a, E, S2, t))] - small[b['c']][fr(b, B(b, E, S2, t, s))]).mean()
                if d < best[0]: best = (d, t)
            memo[key] = best
        return memo[key]
    follow = lambda a, b: b == a + 1 and Q[a]['c'] == Q[b]['c']; beam = [(0, [], {})]
    for n, p in enumerate(N):
        d = p['e'] - p['s']; nxt = []
        cand = [pins[n]] if n in pins else [k for k, q in enumerate(Q) if q['only'] != 'pinned' and (q['only'] != 'negative' or NEG.search(p['t']))]
        for cost, hist, used in beam:
            for k in cand:
                q = Q[k]; fol = hist and follow(hist[-1][0], k); opts = [q['s']]
                if not fol and n not in pins and (q['e'] - q['s']) / d > 1.3: opts.append(q['e'] - 1.2 * d)
                for s in opts:
                    r = math.log((q['e'] - s) / d); c = cost
                    if n not in pins: c += 9 * r * r + (14 * (abs(r) - .34) if abs(r) > .34 else 0) + (.3 if s > q['s'] else 0)
                    if k in used: c += .5 + max(0, 4 * (1 - (p['s'] - used[k]) / 18)) + (6 if p['s'] - used[k] < 7 and n not in pins else 0)  # 同一个动作 7 秒内别再来
                    if n == len(N) - 1 and not q['final']: c += 12  # 最后一句说完要能停住
                    if n not in pins:
                        for m in range(n - 1, -1, -1):
                            if p['s'] - N[m]['e'] > 15: break
                            if Q[hist[m][0]]['tag'] == q['tag']: c += 0 if m == n - 1 and fol else 2.5; break
                    if hist and not fol: dd = joint(hist[-1][0], k, N[n - 1]['e'], p['s'], s)[0]; c += 2 + dd * .12 + max(0, dd - 11) * 1.2
                    nxt.append((c, hist + [(k, s)], {**used, k: p['e']}))
        seen, beam = set(), []
        for x in sorted(nxt, key=lambda x: x[0]):
            z = tuple(k for k, _ in x[1][-3:])
            if z not in seen: seen.add(z); beam.append(x)
            if len(beam) >= 200: break
    ss = [s for _, s in beam[0][1]]; hs = [k for k, _ in beam[0][1]]; nf = round(off * FPS); plan = [None] * nf; seams = []
    def put(f, q, t): plan[f] = [(q['c'], fr(q, t), 1.)]
    for n, p in enumerate(N):
        q = Q[hs[n]]
        for f in range(math.ceil(p['s'] * FPS), min(math.floor(p['e'] * FPS) + 1, nf)): put(f, q, ss[n] + (f / FPS - p['s']) / (p['e'] - p['s']) * (q['e'] - ss[n]))
    for n in range(len(N) + 1):
        E = N[n - 1]['e'] if n else 0; S2 = N[n]['s'] if n < len(N) else off; a = Q[hs[n - 1]] if n else None; b = Q[hs[n]] if n < len(N) else None
        fs = [f for f in range(math.floor(E * FPS), min(math.ceil(S2 * FPS) + 1, nf)) if plan[f] is None]
        if a and b and follow(hs[n - 1], hs[n]):
            for f in fs: put(f, a, a['e'] + (f / FPS - E) / max(S2 - E, .01) * (ss[n] - a['e']))
        elif a and b:
            dd, tc = joint(hs[n - 1], hs[n], E, S2, ss[n]); seams.append((round(float(tc), 2), round(float(dd), 1)))
            for f in fs: put(f, a, A(a, E, S2, f / FPS)) if f / FPS < tc else put(f, b, B(b, E, S2, f / FPS, ss[n]))
            for g, w in () if dd > 14 else zip(range(-3, 3), (1 / 7, 2 / 7, 3 / 7, 4 / 7, 5 / 7, 6 / 7)):
                f = round(tc * FPS) + g
                if 0 <= f < nf: t = f / FPS; plan[f] = [(a['c'], fr(a, A(a, E, S2, max(t, E))), 1 - w), (b['c'], fr(b, B(b, E, S2, min(t, S2), ss[n])), w)]
        else:
            for f in fs: put(f, a, A(a, E, S2, f / FPS)) if a else put(f, b, B(b, 0, S2, f / FPS, ss[n]))
    for f in range(nf): plan[f] = plan[f] or plan[f - 1]
    v = [(Q[k]['e'] - s) / (p['e'] - p['s']) for k, s, p in zip(hs, ss, N)]
    odd = [f'{p["s"]:.0f}秒“{p["t"]}”{"快" if x > 1.6 else "慢"}（{Q[k]["id"].split("#")[0]}）' for p, k, x in zip(N, hs, v) if x > 1.6 or x < .62]
    rep = {'快慢不合的句子': odd, '每句': [[round(p['s'], 1), p['t'], Q[k]['id'], Q[k]['tag'], round(x, 2)] for p, k, x in zip(N, hs, v)], '换素材次数': len(seams), '接缝最明显': sorted(seams, key=lambda x: -x[1])[:5], '动得过快的句数': sum(x > 1.6 for x in v), '动得过慢的句数': sum(x < .62 for x in v)}
    return raw, plan, tmp, rep


def still(r, end):
    """封面用哪一帧：手抬起来、又停得稳的那一刻。"""
    z = np.stack([f[:W * H].reshape(H, W)[8::16, 8::16].astype(np.float32) for f in r[:int(end * SRC)]]); low = z[:, z.shape[1] // 2:]
    move = np.array([np.abs(z[min(i + 2, len(z) - 1)] - z[max(i - 2, 0)]).mean() for i in range(len(z))]); up = np.abs(low - low[-1]).mean((1, 2)); score = move * 2 - np.minimum(up, 25) * .8
    return int(np.argmin(score[6:-6])) + 6


def morph(A8, B8, w):
    """接缝：两帧按光流各走一段再混合，避免叠影。"""
    a, b = (cv2.cvtColor(np.asarray(x).reshape(H * 3 // 2, W), cv2.COLOR_YUV2BGR_I420) for x in (A8, B8))
    ga, gb = (cv2.resize(cv2.cvtColor(x, cv2.COLOR_BGR2GRAY), (W // 2, H // 2), interpolation=cv2.INTER_AREA) for x in (a, b))
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    def warp(img, g1, g2, k):
        fl = cv2.resize(cv2.GaussianBlur(dis.calc(g1, g2, None), (0, 0), 6), (W, H)) * 2 * k
        return cv2.remap(img, gx - fl[..., 0], gy - fl[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    m = min(max((w - .5) * 2.4 + .5, 0), 1)
    return cv2.cvtColor((warp(a, ga, gb, w) * (1 - m) + warp(b, gb, ga, 1 - w) * m).round().clip(0, 255).astype(np.uint8), cv2.COLOR_BGR2YUV_I420).ravel()


# ---------- 清晰度 ----------
def sharpen(f):
    """720p 素材放大到 1080p。新版 macOS 用系统自带 AI 超分，其余用普通放大加轻度锐化。"""
    out = f.with_name(f.stem + '.hd.mp4')
    if out.exists() and out.stat().st_mtime > f.stat().st_mtime: return out
    p = probe(f); tmp = out.with_name(out.stem + '.tmp.mp4'); post = 'unsharp=5:5:0.6:5:5:0,format=yuv420p'; tool = None
    if sys.platform == 'darwin' and (p['w'], p['h']) == (720, 1280) and shutil.which('swiftc'):
        tool = Path(tempfile.gettempdir()) / 'parents_upscale'; src = ROOT / 'scripts/upscale_mac.swift'
        if (not tool.exists() or tool.stat().st_mtime < src.stat().st_mtime) and subprocess.run(['swiftc', '-O', str(src), '-o', str(tool)], capture_output=True).returncode: tool = None
    if tool:
        a = subprocess.Popen([FFMPEG, '-v', 'error', '-i', str(f), '-an', '-vf', f'fps={SRC},scale=720:1280:out_color_matrix=bt709,format=nv12', '-f', 'rawvideo', '-'], stdout=subprocess.PIPE)
        b = subprocess.Popen([str(tool), '720', '1280'], stdin=a.stdout, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL); a.stdout.close()
        c = subprocess.run([FFMPEG, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'nv12', '-s', '1080x1920', '-r', str(SRC), *COLOR, '-i', '-', '-vf', post, '-c:v', 'libx264', '-crf', '14', '-preset', 'veryfast', *COLOR, str(tmp)], stdin=b.stdout, capture_output=True)
        if a.wait() == 0 and b.wait() == 0 and c.returncode == 0 and abs(probe(tmp)['dur'] - p['dur']) < .3: os.replace(tmp, out); return out
    ff('-i', f, '-an', '-vf', f'fps={SRC},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos:out_color_matrix=bt709,crop={W}:{H},{post}', '-c:v', 'libx264', '-crf', 14, '-preset', 'veryfast', *COLOR, tmp)
    os.replace(tmp, out); return out


# ---------- 总装 ----------
def layout(P, pj):
    """旁白时间轴：每句的起止（全片时间）、每个字的时间、整条声音。"""
    segs = pj['segments']; N, chars, ys, off, ends = [], [], [], 0., []
    for i, text in enumerate(segs):
        y, ch, L = tighten(P, i, text); total = round((L + (GAP if i < len(segs) - 1 else 1.)) * FPS) / FPS; k = 0
        for q in phrases(text): n = len(han(q)); N.append(dict(t=q, s=off + ch[k][1], e=off + max(ch[k + n - 1][2], ch[k][1] + .15), seg=i, i=len(chars) + k)); k += n
        chars += [(c, off + a, off + b) for c, a, b in ch]; ys.append(np.concatenate([y, np.zeros(max(0, round(total * 48000) - len(y)), '<f4')])); off += total; ends.append(off)
    for a, b in zip(N, N[1:]): a['e'] = min(a['e'], b['s'] - .02)
    return N, chars, np.concatenate(ys), off, ends


def overlays(pj, N, chars, off):
    full = ''.join(c for c, *_ in chars); out = []; shown = pj.get('display', {}); hl = pj.get('highlight', [])
    def at(word, what):
        k = full.find(han(word))
        if k < 0 or not han(word): raise Stop(f'{what}里的“{word}”在稿子里找不到，要一字不差。')
        return k
    for n, p in enumerate(N):
        t = p['t']
        for a, b in shown.items(): t = t.replace(a, b)
        out.append((max(p['s'] - .05, 0), min(p['e'] + .27, N[n + 1]['s'] - .05 if n + 1 < len(N) else off), D.subtitle(t, hl)))
    for c in pj.get('cards', []):
        a = at(c['from'], '卡片'); b = at(c.get('to') or c['from'], '卡片') + len(han(c.get('to') or c['from'])) - 1
        out.append((max(chars[a][1] - .08, 0), max(min(chars[b][2] + .5, next((p['s'] for p in N if p['s'] >= chars[b][2] - .01), off) - .05), chars[b][2]), D.card(c)))
    if pj.get('titleBar'): out.append((0, off, D.title(pj['titleBar'])))
    return out


def picture(raw, x):
    """排片里的一格 → 一帧画面。"""
    return np.array(raw[x[0][0]][x[0][1]]) if len(x) == 1 else np.array(morph(raw[x[0][0]][x[0][1]], raw[x[1][0]][x[1][1]], x[1][2]))


def arrange(P, pj, N, off):
    for n in pj['shots']: sharpen(P / f'素材/{n}.mp4')
    print('正在逐句配动作……', flush=True); Q, pins = units(P, pj, N); raw, plan, tmp, rep = match(Q, pins, N, off)
    rep['说原句的画面'] = f'{len(pins)} 句'; write(P / '排片报告.json', rep); return Q, raw, plan, tmp, rep


def encoder(out, *a): return subprocess.Popen([FFMPEG, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', f'{W}x{H}', '-r', str(FPS), *COLOR, '-i', '-', *a, *COLOR, str(out)], stdin=subprocess.PIPE)


def ready(P, pj):
    need = [n for n in pj['shots'] if not (P / f'素材/{n}.mp4').exists()]
    if need: raise Stop('还缺素材：' + '、'.join(need))


# ---------- 对口型（可选） ----------
def lip_key(P, pj):
    """配音和素材的内容都没变，做过的口型才能接着用。"""
    s = hashlib.sha256(json.dumps([[read(P / f'配音/{i}.json')['key'] for i in range(len(pj['segments']))], pj['shots']], ensure_ascii=False).encode())
    for f in [P / f'配音/{i}.wav' for i in range(len(pj['segments']))] + [P / f'素材/{n}.mp4' for n in pj['shots']]: s.update(hashlib.sha256(f.read_bytes()).digest())
    return s.hexdigest()[:12]


def film_key(P, pj):
    """这一版成片用到的全部东西。任何一样变了，旧成片就算过期。"""
    k = lip_key(P, pj); return hashlib.sha256(json.dumps([k, pj, len(list((P / '口型' / k).glob('[0-9].mp4')))], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def lip_cut(ends, most=45):
    """按段落切成几块，每块不超过 45 秒：一块失败只重做一块。返回每块的起止帧。"""
    out, a, last = [], 0., 0.
    for e in ends:
        if e - a > most and last - a >= 3: out.append((a, last)); a = last
        last = e
    if ends[-1] - a < 3 and out: a = out.pop()[0]
    return [(round(x * FPS), round(y * FPS)) for x, y in out + [(a, ends[-1])]]


def lip_base(P, pj):
    """排好的画面先不加字，按块存成视频和声音，交给对口型。"""
    ready(P, pj); N, _, y, off, ends = layout(P, pj); d = P / '口型' / lip_key(P, pj); d.mkdir(parents=True, exist_ok=True); cuts = lip_cut(ends)
    if all((d / f'{i}.底板.mp4').exists() and (d / f'{i}.wav').exists() for i in range(len(cuts))): return d, cuts
    _, raw, plan, tmp, _ = arrange(P, pj, N, off)
    try:
        for i, (a, b) in enumerate(cuts):
            part = d / f'{i}.tmp.mp4'; e = encoder(part, '-an', '-c:v', 'libx264', '-crf', '16', '-preset', 'veryfast', '-pix_fmt', 'yuv420p')
            for x in plan[a:b]: e.stdin.write(picture(raw, x).tobytes())
            e.stdin.close()
            if e.wait(): raise Stop('底板合成失败。')
            f = d / f'{i}.f32'; y[a * 48000 // FPS:b * 48000 // FPS].astype('<f4').tofile(f); ff('-f', 'f32le', '-ar', 48000, '-ac', 1, '-i', f, d / f'{i}.wav'); f.unlink(); os.replace(part, d / f'{i}.底板.mp4')
    finally: raw.clear(); shutil.rmtree(tmp, ignore_errors=True)
    return d, cuts


def lip_frames(P, pj, ends):
    """做好的口型画面，逐帧读出；没做、没做全或已过期就返回 None。"""
    d = P / '口型' / lip_key(P, pj); cuts = lip_cut(ends)
    if not all((d / f'{i}.mp4').exists() for i in range(len(cuts))): return None
    def go():
        for i, (a, b) in enumerate(cuts):
            p = subprocess.Popen([FFMPEG, '-v', 'error', '-i', str(d / f'{i}.mp4'), '-an', '-vf', f'fps={FPS},scale={W}:{H}:flags=lanczos:out_color_matrix=bt709,format=yuv420p', '-f', 'rawvideo', '-'], stdout=subprocess.PIPE); last = None
            for _ in range(b - a):
                z = p.stdout.read(W * H * 3 // 2) if p else b''
                if len(z) == W * H * 3 // 2: last = z
                if last is None: raise Stop(f'第 {i + 1} 块口型视频打不开，删掉它再跑 lipsync。')
                yield np.frombuffer(last, np.uint8).copy()
            p.stdout.close(); p.kill(); p.wait()
    return go()


def make(P):
    pj = read(P / 'project.json'); ready(P, pj)
    D.check(pj); N, chars, y, off, ends = layout(P, pj); ov = overlays(pj, N, chars, off); lips = lip_frames(P, pj, ends); key = film_key(P, pj)
    if not lips and any((P / '口型').glob('*/[0-9].mp4')): print('提醒：以前做过的口型和现在的配音、画面对不上了，这一版不带口型。要的话重跑 lipsync，会重新收费。')
    print(f'旁白 {off:.0f} 秒，{len(N)} 句。' + ('用对过口型的画面。' if lips else ''), flush=True)
    Q, raw, plan, tmp, rep = arrange(P, pj, N, off)
    try:
        y.astype('<f4').tofile(P / '旁白.raw'); wav = P / '旁白.wav'; ff('-f', 'f32le', '-ar', 48000, '-ac', 1, '-i', P / '旁白.raw', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-ar', 48000, wav); (P / '旁白.raw').unlink()
        out = P / '成片.mp4'; part = P / '成片.tmp.mp4'; print('正在合成……', flush=True); ov = [(round(a * FPS), round(b * FPS), im) for a, b, im in ov]
        e = encoder(part, '-i', str(wav), '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-crf', '19', '-maxrate', '6M', '-bufsize', '12M', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart')
        seam = [[min(max(round(t * FPS) + d, 0), len(plan) - 1) for d in (-8, -3, -1, 1, 3, 8)] for t, _ in rep['接缝最明显'][:3]]
        look = sorted({round(k * (len(plan) - 1) / 9) for k in range(10)} | {(a + b) // 2 for a, b, _ in ov[len(N):len(N) + len(pj['cards'])]}); keep = dict.fromkeys(look + sum(seam, []))
        for f, x in enumerate(plan):
            fr = next(lips) if lips else picture(raw, x)
            for a, b, im in ov:
                if a <= f < b: D.blend(fr, im)
            if f in keep: keep[f] = cv2.resize(cv2.cvtColor(fr.reshape(H * 3 // 2, W), cv2.COLOR_YUV2BGR_I420), (360, 640), interpolation=cv2.INTER_AREA)
            e.stdin.write(fr.tobytes())
        e.stdin.close()
        if e.wait(): raise Stop('合成失败。')
        os.replace(part, out); cv = pj['cover']; q = Q[0]; k = min(int(cv['at'] * SRC), len(raw[q['c']]) - 1) if 'at' in cv else still(raw[q['c']], q['end'])
        D.cover(np.asarray(raw[q['c']][k]), cv, P / '封面.jpg')
    finally: raw.clear(); shutil.rmtree(tmp, ignore_errors=True)
    tile(P / '抽查.jpg', [cv2.imdecode(np.fromfile(str(P / '封面.jpg'), np.uint8), 1)] + [keep[f] for f in look], 5, 240)  # 第一格是封面。图小一点，AI 看一次省一半多 token
    if seam: tile(P / '接缝.jpg', [keep[f] for s in seam for f in s], 6, 200)
    write(P / '成片.json', dict(key=key)); return out, off, rep


def tile(dst, ims, col, w):
    ims = [cv2.resize(i, (w, w * 16 // 9), interpolation=cv2.INTER_AREA) for i in ims]; ims = ims + [np.zeros_like(ims[0])] * (-len(ims) % col); cv2.imencode('.jpg', np.vstack([np.hstack(ims[i:i + col]) for i in range(0, len(ims), col)]))[1].tofile(str(dst))


def sheet(f, dst, n):
    """把视频均匀抽 n 帧拼成一张图，给 AI 或人检查。"""
    d = probe(f)['dur']; col = 4 if n > 8 else n
    ff('-i', f, '-vf', f'fps={n / max(d - .1, 1):.5f},scale=360:-2,tile={col}x{math.ceil(n / col)}', '-frames:v', 1, '-q:v', 3, dst)
