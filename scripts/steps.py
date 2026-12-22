"""每一步的实现，由 et.py 调用。"""
import difflib, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import bailian
from common import HOME, ROOT, WORK, Stop, config, config_add, ff, get_key, han, only_one, phrases, probe, project, read, save_key, update, write

# 类型: 每分钟字数
TYPES = {'实用清单': 295, '观念扭转': 300, '人生忠告': 230, '故事': 295, '提醒避坑': 275}
VOICES, FACES, SHOTS = (read(ROOT / f'assets/{n}.json') for n in ('voices', 'faces', 'shots'))
h = lambda *a: hashlib.sha256(json.dumps(a, ensure_ascii=False).encode()).hexdigest()[:16]


# ---------- 首次设置 ----------
def set_key(key, workspace=''):
    old = read(HOME / 'key.json'); save_key(key, workspace)
    try: json.load(bailian.post('/services/audio/tts/customization', {'model': 'voice-enrollment', 'input': {'action': 'list_voice', 'page_index': 0, 'page_size': 1}}))  # 免费，只看密钥能不能用
    except Stop:
        if old: save_key(old['key'], old.get('workspace', ''))
        else: (HOME / 'key.json').unlink(missing_ok=True)
        raise


def add_voice(name, gender, prompt, desc=''):
    """造一个声音并录一段试听；造过的直接返回，缺试听就补上。"""
    v = next((v for v in config().get('voices', []) if v['prompt'] == prompt), None)
    if not v:
        f = HOME / f'声音/{uuid.uuid4().hex[:8]}.wav'; f.parent.mkdir(parents=True, exist_ok=True)
        v = dict(id=bailian.make_voice(prompt, VOICES['audition']), name=name, gender=gender, desc=desc or prompt[:40], prompt=prompt, sample=str(f)); config_add('voices', [v])  # 先记下，试听失败也不会重复造
    if not Path(v['sample']).exists(): bailian.speak(VOICES['audition'], v['id'], VOICES['instruction']['观念扭转'], 1.15, v['sample'])
    return v


def preset_sample(n): return ROOT / f'assets/voices/{n}.mp3'


def looks():
    """可选的长相：自带四种 + 跟 AI 描述出来的。每种一段画图提示词，哪家的生图都能用。"""
    out = {}
    for n, f in {**FACES['presets'], **config().get('looks', {})}.items(): out[n] = dict(f, prompt=FACES['frame'].format(who=f['who'], room=f['room']))
    return out


def check_face(im):
    """形象图合不合格：一张脸、位置大小合适，头顶和胸前留得出放字的地方。手要人看。"""
    import cv2, numpy as np
    g = cv2.cvtColor(np.asarray(im.resize((540, 960))), cv2.COLOR_RGB2GRAY)
    r, _, q = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_alt.xml').detectMultiScale3(g, scaleFactor=1.05, minNeighbors=4, minSize=(60, 60), outputRejectLevels=True)
    fs = [f for f, v in zip(r, np.ravel(q)) if v > 15]
    if not len(fs): return ['没认出正对镜头的脸']
    x, y, w, hh = max(fs, key=lambda f: f[2]); bad = []; cx, cy, z = (x + w / 2) / 540, (y + hh / 2) / 960, w / 540
    if sum(f[2] > w * .6 for f in fs) > 1: bad.append('画面里不止一张脸')
    if not .38 < cx < .62: bad.append('人没在正中间')
    if z > .52 or cy > .42: bad.append('人太近或太靠下，胸前放不下字，手也容易出画')
    if z < .27: bad.append('人太远，脸太小')
    if cy < .22: bad.append('头顶没留空，标题会压住脸')
    return bad


def add_face(data, look):
    from PIL import Image, ImageOps
    import io
    k = looks().get(look)
    if not k: raise Stop('没有这种长相，先选一个。')
    try: im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert('RGB')
    except Exception: raise Stop('这不是能打开的图片，请用 PNG 或 JPG。')
    if im.height < im.width * 1.45: raise Stop('这张是横的或方的。画的时候比例选 9:16（竖屏），再画一张。')
    if im.width < 700: raise Stop(f'图太小（宽 {im.width}），请下载原图，不要截屏或存缩略图。')
    im = ImageOps.fit(im, (1080, 1920)); bad = check_face(im); d = HOME / '形象'; d.mkdir(parents=True, exist_ok=True); f = d / f'{uuid.uuid4().hex[:8]}.png'; im.save(f)
    config_add('faces', [dict(id=f.stem, name=look, gender=k['gender'], en=k['en'], file=str(f), bad=bad)]); return f, bad


def pick(kind, i):
    x = next((x for x in reversed(config().get(kind + 's', [])) if i in (x['id'], x['name'])), None)
    if not x: raise Stop('没找到这一项。运行 status 看现在有哪些。')
    config(**{kind: x})


