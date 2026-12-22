"""替用户操作 Google Flow 网页：画形象、做画面、下载。
用一个单独的 Chrome（资料放在 ~/.dear-parents/chrome，和用户平时的浏览器分开）。用户只在那个窗口里登录一次；
这里不碰密码、不读 cookie、不调内部接口、不处理人机验证，只点网页上人能点的按钮。
网址带 hl=en，界面固定成英文，所以账号是什么语言都一样。Flow 改版时，只需要改这个文件。"""
import json, os, re, shutil, socket, subprocess, time
from contextlib import contextmanager
from pathlib import Path
from urllib import request
from common import HOME, Stop, config

PORT = int(os.environ.get('DEAR_PARENTS_FLOW_PORT') or 9417)
URL = 'https://flow.google.com/'
VIDEO, COST = 'Veo 3.1 - Lite', 10
EN = lambda u: u.split('?')[0] + '?hl=en'


# ---------- 浏览器 ----------
def chrome():
    c = [os.environ.get('DEAR_PARENTS_CHROME'), '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', str(Path.home() / 'Applications/Google Chrome.app/Contents/MacOS/Google Chrome')]
    c += [os.path.join(os.environ.get(k, ''), r'Google\Chrome\Application\chrome.exe') for k in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA')] if os.name == 'nt' else [shutil.which(x) for x in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser')]
    f = next((x for x in c if x and Path(x).is_file()), None)
    if not f: raise Stop('没找到 Google Chrome。请先装好：https://www.google.com/chrome/')
    return f


def cdp(path, method='GET'):
    with request.build_opener(request.ProxyHandler({})).open(request.Request(f'http://127.0.0.1:{PORT}{path}', method=method), timeout=3) as r: return json.load(r)


def pages():
    try: return [x['url'] for x in cdp('/json/list') if x.get('type') == 'page']
    except OSError: return None


