"""阿里云百炼：配音、造音色、听写。只用标准库；出错信息里不会带出密钥。"""
import base64, json, mimetypes, time, uuid
from pathlib import Path
from urllib import error, request
from urllib.parse import urlsplit
from common import HOME, Stop, ff, get_key, update

TTS, ASR = 'qwen-audio-3.1-tts-plus', 'qwen3-asr-flash'
LIP, LIP_PRICE, PUBLIC = 'videoretalk', .08, 'https://dashscope.aliyuncs.com/api/v1'  # 对口型：元/秒，以官网为准


class _Stay(request.HTTPRedirectHandler):
    """只允许在阿里云自己的 https 地址之间跳转，密钥和文件不会被带到别处。"""
    def redirect_request(self, req, fp, code, msg, headers, url): check_host(url); return super().redirect_request(req, fp, code, msg, headers, url)


def check_host(url):
    u = urlsplit(url)
    if u.scheme != 'https' or not (u.hostname or '').endswith('.aliyuncs.com'): raise Stop('百炼返回的地址不对，已停下。')
    return url


_open = request.build_opener(_Stay).open


def base():
    w = get_key()[1]
    return f'https://{w}.cn-beijing.maas.aliyuncs.com/api/v1' if w else 'https://dashscope.aliyuncs.com/api/v1'


def explain(code, msg):
    t = f'{code} {msg}'
    for k, v in {'InvalidApiKey': '密钥不对或已停用，请重新复制。', 'Arrearage': '百炼账号欠费了，请去阿里云充值。', 'AccessDenied': '这个密钥没有权限用该模型，请在百炼控制台确认已开通服务。',
                 'FreeTierOnly': '免费额度用完了，而账号开着“用完即停”。要继续，请在百炼控制台关掉它，之后会按量收费。', 'Throttling': '请求太快，等一会儿再试。', 'DataInspection': '内容被百炼的审核拦下了，换个说法再试。'}.items():
        if k in t: return f'{v}（{code}）'
    return f'百炼返回错误：{t[:260]}'


def post(path, body, sse=False, tries=3):
    key, _ = get_key(); h = {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}
    if sse: h['X-DashScope-SSE'] = 'enable'
    for k in range(tries):
        try: return _open(request.Request(base() + path, json.dumps(body).encode(), h), timeout=300)
        except error.HTTPError as e:
            raw = e.read().decode('utf-8', 'replace').replace(key, '***')
            if e.code in (429, 503) and k < tries - 1: time.sleep(4 * (k + 1)); continue
            try: j = json.loads(raw)
            except ValueError: j = {}
            raise Stop(explain(j.get('code', e.code), j.get('message', raw)))
        except (error.URLError, TimeoutError) as e:  # 可能已经受理，不自动重发，免得重复扣费
            raise Stop(f'连不上百炼，请检查网络后重试。（{getattr(e, "reason", e)}）')


def fetch(url, dst):
    with _open(check_host(url.replace('http://', 'https://', 1)), timeout=180) as r: Path(dst).write_bytes(r.read())


def log(kind, n):
    update(HOME / 'usage.json', lambda u: u.update({kind: u.get(kind, 0) + n}))


def speak(text, voice, instruction, rate, dst):
    """合成一段，返回逐字时间 [[字, 起秒, 止秒]]。"""
    body = {'model': TTS, 'input': {'text': text, 'voice': voice, 'instruction': instruction, 'format': 'wav', 'sample_rate': 48000, 'volume': 60, 'pitch': 1.0,
                                   'rate': round(rate, 2), 'seed': 1, 'language_hints': ['zh'], 'word_timestamp_enabled': True}}
    url, words = None, []
    with post('/services/audio/tts/SpeechSynthesizer', body, True) as r:
        for raw in r:
            l = raw.decode('utf-8').strip()
            if not l.startswith('data:') or l[5:].strip() == '[DONE]': continue
            try: e = json.loads(l[5:])
            except ValueError: raise ConnectionError('返回的数据断在半路')
            o = e.get('output') or {}
            if e.get('code'): raise Stop(explain(e['code'], e.get('message', '')))
            url = (o.get('audio') or {}).get('url') or url
            if o.get('type') == 'sentence-end': words += (o.get('sentence') or {}).get('words', [])
    if not url: raise Stop('百炼没有返回声音，请重试。')
    fetch(url, dst); log('配音字数', len(text))
    return [[w['text'], w['begin_time'] / 1000, w['end_time'] / 1000] for w in words]