def setup_state():
    c = config()
    try: get_key(); key = True
    except Stop: key = False
    return dict(key=key, voice=(c.get('voice') or {}).get('name'), face=(c.get('face') or {}).get('name'), flow=bool(c.get('flow')), same=(c.get('voice') or {}).get('gender') == (c.get('face') or {}).get('gender'))


def setup_left(s=None):
    s = s or setup_state(); L = [n for k, n in (('key', '填百炼密钥（key）'), ('voice', '选声音（voices）'), ('flow', '登录 Flow（flow-login）'), ('face', '做老师的形象（face-draw）')) if not s[k]]
    return L or ([] if s['same'] else ['声音和形象性别不一致，重选一个'])


# ---------- 一条视频 ----------
def shape(pj):
    """project.json 是 AI 手写的，先查该有的都有、类型对不对，再往下走。"""
    if not isinstance(pj, dict): return ['最外层要是 { }']
    text = lambda x: isinstance(x, str); texts = lambda x: isinstance(x, list) and all(map(text, x)); bad = []
    def need(k, ok, what):
        if not ok(pj.get(k)): bad.append(f'{k} 要是{what}')
    need('title', text, '一句文字'); need('type', lambda x: text(x) and x in TYPES, '五类之一：' + '、'.join(TYPES)); need('segments', texts, '一组文字'); need('titleBar', text, '一句文字'); need('highlight', texts, '一组文字')
    need('shots', lambda x: isinstance(x, dict) and all(map(texts, x.values())), '“名字: [三句话]”'); need('display', lambda x: isinstance(x, dict) and all(map(text, x.values())), '“念的字: 显示的字”')
    need('cover', lambda x: isinstance(x, dict) and texts(x.get('lines')) and text(x.get('badge', '')) and isinstance(x.get('at', 0), (int, float)), '{"lines": [两三行], "badge": "角标"}')
    need('cards', lambda x: isinstance(x, list) and all(isinstance(c, dict) and all(map(text, c.values())) and c.get('from') and (c.get('title') or c.get('text')) for c in x), '一组卡片，每张都要有 from，以及 title 或 text，全是文字')
    for k in ('voice', 'face'): need(k, lambda x: isinstance(x, dict) and text(x.get('gender')) and text(x.get('id' if k == 'voice' else 'en')), '新建时自动写好的内容，不要改')
    return bad


def open_project(P):
    try: pj = json.loads((P / 'project.json').read_text('utf-8-sig'))
    except ValueError as e: raise Stop(f'project.json 第 {getattr(e, "lineno", "?")} 行附近格式不对（多半是少了逗号或引号），改好再来。')
    bad = shape(pj)
    if bad: raise Stop('project.json 要改：\n- ' + '\n- '.join(bad))
    return pj


def load(a): P = project(getattr(a, 'project', None)); return P, open_project(P)


def busy(P, what): return only_one(P / f'.{what}.lock', 0, f'这条视频的 {what} 正在另一条命令里跑，等它做完，不要重复开。')


def do_new(a):
    if setup_left(): raise Stop('首次设置还没做完：' + '、'.join(setup_left()) + '。')
    c = config(); P = WORK / f"{time.strftime('%Y-%m-%d')}-{re.sub(r'[^\w\u4e00-\u9fff]+', '', a.title)[:20] or 'video'}"
    if P.exists(): raise Stop(f'已经有这个项目了：{P}')
    P.mkdir(parents=True); shutil.copy(c['face']['file'], P / '首帧.png')
    write(P / 'project.json', dict(title=a.title, type=a.type, voice={k: c['voice'][k] for k in ('id', 'name', 'gender')}, face={k: c['face'][k] for k in ('name', 'gender', 'en')},
                                   segments=[], shots={}, cards=[], titleBar='', cover=dict(lines=[], badge=''), highlight=[], display={})); config(project=str(P))
    print(f'已建好：{P}\n下一步：把稿子写进 project.json（格式见 references/project.md），然后运行 check。')