def launch(url=URL):
    ps = pages()
    if ps is None:
        d = HOME / 'chrome'; d.mkdir(parents=True, exist_ok=True); os.chmod(d, 0o700); kw = dict(creationflags=0x208) if os.name == 'nt' else dict(start_new_session=True)
        subprocess.Popen([chrome(), f'--user-data-dir={d}', f'--remote-debugging-port={PORT}', '--no-first-run', '--no-default-browser-check', EN(url)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        for _ in range(60):
            time.sleep(.5)
            if pages(): return
        raise Stop('专用 Chrome 没打开。关掉它的窗口再试一次。')
    if not any(u.startswith(URL) or 'accounts.google.com' in u for u in ps): cdp('/json/new?' + EN(url), 'PUT')  # 窗口被关掉了，补开一个


def ready(u): return u.startswith(URL) and not re.match(re.escape(URL) + r'(about|404|unsupported|signin)', u)


def one_at_a_time():
    """两条命令不能同时操作 Flow。占一个本机端口当锁，程序退出就自动放开。"""
    for i in range(120):
        s = socket.socket()
        try: s.bind(('127.0.0.1', PORT + 1)); return s
        except OSError: s.close(); time.sleep(5)
    raise Stop('另一条命令还在操作 Flow，等它做完再试。')


@contextmanager
def session(project=True):
    """连上专用 Chrome，给一个打开着 Flow 的页面。做完只断开，不关窗口。"""
    from playwright.sync_api import Error, sync_playwright
    lock = one_at_a_time(); launch()
    with sync_playwright() as pw:
        try: b = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{PORT}')
        except Error as e: raise Stop(f'连不上专用 Chrome，关掉它的窗口再试。（{str(e).splitlines()[0][:120]}）')
        p = b.contexts[0].new_page(); p.set_default_timeout(9000)
        try:
            proj = config().get('flow_project') if project else None; p.goto(EN(proj or URL), wait_until='domcontentloaded', timeout=45000)
            if not settle(p, proj): raise Stop('Flow 还没登录，或这个账号、地区用不了 Flow。先运行 flow-login。')
            if project and '/project/' not in p.url: new_project(p)
            yield p
        except Error as e:
            shot = HOME / 'flow出错.png'
            try: p.screenshot(path=shot)
            except Error: pass
            raise Stop(f'Flow 页面和预想的不一样，已停下，没有继续点。截图：{shot}（{str(e).splitlines()[0][:160]}）')
        finally:
            try: p.close()
            except Error: pass
            lock.close()


def settle(p, proj):
    """等页面能用。登录着就返回 True。"""
    bar = p.get_by_role('button', name='Settings trigger') if proj else p.get_by_text('New project', exact=True)
    for _ in range(40):
        p.wait_for_timeout(500)
        if proj and '/404' in p.url: config(flow_project=''); p.goto(EN(URL), wait_until='domcontentloaded'); return settle(p, None)  # 项目被删了或换了账号，重建一个
        if 'accounts.google.com' in p.url or '/about' in p.url: return False
        for n in ('OK, got it', 'Got it'):
            x = p.get_by_role('button', name=n, exact=True)
            if x.count() and x.first.is_visible(): x.first.click()
        if bar.count() and bar.first.is_visible(): return True
    return False


def new_project(p):
    p.get_by_text('New project', exact=True).first.click(); p.wait_for_url('**/project/**', timeout=30000); u = EN(p.url); p.goto(u, wait_until='domcontentloaded')
    if not settle(p, u): raise Stop('Flow 新建项目后没打开。')
    config(flow_project=u.split('?')[0])


# ---------- 页面上的动作 ----------
btn = lambda p, n, **k: p.get_by_role('button', name=n, **k)
radio = lambda p, n: p.get_by_role('radio', name=n)


def close(p):
    for _ in range(5):
        if not p.locator('.cdk-overlay-backdrop').count() and not radio(p, 'Video').count(): return
        p.keyboard.press('Escape'); p.wait_for_timeout(400)
    p.mouse.click(5, 5); p.wait_for_timeout(400)


def credits(p):
    btn(p, 'Account details').click(); t = p.get_by_text(re.compile(r'[\d,]+ Google Flow credits')).first; t.wait_for(); n = int(re.search(r'[\d,]+', t.inner_text())[0].replace(',', ''))
    btn(p, 'Close account panel').click(); p.wait_for_timeout(600); return n


def setup(p, kind):
    """选好图片或视频、9:16、一次一条，读出要花几点。和预期不符就停。"""
    ag = btn(p, 'Flow Agent')
    if ag.count() and ag.first.get_attribute('aria-pressed') == 'true': ag.first.click(); p.wait_for_timeout(900)
    close(p); btn(p, 'Settings trigger').click(); radio(p, kind).click(); p.wait_for_timeout(700)
    if kind == 'Video':
        radio(p, 'Frames').click(); radio(p, '9:16').click(); m = btn(p, 'Select model family')
        if VIDEO not in m.inner_text():
            m.click(); it = p.get_by_role('menuitem', name=VIDEO)
            if not it.count(): raise Stop(f'这个账号的 Flow 里没有 {VIDEO}，已停下，没有花点数。')
            it.first.click(); p.wait_for_timeout(600)
        r = radio(p, re.compile('^720p'))
        if r.count() and r.first.get_attribute('aria-checked') != 'true': r.first.click()
    else:
        a = btn(p, re.compile('^Aspect ratio'))
        if '9:16' not in a.get_attribute('aria-label'): a.click(); p.get_by_role('menuitem', name=re.compile('9:16')).first.click(); p.wait_for_timeout(500)
    radio(p, 'x1').click(); p.wait_for_timeout(500)
    if radio(p, 'x1').get_attribute('aria-checked') != 'true': raise Stop('没能设成一次只做一条，已停下，没有花点数。')
    c = int(re.search(r'\d+', p.locator('a').filter(has_text=re.compile(r'^\s*\d+ credits?\s*$')).first.inner_text())[0]); want = COST if kind == 'Video' else 0
    if c != want: raise Stop(f'Flow 现在显示这一次要 {c} 点，和预想的 {want} 点不一样。已停下，没有花点数。先告诉用户，再决定。')
    close(p); return c


def fill(p, text):
    b = p.get_by_role('textbox', name='What do you want to create?'); b.click(); p.keyboard.press('ControlOrMeta+A'); p.keyboard.press('Backspace'); b.fill(text)


def clear(p):
    x = btn(p, 'Clear prompt')
    if x.count() and x.first.is_visible(): x.first.click(); p.wait_for_timeout(500)


def first_frame(p, img):
    btn(p, 'Start', exact=True).click()
    with p.expect_file_chooser(timeout=15000) as fc: btn(p, re.compile('Upload media')).first.click()
    fc.value.set_files(str(img)); o = p.get_by_role('option', name=Path(img).name).first; o.wait_for(timeout=40000)
    for _ in range(40):
        if not o.locator('[role=progressbar]').count(): break
        p.wait_for_timeout(1000)
    if btn(p, 'Start', exact=True).count(): o.click(); p.wait_for_timeout(1500)
    if btn(p, 'Add to prompt').count(): btn(p, 'Add to prompt').first.click(); p.wait_for_timeout(1200)
    if btn(p, 'Start', exact=True).count(): raise Stop('形象图没有放进“开始帧”，已停下，没有花点数。')


TILES = "k=>[...document.querySelectorAll('img,video')].filter(e=>e.getBoundingClientRect().width>100&&/\\/asb\\//.test(e.currentSrc||e.src)&&(e.tagName=='VIDEO'?k=='Video':(e.alt||'').startsWith(k=='Video'?'Generated video':'Tile displaying'))).map(e=>e.currentSrc||e.src)"
FAIL = re.compile(r"Failed to generate|couldn.t generate|Generation failed|violat|Something went wrong", re.I)
body = lambda p: p.evaluate('document.body.innerText')


class Unmade(Stop):
    """确定没生成出来，不用担心重复花点数。"""


def go(p, kind, limit, mark=lambda: None):
    """点生成，等新的出来。mark 在点下去之前记一笔，断了也知道提交过。"""
    old, bad = set(p.evaluate(TILES, kind)), len(FAIL.findall(body(p))); b = btn(p, 'Start generation'); b.click(trial=True); mark(); b.click(); end = time.time() + limit
    while time.time() < end:
        p.wait_for_timeout(3000); new = [s for s in p.evaluate(TILES, kind) if s not in old]; t = body(p)
        if new and not re.search(r'\b\d{1,2}%', t): p.wait_for_timeout(2500); return new[0]
        if not new and len(FAIL.findall(t)) > bad: raise Unmade('Flow 说这一条没生成出来（失败一般不扣点，看余额确认）。换掉可能敏感的词再试。')
    raise Stop('等了很久还没出来。去专用 Chrome 窗口看看，做好了的可以手动下载，再用 clips --from 收。')


def save(p, src, dst):
    m = p.locator(f'img[src="{src}"],video[src="{src}"]').first; m.scroll_into_view_if_needed(); box = m.bounding_box(); p.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2); p.wait_for_timeout(800)
    for b in btn(p, 'More options', exact=True).all():
        q = b.bounding_box()
        if q and box['x'] <= q['x'] <= box['x'] + box['width'] and box['y'] <= q['y'] <= box['y'] + box['height']: b.click(); break
    else: raise Stop('生成好了，但没找到下载按钮。请在专用 Chrome 里手动下载，再用 clips --from 收。')
    p.get_by_role('menuitem', name='Download').first.hover(); p.wait_for_timeout(700); it = p.get_by_role('menuitem', name=re.compile('Original', re.I))
    with p.expect_download(timeout=120000) as d: it.first.click()
    dst = Path(dst).with_suffix(Path(d.value.suggested_filename).suffix or '.bin'); dst.parent.mkdir(parents=True, exist_ok=True); d.value.save_as(dst); close(p); return dst


# ---------- 给 steps 用 ----------
def login(minutes):
    """打开窗口，等用户自己登录。这段时间不连接浏览器，只看它走到了哪个网址。"""
    launch(); end = time.time() + minutes * 60
    while time.time() < end:
        ps = pages() or []
        if any(ready(u) for u in ps) and not any('accounts.google.com' in u for u in ps):
            try:
                with session() as p: n = credits(p); config(flow=True); return n
            except Stop as e:
                if '没登录' not in str(e): raise
        time.sleep(4)
    return None


def images(prompt, n, dst):
    out = []
    with session() as p:
        for i in range(n): clear(p); setup(p, 'Image'); fill(p, prompt); out.append(save(p, go(p, 'Image', 180), Path(dst) / f'图{int(time.time())}_{i}'))
    return out


def videos(jobs, frame, dst, dry=False, note=lambda name, state: None):
    """jobs = [(名字, 提示词)]。一条一条做，做好一条交出一条；先核对余额够不够。note 记下每条的状态，断了能接上。"""
    with session() as p:
        n = credits(p)
        if n < COST * len(jobs): raise Stop(f'Flow 余额 {n} 点，这 {len(jobs)} 条要 {COST * len(jobs)} 点，不够。每天会重新送，或少做几条。')
        for name, prompt in jobs:
            clear(p); setup(p, 'Video'); first_frame(p, frame); fill(p, prompt)
            if dry: p.screenshot(path=Path(dst) / f'试填_{name}.png'); clear(p); yield name, None, n; continue
            try: src = go(p, 'Video', 600, lambda: note(name, '已提交'))
            except Unmade: note(name, None); raise
            f = save(p, src, Path(dst) / f'{name}_{int(time.time())}'); note(name, f.name); n -= COST; yield name, f, n