def make_voice(prompt, preview, prefix='parents'):
    r = json.load(post('/services/audio/tts/customization', {'model': 'voice-enrollment', 'input': {'action': 'create_voice', 'target_model': TTS, 'voice_prompt': prompt,
        'preview_text': preview, 'prefix': prefix, 'language_hints': ['zh']}, 'parameters': {'sample_rate': 48000, 'response_format': 'wav'}}))
    log('新建音色', 1); return r['output']['voice_id']


def listen(wav):
    """听写一小段（16k 单声道 wav，5 分钟以内）。"""
    d = 'data:audio/wav;base64,' + base64.b64encode(Path(wav).read_bytes()).decode()
    r = json.load(post('/services/aigc/multimodal-generation/generation', {'model': ASR, 'input': {'messages': [{'role': 'user', 'content': [{'audio': d}]}]}, 'parameters': {'asr_options': {'language': 'zh', 'enable_itn': False}}}))
    log('听写次数', 1); c = r['output']['choices'][0]['message']['content']
    return ''.join(x.get('text', '') for x in c) if isinstance(c, list) else c


def transcribe(src, tmp):
    ff('-i', src, '-vn', '-ac', 1, '-ar', 16000, tmp)
    try: return listen(tmp)
    finally: Path(tmp).unlink(missing_ok=True)


# ---------- 对口型（可选，收费） ----------
def _public(path, body=None, tries=4, **head):
    """只有查询和取上传凭证会重试；提交任务用 tries=1，免得重复扣费。"""
    key, _ = get_key()
    for k in range(tries):
        try: return json.load(_open(request.Request(PUBLIC + path, json.dumps(body).encode() if body else None, {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json', **head}), timeout=60))
        except error.HTTPError as e:
            raw = e.read().decode('utf-8', 'replace').replace(key, '***')
            try: j = json.loads(raw)
            except ValueError: j = {}
            raise (Refused if e.code < 500 else Stop)(explain(j.get('code', e.code), j.get('message', raw)))
        except OSError as e:
            if k == tries - 1: raise Stop(f'连不上百炼，请检查网络后重试。（{getattr(e, "reason", e)}）')
            time.sleep(3)


def lip_upload(f):
    """传到百炼的临时存储，换一个 oss:// 地址。"""
    f = Path(f); d = _public(f'/uploads?action=getPolicy&model={LIP}')['data']; key = f"{d['upload_dir']}/{uuid.uuid4().hex}{f.suffix}"; b = uuid.uuid4().hex
    fs = {'OSSAccessKeyId': d['oss_access_key_id'], 'Signature': d['signature'], 'policy': d['policy'], 'x-oss-object-acl': d['x_oss_object_acl'], 'x-oss-forbid-overwrite': d['x_oss_forbid_overwrite'], 'key': key, 'success_action_status': '200'}
    body = b''.join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fs.items())
    body += f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="f{f.suffix}"\r\nContent-Type: {mimetypes.guess_type(f.name)[0]}\r\n\r\n'.encode() + f.read_bytes() + f'\r\n--{b}--\r\n'.encode()
    try: _open(request.Request(check_host(d['upload_host']), body, {'Content-Type': f'multipart/form-data; boundary={b}'}), timeout=300)
    except OSError as e: raise Stop(f'上传失败，还没有扣费，可以重跑。（{getattr(e, "reason", e)}）')
    return 'oss://' + key


def lip_submit(video, audio):
    body = {'model': LIP, 'input': {'video_url': video, 'audio_url': audio}, 'parameters': {'video_extension': False}}
    return _public('/services/aigc/image2video/video-synthesis', body, 1, **{'X-DashScope-Async': 'enable', 'X-DashScope-OssResourceResolve': 'enable'})['output']['task_id']


def lip_wait(task, dst, minutes=25):
    """等一段做完并下载，返回计费秒数。"""
    end = time.time() + minutes * 60
    while time.time() < end:
        r = _public('/tasks/' + task); o = r['output']; st = o['task_status']
        if st == 'SUCCEEDED': fetch(o.get('video_url') or o['results']['video_url'], dst); return float((r.get('usage') or {}).get('video_duration') or 0)
        if st == 'UNKNOWN': raise Gone('百炼查不到这个任务了（结果只留 24 小时）。当时可能已经扣过费；再跑一次会重新报价。')
        if st in ('FAILED', 'CANCELED'): raise Failed(explain(o.get('code', st), o.get('message', '')))
        time.sleep(6)
    raise Stop('百炼还没做完。任务号已记下，过一会儿重跑 lipsync 会接着取，不会重复扣费。')


class Refused(Stop):
    """百炼没有受理，没有扣费。"""


class Gone(Stop):
    """任务过期，结果取不回来了。"""


class Failed(Stop):
    """任务失败，百炼不收费，可以重新提交。"""