def problems(pj):
    bad, warn = [], []; seg = pj['segments']; full = ''.join(map(han, seg)); n = len(full)
    if not n: return ['还没有稿子（segments 是空的）'], []
    if re.search(r'[0-9A-Za-z%％]', ''.join(seg)): bad.append('稿子里有数字或字母。写成念出来的汉字（二零二五年、百分之三十、微信），要显示成数字的放 display')
    for i, s in enumerate(seg):
        if len(han(s)) > 160: bad.append(f'第 {i + 1} 段有 {len(han(s))} 字，拆成两段（每段不超过 160 字）')
        for q in phrases(s):
            if len(han(q)) > 14: bad.append(f'一句字幕太长（{len(han(q))} 字）：“{q}”。改短、加逗号，或在该断的地方加“|”（只断字幕，不影响念），不超过 14 字')
    if not 280 <= n <= 460 and len(pj['shots']) < 5: warn.append(f'全文 {n} 字，短版（4 条画面）建议 300–450 字')
    elif n > 660: warn.append(f'全文 {n} 字，长版（5 条画面）建议 450–650 字')
    k = len(pj['shots']); sec = n / TYPES[pj['type']] * 60
    if set(pj['shots']) - set(SHOTS['clips']): bad.append('shots 的名字只能是：' + '、'.join(SHOTS['clips']))
    if k not in (4, 5): bad.append('shots 要 4 条（开场、着急、数数或讲理、收尾），长稿可以 5 条')
    if sec > 34 * max(k, 1): warn.append(f'预计 {sec:.0f} 秒，{k} 条素材反复用会看腻，建议删短，或 5 条全用')
    for name, L in pj['shots'].items():
        if name not in SHOTS['clips']: continue
        if len(L) != 3: bad.append(f'“{name}”要正好 3 句')
        t = sum(len(han(x)) for x in L)
        if not 18 <= t <= 34: bad.append(f'“{name}”三句共 {t} 字，要 18–34 字，8 秒才说得完又不空')
        for x in L:
            if han(x) not in full: bad.append(f'“{name}”里的“{x}”和稿子不一样，要从稿子里一字不差地抄')
            if len(han(x)) < 4: bad.append(f'“{name}”里的“{x}”太短，至少 4 个字')
    for c in pj['cards']:
        for w in filter(None, (c.get('from'), c.get('to'))):
            if full.count(han(w)) != 1: bad.append(f'卡片里的“{w}”在稿子里出现 {full.count(han(w))} 次，要正好 1 次，写长一点')
        if c.get('from') and c.get('to') and full.find(han(c['to'])) < full.find(han(c['from'])): bad.append(f'卡片“{c.get("title")}”的 to 在 from 前面')
        if len(c.get('title', '')) > 14 or len(c.get('text', '')) > 16: bad.append(f'卡片“{c.get("title")}”字太多：title 不超过 14 字，text 不超过 16 字')
    if len(pj['cards']) > 7: warn.append('卡片超过 7 张，老人看不过来')
    for w in pj['highlight']:
        if not any(w in q for s in seg for q in phrases(s)): warn.append(f'标黄的“{w}”没有落在同一句字幕里，不会生效')
    cv = pj['cover']
    if not 2 <= len(cv['lines']) <= 3 or any(len(x) > 9 for x in cv['lines']): bad.append('封面要 2–3 行，每行不超过 9 字')
    if not pj['titleBar'] or len(pj['titleBar']) > 16: bad.append('titleBar（全程标题条）要写，不超过 16 字')
    return bad, warn


def do_check(a):
    P, pj = load(a); bad, warn = problems(pj); n = sum(len(han(s)) for s in pj['segments']); print(f'{n} 字，预计 {n / TYPES[pj["type"]] * 60:.0f} 秒；{len(pj["shots"])} 条素材，约 {len(pj["shots"]) * 10} 点')
    for x in warn: print('提醒：' + x)
    write(P / '稿子.json', pj['segments']); print('—— 像不像人话 ——', flush=True); r = subprocess.run([sys.executable, str(ROOT / 'scripts/script_stats.py'), str(P / '稿子.json'), pj['type']], env={**os.environ, 'PYTHONUTF8': '1'}).returncode
    if bad: raise Stop('要改：\n- ' + '\n- '.join(bad))
    if r: raise Stop('像不像人话那一项没跑成，看上面的报错。')
    print('体检通过。下一步：把全文给用户看，请他定稿（他在对话里说可以，你再运行 approve）。')


sig = lambda pj: h(pj['segments'], pj['shots'])


def do_approve(a):
    P, pj = load(a); bad, _ = problems(pj)
    if bad: raise Stop('稿子体检还没过，先运行 check。')
    write(P / '定稿.json', dict(sig=sig(pj), at=time.strftime('%Y-%m-%d %H:%M:%S'))); print('已定稿。下一步：voice 和 shoot 可以同时跑。')


approved = lambda P, pj: (read(P / '定稿.json') or {}).get('sig') == sig(pj)


def need_ok(P, pj):
    if not approved(P, pj): raise Stop('稿子还没定稿，或定稿后又改过。先请用户确认。')


def vkey(pj, i): return h(pj['segments'][i], pj['voice']['id'], pj['type'], pj.get('instruction'))


def voice_ready(P, pj): return bool(pj['segments']) and all((read(P / f'配音/{i}.json') or {}).get('key') == vkey(pj, i) and (P / f'配音/{i}.wav').exists() for i in range(len(pj['segments'])))


