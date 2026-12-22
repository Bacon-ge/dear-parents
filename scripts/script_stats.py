"""稿子体检。python3 script_stats.py 稿子.txt 类型 [教程]    稿子里只放要念的正文"""
import re, sys
# 类型: (字数下限, 上限, 每分钟字数)  
# 字数是完整版的范围；1 分多钟的短版 300–450 字
T = {'实用清单': (300, 700, 300), '观念扭转': (600, 880, 300), '人生忠告': (350, 600, 230), '故事': (150, 1000, 300), '提醒避坑': (250, 700, 275)}
# 热门口播的中位数：每百字的 你/您、我
M = {'实用清单': (2.1, .5), '观念扭转': (2.2, .7), '人生忠告': (2.6, .3), '故事': (3.9, 2.5), '提醒避坑': (.9, .3)}
x, t = open(sys.argv[1], encoding='utf-8').read(), sys.argv[2]
if sys.argv[1].endswith('.json'): import json; x = '\n'.join(json.loads(x))
if '教程' in sys.argv[3:]: T['实用清单'] = (250, 500, 210)
if t not in T: sys.exit('类型只能是：' + '、'.join(T))
x = re.sub(r'^#.*$', '', x, flags=re.M); x = re.sub(r'（[^）]*）', '', x)
han = lambda s: len(re.findall(r'[\u4e00-\u9fff]|\d+', s))
n = han(x); lo, hi, v = T[t]
if not n: sys.exit('没有正文')
print(f"字数 {n}（{t}建议 {lo}–{hi}）{'' if lo <= n <= hi else '  ← 不在完整版范围；短版看 300–450'}\n时长 约 {n / v * 60:.0f} 秒（每分钟 {v} 字）")
for k, p in {'你/您': r'[你您]', '我': r'我(?!们)', '问句': r'？', '感叹': r'！'}.items(): print(f'{k} 每百字 {len(re.findall(p, x)) * 100 / n:.1f}' + (f'（参考 {M[t][k == "我"]}，高了不用改）' if k in ('你/您', '我') else ''))
y = re.sub(r'“[^”]*”', '', x)
if '你' in y and '您' in y: m = '您' if y.count('你') <= y.count('您') else '你'; o = '你' if m == '您' else '您'; print(f'“你”和“您”在旁白里混用（人物说的话要加引号），多数用“{m}”，这几句不是：', [s for s in re.split(r'[。！？\n]', y) if o in s][:5])
long = [s for s in re.split(r'[。！？；，、：|\n]', x) if han(s) > 18]
print('一口气超过 18 字：', long or '无')
bad = [w for w in ('首先', '其次', '综上', '总而言之', '值得注意', '赋能', '助力', '提升竞争力', '不仅仅', '与此同时', '内部消息', '不转不是') if w in x]
print('书面或禁用词：', bad or '无')
print('“不是…是/而是”：', len(re.findall(r'不是[^。！？\n]{1,30}[，,](?:而)?是', x)), '处')
