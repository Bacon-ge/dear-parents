<div align="center">

<img src="docs/hero.jpg" alt="Dear Parents。柴犬把一摞论文摇进印刷机，出来的是一条老师讲话的短视频，爸妈看得入神" width="100%">

# Dear Parents

**你想跟爸妈说的事，做成他们刷到会看完的短视频。**

[![License](https://img.shields.io/badge/license-MIT-173F35?style=flat-square)](LICENSE)
[![Agent Skill](https://img.shields.io/badge/agent-skill-DD6246?style=flat-square)](SKILL.md)
[![Claude Code · Codex · Gemini CLI](https://img.shields.io/badge/runtime-Claude%20Code%20·%20Codex%20·%20Gemini%20CLI-173F35?style=flat-square)](#安装)

[看效果](#看效果) · [安装](#安装) · [能选什么](#能选什么) · [花多少钱](#花多少钱) · [伦理说明](#伦理说明)

</div>

我跟爸妈讲道理，数据和出处都摆上了，只换来一个“哦”。换成一位老师在抖音上喊“家长们注意了”，他们从头看到尾，还转进家庭群。

那就用魔法打败魔法。我拆了 52 条讲给长辈听的抖音热门口播，让 AI 照着学。你说一个观点，它先翻译成爸妈的口吻，再配音、出画面，做成一位老师对着镜头讲的短视频。

<img src="docs/turn.jpg" alt="左边是发在微信里的长消息，妈妈只回了一个哦；右边是同一个观点做成的老师口播视频" width="100%">

## 看效果

<table>
<tr>
<td width="34%"><a href="https://cdn.jsdelivr.net/gh/Bacon-ge/dear-parents@main/docs/demo.mp4"><img src="docs/demo.gif" alt="样片片段：老师边讲边比手势，字幕是“越干越有劲，硬逼着干的，三天就想跑”" width="100%"></a></td>
<td>

**我给的观点**

> 孩子不应该在寒暑假疯狂卷实习，应该去探索自己的兴趣爱好。

**它写的稿子，中间一段**

> 又有人要说了，兴趣能当饭吃吗？光喜欢，当然不能当饭吃。可咱自己干活也知道，顺手的活，越干越有劲；硬逼着干的，三天就想跑。

**成片**

[《寒假别催实习》](https://cdn.jsdelivr.net/gh/Bacon-ge/dear-parents@main/docs/demo.mp4)，1 分 54 秒。左边的动图没有声音，点它看完整的。稿子全文和出处在[这里](examples/样片_寒假别催实习.md)。

</td>
</tr>
</table>

除了实习，别的话也能替你说。讲法有五种：

<img src="docs/covers.jpg" alt="五类视频的封面。观念扭转：找不到工作，不是孩子不努力，是年头变了。提醒避坑：免费领鸡蛋，先别急着去。实用清单：孩子过年回家，这三句话千万别问。人生忠告：人过六十，先把自己顾好。故事：逼他考公三年，他不回家了，我才后悔。" width="100%">

<sub>这五张是封面示例，没有做成整条视频。本页的人物、图片和声音都由 AI 生成。</sub>

## 安装

| 要准备 | 说明 |
|---|---|
| 一个能在电脑上运行程序的 AI | Claude Code、Codex 或 Gemini CLI。ChatGPT、Gemini 的网页版不行 |
| Google 账号 | 用来做画面。要年满 18 岁，[中国大陆用不了](https://support.google.com/flow/answer/16353333) |
| 阿里云百炼账号 | 用来配音，支付宝或手机号就能登录 |
| Chrome 浏览器 | 目前只在 macOS 上试过 |

打开你的 AI，把这句话发过去：

```text
安装 https://github.com/Bacon-ge/dear-parents ，然后带我完成首次设置
```

<details>
<summary>给 AI 看的安装步骤（你不用管）</summary>

把整个仓库放进用户的 skill 目录，文件夹名叫 `dear-parents`，里面第一层就能看到 `SKILL.md`：

| 你是 | 放到 |
|---|---|
| Claude Code | `~/.claude/skills/dear-parents` |
| Codex | `~/.agents/skills/dear-parents` |
| Gemini CLI | `~/.gemini/skills/dear-parents` |

1. 有 git 就 `git clone --depth 1 https://github.com/Bacon-ge/dear-parents 目标文件夹`。没有 git 不用装，运行 `curl -L https://github.com/Bacon-ge/dear-parents/archive/refs/heads/main.tar.gz | tar xz`，把解出来的 `dear-parents-main` 改名放过去。别用 zip 包加 `unzip` 命令，中文文件名会出错。
2. 目标文件夹已经在了，先看是不是旧版：是就更新，不是就问用户，别直接覆盖。
3. 装好后直接读那里的 `SKILL.md`，按它带用户做首次设置，不用等重启。

</details>

第一次用，AI 会在对话里带你设好密钥、登录 Google、挑声音和老师的长相。密钥填在弹出的小窗里，密码你自己输，都不进对话。

以后想到什么就直接说：

```text
我想劝我妈别再买保健品了
想让我爸明白，现在找工作难，不是我不努力
提醒爷爷奶奶，领鸡蛋的讲座别去
```

它先问你几个问题，再写稿。稿子你点了头，才开始花钱做视频。做好的视频和封面在你用户文件夹下的 `dear-parents-videos` 里，发微信、发视频号都行。

## 能选什么

| | 自带的 | 不满意的话 |
|---|---|---|
| 讲法 | 观念扭转、提醒避坑、实用清单、人生忠告、故事 | 说清楚给谁看、想让他们做什么，它帮你挑 |
| 声音 | [女班主任](https://cdn.jsdelivr.net/gh/Bacon-ge/dear-parents@main/assets/voices/%E5%A5%B3%E7%8F%AD%E4%B8%BB%E4%BB%BB.mp3)、[邻家阿姨](https://cdn.jsdelivr.net/gh/Bacon-ge/dear-parents@main/assets/voices/%E9%82%BB%E5%AE%B6%E9%98%BF%E5%A7%A8.mp3)、[教导主任](https://cdn.jsdelivr.net/gh/Bacon-ge/dear-parents@main/assets/voices/%E6%95%99%E5%AF%BC%E4%B8%BB%E4%BB%BB.mp3)、[大学辅导员](https://cdn.jsdelivr.net/gh/Bacon-ge/dear-parents@main/assets/voices/%E5%A4%A7%E5%AD%A6%E8%BE%85%E5%AF%BC%E5%91%98.mp3)、[退休老师傅](https://cdn.jsdelivr.net/gh/Bacon-ge/dear-parents@main/assets/voices/%E9%80%80%E4%BC%91%E8%80%81%E5%B8%88%E5%82%85.mp3)，点开能试听 | 用一句话描述，比如“六十岁的阿姨，嗓门亮，说话快”，现造一个 |
| 形象 | 女班主任、教导主任、邻家阿姨、退休老师傅 | 描述长相和背景，让它画；也可以用 ChatGPT、Gemini 画好给它 |
| 长度 | 1 分多钟 | 2 分钟左右 |
| 嘴型 | 不对口型，靠手势和停顿配合声音，不另收钱 | 加钱对口型，价格在下面 |

## 花多少钱

一条 1 分 40 秒左右的视频：

| | 花费 | 说明 |
|---|---|---|
| **画面** | 40 点，0 元 | Google Flow 普通账号每天送 50 点；重做一段 10 点 |
| **配音** | 约 0.2 元 | 百炼，含查念错字 |
| **AI 写稿和操作** | 约 85 万到 180 万 token | 用订阅的，算在套餐额度里；按 token 付费的，看下面的算法 |
| **对口型**（可选） | 约 8 元 | 新开通百炼的，90 天内送 1800 秒，够对十几条 |

建议先看不对口型的成片，满意了再决定要不要加。样片没有对口型。

只用这两家，是因为我把常见的都查了一遍，它们最省钱：

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/cost-dark.svg">
  <img src="docs/cost-light.svg" alt="各家价格对比。画面：Google Flow 0 元，海螺 8.3 元，万相 9.6 元，Google Cloud Veo 10.7 元，可灵 19.2 元。配音，含造一个新声音：百炼 0.13 元，ElevenLabs 0.33 元，MiniMax 10.2 元，豆包 138.1 元。对口型 100 秒：百炼 8 元，可灵 10.1 元，sync.so 40.2 元，OmniHuman 2.0 50 元。" width="100%">
</picture>

<details>
<summary>价格出处和算法</summary>

2026 年 12 月 22 日查自各家官网，都是用多少算多少的价，没算重做。1 美元按 6.706 元算。图里三组横条各按各的刻度画。

**画面**，4 段，每段 8 秒

| 服务 | 单价 | 合计 |
|---|---|---|
| [Flow · Veo 3.1 Lite](https://support.google.com/flow/answer/16526234) | 10 点/段 | 40 点，0 元 |
| [海螺 H3-Lite 768P](https://platform.minimax.cn/docs/guides/pricing-paygo) | 0.26 元/秒 | 8.32 元 |
| [万相 2.6 Flash 720P 有声](https://help.aliyun.com/zh/model-studio/model-pricing) | 0.3 元/秒 | 9.60 元 |
| [Google Cloud · Veo 3.1 Lite 720p](https://cloud.google.com/vertex-ai/generative-ai/pricing) | 0.05 美元/秒 | 10.73 元 |
| [可灵 4.0 Flash 720p](https://klingai.com/document-api/pricing/base/video.md) | 0.6 元/秒 | 19.20 元 |

**配音**，450 个汉字加约 60 个标点。百炼、豆包、MiniMax 一个汉字算 2 个字符，ElevenLabs 按 1 个算

| 服务 | 合成 | 造一个新声音 | 第一条合计 |
|---|---|---|---|
| [百炼 qwen-audio-3.1-tts-plus](https://help.aliyun.com/zh/model-studio/model-pricing) | 1.4 元/万字符 | 免费 | 0.13 元 |
| [ElevenLabs v3](https://elevenlabs.io/pricing/api) | 0.08 美元/千字符 | 按试听字数收，算 100 字 | 0.33 元 |
| [MiniMax speech-2.8-hd](https://platform.minimax.cn/docs/guides/pricing-paygo) | 3.5 元/万字符 | 9.9 元 | 10.24 元 |
| [豆包语音合成 3.0](https://docs.volcengine.com/docs/6561/1359370) | 1.5 元/万字符 | 138 元 | 138.14 元 |

配音做完，还会用百炼把声音听写一遍，查有没有念错，0.00022 元/秒，一条约 3 分钱。

**对口型**，100 秒

| 服务 | 单价 | 合计 |
|---|---|---|
| [百炼 VideoRetalk](https://help.aliyun.com/zh/model-studio/videoretalk) | 0.08 元/秒，失败不收 | 8 元 |
| [可灵对口型](https://klingai.com/document-api/pricing/base/video.md) | 0.5 元/5 秒，另收人脸识别 0.05 元 | 10.05 元 |
| [sync.so lipsync-2](https://sync.so/pricing) | 0.002 美元/帧，按每秒 30 帧，另收月费 | 40.24 元 |
| [OmniHuman 2.0](https://docs.volcengine.com/docs/jimeng-ai/omni-human20-body-detection-interface-documentation?lang=zh)，用一张图直接生成 | 0.5 元/秒 | 50 元 |

**token**，按各步要读写的文件大小推算，没有实测，换一个 AI 会有出入

| | 顺利 | 查资料多、改稿多 |
|---|---|---|
| 新读和新写的内容 | 约 3 万 | 约 7 万 |
| 加上每走一步重读前文 | 累计约 85 万 | 累计约 180 万 |

大头是重读前文，多数 AI 对这部分只收很低的缓存价。做新视频时开一个新对话，会更省。

样片用了 6 段画面，合 60 点。那是早一版的做法，现在默认 4 段。

</details>

## 用之前要知道

- Flow 没给个人留程序接口，这里是脚本帮你点网页。Google 页面一改就可能失灵，账号也有被限制的风险。碰到人机验证，脚本会停下来等你。
- 一条视频是用 4 到 5 段 8 秒的画面反复拼的，看久了能看出重复。

## 伦理说明

公开发布时，请声明内容由 AI 生成。成片画面上没有加 AI 标识，发到视频号、抖音这类平台时，要打开平台的 AI 生成声明。中国的[《人工智能生成合成内容标识办法》](https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm)要求发布的人主动声明，欧盟也有[披露规定](https://digital-strategy.ec.europa.eu/en/faqs/transparency-obligations-under-article-50-ai-act)，别的地方请查当地要求。

## 许可

[MIT](LICENSE)