def diff(a, b):
    """听写和稿子不同的地方。同音字也会列出来，由人判断。"""
    return [f'“{a[max(i1 - 2, 0):i2 + 2]}”听成“{b[max(j1 - 2, 0):j2 + 2]}”' for t, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, False).get_opcodes() if t != 'equal']


def do_voice(a):
    P, pj = load(a); need_ok(P, pj)
    with busy(P, 'voice'): make_voice_track(a, P, pj)


def make_voice_track(a, P, pj):
    (P / '配音').mkdir(exist_ok=True); cpm = TYPES[pj['type']]; ins = pj.get('instruction') or VOICES['instruction'][pj['type']]; c = config(); rates = c.get('rates', {}); rk = pj['voice']['id'] + pj['type']
    def one(i, rate):
        t = pj['segments'][i]; f = P / f'配音/{i}.wav'; tmp = f.with_name(f'{i}.tmp.wav'); w = bailian.speak(t.replace('|', ''), pj['voice']['id'], ins, rate, tmp)
        if ''.join(han(x[0]) for x in w) != han(t): raise Stop(f'第 {i + 1} 段返回的字和稿子对不上，重跑一次 voice。')
        os.replace(tmp, f); write(P / f'配音/{i}.json', dict(key=vkey(pj, i), rate=rate, words=w)); (P / f'配音/{i}.听写.json').unlink(missing_ok=True)
        import film; _, _, L = film.tighten(P, i, t); return i, rate, len(han(t)) / L * 60
    todo = [i for i in range(len(pj['segments'])) if i + 1 in a.redo or not (P / f'配音/{i}.wav').exists() or (read(P / f'配音/{i}.json') or {}).get('key') != vkey(pj, i)]
    if todo:
        r = rates.get(rk, 1.15)
        if rk not in rates: k = max(todo, key=lambda i: len(han(pj['segments'][i]))); r = min(max(r * cpm / one(k, r)[2], .8), 1.45); rates[rk] = round(r, 2); config(rates=rates)  # 用最长一段先量出这个音色的语速
        with ThreadPoolExecutor(3) as ex:
            got = list(ex.map(lambda i: one(i, r), todo)); off = [(i, min(max(q * cpm / v, .8), 1.45)) for i, q, v in got if abs(v / cpm - 1) > .13]; list(ex.map(lambda x: one(*x), off))
    with tempfile.TemporaryDirectory() as td:
        def hear(i):
            f = P / f'配音/{i}.听写.json'; t = read(f)
            if t is None: t = bailian.transcribe(P / f'配音/{i}.wav', Path(td) / f'{i}.wav'); write(f, t)
            same = lambda s: re.sub('[她它]', '他', re.sub('(?<=.)儿(?!子|女|媳|孙|童)', '', han(s)))  # 听写分不出他和她，儿化也时有时无
            return diff(same(pj['segments'][i]), same(t))
        with ThreadPoolExecutor(6) as ex: bad = list(ex.map(hear, range(len(pj['segments']))))
    wav = [P / f'配音/{i}.wav' for i in range(len(pj['segments']))]; ff(*[x for w in wav for x in ('-i', w)], '-filter_complex', ''.join(f'[{i}:a]' for i in range(len(wav))) + f'concat=n={len(wav)}:v=0:a=1', '-q:a', 3, P / '旁白试听.mp3')
    print('旁白好了：' + str(P / '旁白试听.mp3'))
    for i, b in enumerate(bad):
        if b: print(f'第 {i + 1} 段听写有出入（同音字不算错，读音真错了才改）：' + '；'.join(b))
    if not any(bad): print('听写和稿子逐字核对：全部一致。'); return
    print('真读错的：换个说法或同音字重写那一句，重新定稿后再跑 voice；只是语气不好：voice --redo 段号。')


def prompt_for(pj, name):
    s = SHOTS; f = pj['gender'] if 'gender' in pj else pj['face']['gender']; w = dict(he='she', him='her', his='her', He='She') if f == '女' else dict(he='he', him='him', his='his', He='He')
    body = ' '.join(o + g['en'].format(**w) + f': "{re.sub(r"[。！？]*$", "", x.replace("|", ""))}。"' for o, g, x in zip(s['ordinal'], s['clips'][name]['gestures'], pj['shots'][name]))
    return s['head'].format(person=pj['face']['en'], **w) + body + s['tail'].format(**w)


def do_flow(a):
    P, pj = load(a); need_ok(P, pj); (P / '素材').mkdir(exist_ok=True)
    (P / 'Flow粘贴单.md').write_text('# Flow 粘贴单\n首帧图：首帧.png。每条都用它当“开始帧”。设置：视频、帧、9:16、Veo 3.1 Lite、x1。\n\n' + '\n\n'.join(f'## {n}\n```\n{prompt_for(pj, n)}\n```' for n in pj['shots']), 'utf-8')
    print(f'粘贴单好了：{P / "Flow粘贴单.md"}（自动操作不能用时才需要它）。先做“{next(iter(pj["shots"]))}”一条，检查过了再做其余的。')


