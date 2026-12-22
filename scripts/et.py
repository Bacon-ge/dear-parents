# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy>=1.26,<3", "opencv-python-headless>=4.9,<5", "pillow>=10.3,<13", "imageio-ffmpeg>=0.5.1,<1", "playwright>=1.48,<2"]
# ///
"""dear-parents 唯一入口。uv run scripts/et.py 命令    不带命令 = 看现在到哪一步、下一步做什么。"""
import argparse, sys, time
from http.client import HTTPException
from pathlib import Path
from urllib.error import URLError
sys.path.insert(0, str(Path(__file__).resolve().parent))
for s in (sys.stdout, sys.stderr): s.reconfigure(encoding='utf-8', errors='replace')
import steps as S
from common import Stop

A = argparse.ArgumentParser(prog='et.py', description=__doc__); sub = A.add_subparsers(dest='cmd')
def cmd(name, help, *args):
    p = sub.add_parser(name, help=help)
    for a, kw in args: p.add_argument(*a, **kw)
P = (('-p', '--project'), dict(help='项目目录，默认最近一个')); YES = (('--yes',), dict(action='store_true', help='用户已同意这笔花费'))
cmd('status', '到哪一步了', P); cmd('key', '弹窗请用户填百炼密钥', (('--terminal',), dict(action='store_true', help='在终端里填，给弹不出窗的电脑')))
cmd('voices', '列出能选的声音和试听文件'); cmd('use', '选用声音或形象', (('kind',), dict(choices=['voice', 'face'])), (('name',), dict(help='名字或编号'))); cmd('show', '在用户电脑上打开图、声音、视频', (('file',), {}))
cmd('flow-login', '打开专用 Chrome，等用户登录 Flow', (('--minutes',), dict(type=float, default=1.5)))
cmd('voice-new', '按描述造一个新音色（免费，试听几分钱以内）', (('name',), {}), (('--gender',), dict(choices=['男', '女'], required=True)), (('--prompt',), dict(required=True)))
cmd('face-new', '按描述加一种长相，得到画图提示词（不花钱）', (('name',), {}), (('--gender',), dict(choices=['男', '女'], required=True)), (('--who',), dict(required=True, help='中文：年纪、发型、眼镜、衣服')), (('--room',), dict(required=True, help='中文：背景')), (('--en',), dict(required=True, help='英文人物描述，给 Flow 用')))
cmd('face-add', '收一张画好的形象图并检查', (('file',), {}), (('--look',), dict(required=True, help='长相的名字')))
cmd('face-draw', '在 Flow 里画形象（0 点）', (('look',), {}), (('-n',), dict(type=int, default=2)))
cmd('new', '新建一条视频', (('title',), {}), (('--type',), dict(required=True, choices=S.TYPES)))
cmd('check', '写完 project.json 后体检', P); cmd('approve', '用户在对话里明确说定稿后，记下来', P)
cmd('voice', '配音并查念错的字', P, (('--redo',), dict(type=int, nargs='*', default=[], help='重配第几段')))
cmd('flow', '备用：出一份手动粘贴单', P); cmd('clips', '收素材并检查', P, (('--from',), dict(dest='src', help='从哪个文件夹收，比如 ~/Downloads')))
cmd('shoot', '自动操作 Flow 做画面，每条 10 点', (('names',), dict(nargs='*', help='做哪几条；不写就按顺序')), P, YES, (('--dry',), dict(action='store_true', help='只试填，不提交，不花点数')), (('--again',), dict(action='store_true', help='上次提交后没取回来，确认要重做')))
cmd('lipsync', '可选：让嘴型对上旁白，按秒收费', P, YES)
cmd('film', '合成成片和封面', P)

if __name__ == '__main__':
    a = A.parse_args(); t = time.time()
    try: getattr(S, 'do_' + (a.cmd or 'status').replace('-', '_'))(a)
    except Stop as e: sys.exit(f'停下了：{e}')
    except PermissionError as x: sys.exit(f'停下了：系统不让读写这个文件：{x.filename}。它可能正被播放器打开，关掉再试；AI 工具有沙盒的，要放行 ~/.dear-parents 和 ~/dear-parents-videos。')
    except KeyboardInterrupt: sys.exit('已中断')
    except (HTTPException, URLError, ConnectionError, TimeoutError): sys.exit('停下了：网络中途断了。已做好的部分都留着，重跑同一条命令就会接着做。')
    if a.cmd in ('voice', 'film', 'clips', 'shoot', 'face-draw', 'lipsync'): print(f'用时 {time.time() - t:.0f} 秒')
