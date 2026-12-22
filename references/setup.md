# 首次设置（只做一次）
**先查电脑**，缺什么一次说清，用户同意再装：
- uv：按 https://docs.astral.sh/uv/ 的官方方法装，不要管理员密码。刚装完找不到命令，用完整路径：`~/.local/bin/uv`，Windows 是 `%USERPROFILE%\.local\bin\uv.exe`。不用另装 Python。
- Google Chrome：没有就请用户到 https://www.google.com/chrome/ 下载。
- 第一次运行会下载约 150 MB 组件，给够时间。你的工具有沙盒时，申请放行：联网、打开 Chrome、读写 `~/.dear-parents` 和 `~/dear-parents-videos`。

**再问他能不能用 Google Flow**（年满 18 岁，所在地区支持）。不能用就停下说清楚，别让他白开通百炼。能用就讲明白要用什么：
> 声音用阿里云百炼，画面用 Google Flow。百炼造声音不收费，一条视频配音一两毛钱。Flow 普通账号每天送 50 点，一条视频约 40 点。别家做同样的画面要八块到二十块。

1. **密钥**：请他打开 https://bailian.console.aliyun.com/ ，用支付宝或手机号登录，按提示开通；地域选“华北2（北京）”，创建 API Key 并复制。他说好了，你运行 `et.py key`，电脑上弹出小窗，他粘贴保存。不要让他把密钥发到对话里；发了就提醒他作废重建。不要读 `~/.dear-parents/key.json`。
2. **登录 Flow**：先说“会打开一个单独的 Chrome 窗口，你在里面登录 Google，密码只有你自己输入。以后由脚本替你点网页，Google 改版可能失效，账号也有可能被限制”，他同意再运行 `et.py flow-login`。没登完就再跑一次。不问账号、密码、验证码。
3. **声音**：问他想让爸妈觉得是谁在说话：老师、邻居，还是过来人？`et.py voices` 列出五种，推荐两个，用 `et.py show 文件` 放给他听。选好后 `et.py use voice 名字`。
   都不满意就现造：`et.py voice-new 名字 --gender 女 --prompt "年纪、身份感、音色、语速、情绪、避免什么"`，写法看 `assets/voices.json`。不对就问哪里不对，改描述再造。
4. **形象**：性别和声音一致，没主意就推荐女班主任。自带女班主任、教导主任、邻家阿姨、退休老师傅，`et.py face-draw 名字` 在 Flow 里画两张，0 点。
   想要别的：`et.py face-new 名字 --gender 女 --who "…" --room "…" --en "…"`，写法看 `assets/faces.json`。想用别的画图工具，就用它给的提示词，9:16，画好后 `et.py face-add 图片 --look 名字`。
   你打开图看：双手完整露在桌面上、五根手指、没有文字。合格的给用户挑，选好后 `et.py use face 编号`。