def alike(a, b): return difflib.SequenceMatcher(None, a, b, False).ratio()


def take_clip(P, pj, f, name=None, label=None):
    """收一条素材：听它说了什么，自动认出是哪一条，查毛病。返回 (名字, 问题列表)。"""
    f = Path(f); p = probe(f); label = label or f.name
    if p['h'] <= p['w'] or p['h'] < 1200: raise Stop(f'{label}：要竖屏 9:16、720p 的视频（现在是 {p["w"]}×{p["h"]}）。')
    if not p['audio']: raise Stop(f'{label}：没有声音，下载时选“原始尺寸”。')
    if not 5 < p['dur'] < 12: raise Stop(f'{label}：长度 {p["dur"]:.0f} 秒，应该是 8 秒左右。')
    with tempfile.TemporaryDirectory() as td: heard = han(bailian.transcribe(f, Path(td) / 'a.wav'))
    sc = {n: alike(heard, han(''.join(L))) for n, L in pj['shots'].items()}; best = max(sc, key=sc.get)
    if not name and sc[best] < .45: raise Stop(f'{label}：说的话和这条视频的台词对不上，没有收。听到的是“{heard[:40]}”。')
    name = name or best; import film; d = P / '素材'; d.mkdir(exist_ok=True); dst = d / f'{name}.mp4'
    if f.resolve() != dst.resolve():
        if dst.exists(): os.replace(dst, d / f'{name}.旧{int(dst.stat().st_mtime)}.mp4')
        shutil.copyfile(f, dst); (d / f'{name}.hd.mp4').unlink(missing_ok=True)
    film.sheet(dst, d / f'{name}.jpg', 8); bad = []; st = film.steady(dst); sp = [x for x in film.spans(dst) if x[0] < min(st, p['dur']) - .3]  # 结尾转场时的杂音不算说话
    if sc[name] < .72: bad.append(f'台词差得多，听到的是“{heard}”')
    if len(sp) < 2: bad.append('几句话连成一片，中间没有停顿')
    if sp and sp[-1][1] > p['dur'] - .25: bad.append('最后一句没说完')
    if st < 6: bad.append(f'第 {st:.0f} 秒镜头动了或换了画面')
    elif sp and sp[-1][1] > st + .1: bad.append('最后一句还没说完，画面就转场了')
    if film.hands(dst) < 10: bad.append('手几乎没动，几乎没做手势')
    write(d / f'{name}.json', dict(lines=pj['shots'][name], heard=heard, bad=bad, src=label, size=dst.stat().st_size)); return name, bad


def clip_state(P, pj):
    out = {}
    for n, L in pj['shots'].items():
        r = read(P / f'素材/{n}.json') or {}; have = bool(r) and (P / f'素材/{n}.mp4').exists(); same = r.get('lines', L) == L
        out[n] = dict(ok=have and same, bad=r.get('bad', []) + ([] if same or not have else ['画面台词改过，这条是按旧台词拍的，要重拍，或把台词改回去']))
    return out


def need_clips(P, pj):
    miss = [n for n, s in clip_state(P, pj).items() if not s['ok']]
    if miss: raise Stop('这几条画面还没有，或台词改过要重拍：' + '、'.join(miss) + '。运行 shoot。')


def do_clips(a):
    P, pj = load(a); need_ok(P, pj)
    if a.src:
        d = Path(a.src).expanduser(); seen = set(read(P / '素材/已看过.json', [])); t0 = (P / '定稿.json').stat().st_mtime
        try: fs = sorted((f for f in d.glob('*.mp4') if f.stat().st_mtime > t0 and f'{f.name}{f.stat().st_size}' not in seen), key=lambda f: f.stat().st_mtime)
        except PermissionError: raise Stop(f'系统不让读 {d}。请用户把视频放进这条视频的项目文件夹，再用 --from 指向它。')
        for f in fs[-12:]:
            try: n, bad = take_clip(P, pj, f); print(f'{f.name} → {n}'); update(P / 'flow下载/记录.json', lambda r: r.pop(n, None))
            except Stop as e: print(f'没收：{e}')
            seen.add(f'{f.name}{f.stat().st_size}')
        write(P / '素材/已看过.json', sorted(seen))
    left = []
    for n, s in clip_state(P, pj).items():
        print(f'{n}：' + ('还没有' if not s['ok'] else ('；'.join(s['bad']) or '台词和手势检查通过') + f'，画面还要你看：抽帧图 {P / "素材" / (n + ".jpg")}')); left += [n] if not s['ok'] or s['bad'] else []
    print('下一步：' + (f'还差或要重拍：{"、".join(left)}' if left else '打开每张抽帧图看画面（人有没有变样、手指、镜头动没动、有没有字），都没问题就运行 film。'))


