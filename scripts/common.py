"""公共：路径、配置、ffmpeg、字体、稿子切分。"""
import json, os, re, subprocess, sys, threading, time, uuid
from contextlib import contextmanager
from pathlib import Path
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.environ.get('DEAR_PARENTS_HOME') or Path.home() / '.dear-parents')
WORK = Path(os.environ.get('DEAR_PARENTS_WORK') or Path.home() / 'dear-parents-videos')
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
W, H, FPS = 1080, 1920, 30
COLOR = ['-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709']


class Stop(Exception):
    """能直接念给用户听的错误。"""


def read(p, default=None):
    p = Path(p)
    return json.loads(p.read_text('utf-8')) if p.exists() else default


def write(p, data):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_name(f'{p.name}.{uuid.uuid4().hex[:6]}.tmp'); t.write_text(json.dumps(data, ensure_ascii=False, indent=1), 'utf-8'); os.replace(t, p)


_lock = threading.RLock()


@contextmanager
def only_one(p, wait, msg):
    """进程锁，由系统保管：程序退出或崩溃会自动放开，不会被别人误删。拿不到就停下，不硬写。"""
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True); f = open(p, 'a+b'); end = time.time() + wait
    try:
        while True:
            try:
                if os.name == 'nt': import msvcrt; f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else: import fcntl; fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() > end: raise Stop(msg)
                time.sleep(.05)
        try: yield
        finally:
            if os.name == 'nt': f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    finally: f.close()


def update(p, fn):
    """读—改—写，几条命令同时跑也不互相冲掉。"""
    p = Path(p)
    with _lock, only_one(p.with_name(p.name + '.lock'), 20, f'{p.name} 一直被另一条命令占着，等它做完再试。'): d = read(p, {}); fn(d); write(p, d); return d


def config(**kw):
    """读配置；带参数时先更新。密钥单独存放，不进这里。"""
    return update(HOME / 'config.json', lambda c: c.update(kw)) if kw else read(HOME / 'config.json', {})


def config_add(k, items): update(HOME / 'config.json', lambda c: c.setdefault(k, []).extend(items))


def save_key(key, workspace=''):
    key = key.strip()
    if not re.fullmatch(r'sk-[\w.\-]{16,}', key): raise Stop('这不像百炼的 API Key。它以 sk- 开头，请从百炼控制台重新复制。')
    HOME.mkdir(parents=True, exist_ok=True); p = HOME / 'key.json'
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f: json.dump({'key': key, 'workspace': workspace.strip()}, f)
    os.chmod(p, 0o600)


def get_key():
    k = read(HOME / 'key.json', {})
    if k.get('key'): return k['key'], k.get('workspace', '')  # 用户亲手填的优先，免得被电脑上别的旧设置盖掉
    key = os.environ.get('DASHSCOPE_API_KEY', '')
    if not key: raise Stop('还没有填百炼密钥。运行 key，会弹出一个输入窗。')
    return key, os.environ.get('DASHSCOPE_WORKSPACE_ID', '')


def run(*a, **kw):
    r = subprocess.run([str(x) for x in a], capture_output=True, **kw)
    if r.returncode: raise Stop('视频处理出错：' + r.stderr.decode('utf-8', 'replace')[-400:])
    return r.stdout


def ff(*a): return run(FFMPEG, '-v', 'error', '-y', *a)


def probe(f):
    """时长、宽、高、有没有声音（不依赖 ffprobe）。"""
    e = subprocess.run([FFMPEG, '-hide_banner', '-i', str(f)], capture_output=True).stderr.decode('utf-8', 'replace')
    d = re.search(r'Duration: (\d+):(\d+):([\d.]+)', e); v = re.search(r'Video:.*?(\d{2,5})x(\d{2,5})', e)
    return {'dur': int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3]) if d else 0, 'w': int(v[1]) if v else 0, 'h': int(v[2]) if v else 0, 'audio': 'Audio:' in e}


def pcm(f, rate, extra=()):
    import numpy as np
    return np.frombuffer(run(FFMPEG, '-v', 'error', '-i', f, *extra, '-ac', 1, '-ar', rate, '-f', 'f32le', '-'), '<f4')


FONTS = ['/System/Library/Fonts/PingFang.ttc:SC:Semibold', '/System/Library/Fonts/Hiragino Sans GB.ttc::W6', '/System/Library/Fonts/STHeiti Medium.ttc::',
         'C:/Windows/Fonts/msyhbd.ttc::', 'C:/Windows/Fonts/simhei.ttf::',
         '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc:SC:', '/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc:SC:', '/usr/share/fonts/google-noto-cjk/NotoSansCJK-Bold.ttc:SC:', '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc::']
_font = None


def font_file():
    global _font
    if _font: return _font
    from PIL import ImageFont
    own = os.environ.get('DEAR_PARENTS_FONT') or config().get('font')
    asset = [str(p) + ':SC:Semibold' for p in Path('/System/Library/AssetsV2').glob('com_apple_MobileAsset_Font*/*/AssetData/PingFang.ttc')] if sys.platform == 'darwin' else []
    for c in ([own + '::'] if own else []) + asset + FONTS:
        f, fam, sty = c.rsplit(':', 2)
        if not Path(f).exists(): continue
        for i in range(40):  # 字体合集里找简体、粗的那一款
            try: n = ImageFont.truetype(f, 20, index=i).getname()
            except OSError: break
            if fam in (n[0] or '') and sty in (n[1] or ''): _font = (f, i); return _font
    raise Stop('电脑上没找到中文粗体字。请装一个（例如思源黑体 Bold），再把字体文件路径写进 DEAR_PARENTS_FONT。')


han = lambda s: re.sub(r'[^\u4e00-\u9fff]', '', s)
PUNC = r'[，。？！；：、,?!;:\n|…—]+'


def phrases(text): return [q.strip() for q in re.split(PUNC, re.sub(r'[“”‘’"《》（）()]', '', text)) if han(q)]


def project(p=None):
    """项目目录：给了就用，没给用最近的一个。"""
    p = Path(p).expanduser() if p else Path(config().get('project') or '')
    if not str(p) or str(p) == '.' or not (p / 'project.json').exists(): raise Stop('还没有视频项目。先运行：new 标题')
    return p.resolve()