def do_film(a):
    P, pj = load(a); need_ok(P, pj); bad, _ = problems(pj)
    if bad: raise Stop('project.json 有问题：\n- ' + '\n- '.join(bad))
    if not voice_ready(P, pj): raise Stop('配音还没做，或稿子改过了。先运行 voice。')
    need_clips(P, pj)
    import film
    with busy(P, 'film'): out, off, rep = film.make(P)
    print(f'成片：{out}（{off:.0f} 秒，{out.stat().st_size / 1e6:.0f} MB）\n封面：{P / "封面.jpg"}\n抽查图：{P / "抽查.jpg"}\n排片：换素材 {rep["换素材次数"]} 次，接缝最明显的在 {[t for t, _ in rep["接缝最明显"][:3]]} 秒，动得过快 {rep["动得过快的句数"]} 句、过慢 {rep["动得过慢的句数"]} 句（共 {len(rep["每句"])} 句）' + ('，超过一成，常在同一条素材上的话考虑重做那条：' + '；'.join(rep['快慢不合的句子']) if len(rep['快慢不合的句子']) > len(rep['每句']) * .1 else '') + f'\n下一步：看抽查图、接缝图（每行一处）和封面，按 references/film-check.md 自检，再给用户看。')


def do_lipsync(a):
    """可选：让嘴型跟着旁白走。按块提交，任务号先落盘，断了重跑不会重复扣费。"""
    P, pj = load(a); need_ok(P, pj)
    if not voice_ready(P, pj): raise Stop('配音还没做，或稿子改过了。先运行 voice。')
    need_clips(P, pj)
    with busy(P, 'lipsync'): lipsync(a, P, pj)


def lipsync(a, P, pj):
    import film; ends = film.layout(P, pj)[4]; cuts = film.lip_cut(ends); d = P / '口型' / film.lip_key(P, pj); rec = read(d / '任务.json', {})
    todo = [i for i in range(len(cuts)) if not (d / f'{i}.mp4').exists()]; new = [i for i in todo if str(i) not in rec]; sec = sum((cuts[i][1] - cuts[i][0]) / film.FPS for i in new)
    if not todo: print('口型已经做好了。运行 film 合成。'); return
    if new and not a.yes: raise Stop(f'对口型要处理 {sec:.0f} 秒，每秒 {bailian.LIP_PRICE} 元，约 {sec * bailian.LIP_PRICE:.1f} 元，从百炼账户扣；新开通 90 天内送 1800 秒，有剩就先用送的。跟用户说一声，他同意后加 --yes。不对口型也能出片。')
    odd = [i + 1 for i in new if not 2.1 < (cuts[i][1] - cuts[i][0]) / film.FPS < 119]
    if odd: raise Stop(f'第 {odd} 块的长度百炼不收（要 2 到 120 秒），没有花钱。把稿子里最长的那段拆成两段。')
    lost = [i for i in todo if rec.get(str(i)) == '已提交']
    if lost: raise Stop(f'第 {"、".join(str(i + 1) for i in lost)} 块提交后断了线，不知道有没有扣费。请用户到百炼控制台看一眼；没有扣，就删掉 {d / "任务.json"} 里对应的记录再跑。')
    film.lip_base(P, pj); print(f'分 {len(cuts)} 块，还差 {len(todo)} 块。一块通常要几分钟。', flush=True); mark = lambda i, v: update(d / '任务.json', lambda r: r.pop(str(i), None) if v is None else r.update({str(i): v}))
    def one(i):
        k = str(i); t = rec.get(k)
        try:
            if not t:
                up = [bailian.lip_upload(d / f'{i}.底板.mp4'), bailian.lip_upload(d / f'{i}.wav')]; mark(i, '已提交')
                try: t = bailian.lip_submit(*up)
                except bailian.Refused: mark(i, None); raise
                mark(i, t)
            tmp = d / f'{i}.tmp.mp4'; n = bailian.lip_wait(t, tmp); want = (cuts[i][1] - cuts[i][0]) / film.FPS
            if abs(probe(tmp)['dur'] - want) > .6: raise Stop(f'取回来的视频是 {probe(tmp)["dur"]:.1f} 秒，应该是 {want:.1f} 秒。任务号还留着，重跑会重新下载，不再扣费。')
            os.replace(tmp, d / f'{i}.mp4'); bailian.log('对口型秒数', round(n)); print(f'第 {i + 1} 块好了，{n:.0f} 秒', flush=True)
        except bailian.Failed as e: mark(i, None); return f'第 {i + 1} 块没做成（失败不收费）：{e}'
        except bailian.Gone as e: mark(i, None); return f'第 {i + 1} 块：{e}'
        except Stop as e: return f'第 {i + 1} 块：{e}'
    with ThreadPoolExecutor(2) as ex: bad = [x for x in ex.map(one, todo) if x]
    if bad: raise Stop('\n'.join(bad))
    print('口型都好了。下一步：运行 film 合成，再看嘴边有没有发糊、变形。')


# ---------- 进度 ----------
def current():
    try: P = project()
    except Stop: return None, None
    return P, open_project(P)


def film_fresh(P, pj): import film; return (read(P / '成片.json') or {}).get('key') == film.film_key(P, pj)


def next_step():
    left = setup_left()
    if left: return '首次设置还差：' + '、'.join(left) + '。按 references/setup.md 带用户做。'
    P, pj = current()
    if not P: return '设置好了。问用户这条视频的核心观点，再按 SKILL.md 提问、写稿。'
    if (P / '成片.mp4').exists() and voice_ready(P, pj) and approved(P, pj) and all(s['ok'] for s in clip_state(P, pj).values()) and film_fresh(P, pj): return f'《{pj["title"]}》已经做完：{P / "成片.mp4"}。做新的就运行 new。'
    if problems(pj)[0]: return f'《{pj["title"]}》稿子还没写好，运行 check 看要改什么。'
    if not approved(P, pj): return f'《{pj["title"]}》等用户定稿。'
    if not voice_ready(P, pj): return f'《{pj["title"]}》运行 voice 配音，同时运行 shoot 做画面。'
    miss = [n for n, s in clip_state(P, pj).items() if not s['ok'] or s['bad']]
    return f'《{pj["title"]}》等素材：{"、".join(miss)}。运行 shoot（先跟用户说要花几点）。' if miss else f'《{pj["title"]}》素材齐了，看过抽帧图后运行 film。'


def do_status(a):
    s = setup_state(); print(f'密钥 {"有" if s["key"] else "没有"}；声音 {s["voice"] or "没选"}；形象 {s["face"] or "没选"}；Flow {"已确认" if s["flow"] else "没确认"}'); u = read(HOME / 'usage.json', {})
    if u: print('百炼累计用量：' + '，'.join(f'{k} {v}' for k, v in u.items()))
    print('下一步：' + next_step())


ASK = '把百炼的 API Key 粘贴到下面。它只存在这台电脑上，不会进入 AI 对话。'


def ask_key(terminal):
    """弹一个系统小窗收密钥，字不显示出来，也不经过对话。"""
    if terminal: import getpass; return getpass.getpass(ASK + '\n密钥：')
    if sys.platform == 'darwin':
        r = subprocess.run(['osascript', '-e', f'tell application "System Events"\nactivate\nreturn text returned of (display dialog "{ASK}" default answer "" with hidden answer with title "dear-parents" buttons {{"取消", "保存"}} default button "保存" giving up after 300)\nend tell'], capture_output=True, text=True)
        if r.returncode and 'User canceled' not in r.stderr and '-128' not in r.stderr: raise Stop('弹不出输入窗。请用户自己在终端里运行：uv run scripts/et.py key --terminal')
        return r.stdout.strip()
    try:
        import tkinter as tk; from tkinter import simpledialog
        w = tk.Tk(); w.withdraw(); w.attributes('-topmost', True); return simpledialog.askstring('dear-parents', ASK, show='*', parent=w) or ''
    except Exception: raise Stop('弹不出输入窗。请用户自己在终端里运行：uv run scripts/et.py key --terminal')


def do_key(a):
    k = ask_key(a.terminal)
    if not k: raise Stop('没有填，窗口被取消或超时了。用户准备好后再运行一次。')
    set_key(k); print('密钥可用，已存在这台电脑上。下一步：' + next_step())


def do_voices(a):
    print('自带的声音（试听文件已经在电脑上，不用密钥、不花钱）：')
    for n, v in VOICES['presets'].items(): print(f'- {n}（{v["gender"]}）{v["desc"]}。适合：{v["fit"]}。试听：{preset_sample(n)}')
    own = [v for v in config().get('voices', []) if v['name'] not in VOICES['presets']]
    if own: print('自己造的声音：')
    for v in own: print(f'- {v["name"]}（{v["gender"]}）{v["desc"]}。试听：{v["sample"]}')
    print('按这条视频的类型和形象推荐一两个，把文件给用户听（或用 show 打开）。他选好后运行 use voice 名字；都不满意就问他想要什么样的，用 voice-new 造。')


def do_voice_new(a): v = add_voice(a.name, a.gender, a.prompt); print(f'新音色好了：{v["sample"]}\n给用户听，他满意再运行 use voice {v["name"]}。')


def do_use(a):
    if a.kind == 'voice' and (v := VOICES['presets'].get(a.name)): add_voice(a.name, v['gender'], v['prompt'], v['desc'])  # 自带的声音第一次选用时才在用户账号里造
    pick(a.kind, a.name); print(f'已选用。对下一条新视频生效。下一步：{next_step()}')


def do_show(a):
    f = str(Path(a.file).expanduser().resolve())
    if not Path(f).exists(): raise Stop('没有这个文件：' + f)
    os.startfile(f) if os.name == 'nt' else subprocess.run(['open' if sys.platform == 'darwin' else 'xdg-open', f]); print('已在用户电脑上打开。')


def do_flow_login(a):
    import flow; print('正在打开专用 Chrome 窗口。请用户在里面登录自己的 Google 账号，密码只由他自己输入。', flush=True); n = flow.login(a.minutes)
    if n is None: raise Stop('还没登录好。他登录后再运行一次 flow-login。一直进不去，可能是地区或年龄不符合 Flow 的要求。')
    print(f'Flow 已登录，余额 {n} 点。以后不用再登。下一步：' + next_step())


def do_face_new(a):
    config(looks={**config().get('looks', {}), a.name: dict(gender=a.gender, who=a.who, room=a.room, en=a.en)}); print(f'记下了。可以运行 face-draw {a.name}，或把这段提示词交给别的画图工具：\n{looks()[a.name]["prompt"]}')


def told(f, bad): print(f'- {f.stem}：{f}　' + ('不合适：' + '；'.join(bad) if bad else '位置、大小合格'))


def do_face_draw(a):
    if a.look not in looks(): raise Stop('长相只能是：' + '、'.join(looks()))
    if not 1 <= a.n <= 4: raise Stop('一次画 1–4 张。')
    import flow
    with tempfile.TemporaryDirectory() as td:
        for f in flow.images(looks()[a.look]['prompt'], a.n, td): told(*add_face(f.read_bytes(), a.look))
    print('在 Flow 里画的，0 点。你先打开图看：双手完整露在桌面上、每只手五根手指、没有文字；合格的给用户挑，他选好后运行 use face 编号。')


def do_face_add(a): told(*add_face(Path(a.file).expanduser().read_bytes(), a.look)); print('再打开图看手和文字，没问题、用户也满意，就运行 use face 编号。')


def do_shoot(a):
    P, pj = load(a); need_ok(P, pj)
    with busy(P, 'shoot'): shoot(a, P, pj)


def shoot(a, P, pj):
    cs = clip_state(P, pj); left = [n for n, s in cs.items() if not s['ok'] or s['bad']]; box = P / 'flow下载'; book = box / '记录.json'
    names = a.names or (left if any(s['ok'] and not s['bad'] for s in cs.values()) else left[:1])  # 第一次只做一条，看过没问题再做其余的
    if set(names) - set(cs): raise Stop('只能是：' + '、'.join(cs))
    if not names: print('画面都齐了。看过抽帧图就运行 film。'); return
    def note(n, state): update(book, lambda r: r.pop(n, None) if state is None else r.update({n: dict(state=state, lines=pj['shots'][n])}))
    def take(n, f, more=''):
        bad = take_clip(P, pj, f, n)[1]; note(n, None); print(f'{n}：{"；".join(bad) or "台词和手势检查通过"}。{more}抽帧图：{P / "素材" / (n + ".jpg")}', flush=True)
        if bad: raise Stop(f'“{n}”有问题，后面的没有再做。看抽帧图，跟用户商量要不要重做这一条（10 点）。')
    if not a.dry:
        for n in list(names):  # 上次下载好了、检查时断掉的，直接接着用，不再花点数
            r = read(book, {}).get(n)
            if not r or r['lines'] != pj['shots'][n]: continue
            if r['state'] != '已提交' and (box / r['state']).exists(): take(n, box / r['state'], '用的是上次已经做好的，没有再花点数。'); names.remove(n)
            elif not a.again: raise Stop(f'“{n}”上次已经提交给 Flow，但没取回来，可能已经花了 10 点。请先在专用 Chrome 窗口里看：做好了就下载，用 clips --from 收；确定没有，再加 --again 重做。')
        if not names: print('下一步：' + next_step()); return
    import flow; cost = len(names) * flow.COST
    if not (a.yes or a.dry): raise Stop(f'要做 {"、".join(names)}，共 {cost} 点。跟用户说一声，他同意后加 --yes。')
    (P / '素材').mkdir(exist_ok=True)
    for n, f, left_n in flow.videos([(n, prompt_for(pj, n)) for n in names], P / '首帧.png', P / '素材' if a.dry else box, a.dry, note):
        if a.dry: print(f'{n}：形象图、提示词、设置都填好了，没有提交，0 点。截图：{P / "素材" / f"试填_{n}.png"}', flush=True); continue
        take(n, f, f'余额约 {left_n} 点。')
    if not a.dry: print('下一步：打开抽帧图看人、手、镜头、有没有字。' + next_step())
