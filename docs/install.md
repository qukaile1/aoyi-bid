# 安装与使用说明

## 首次安装或升级独立版

建议先结束当前项目。V3.1.0 需手动接入一次，V3.2.0 起新任务会检查正式版。**未改动的 V3.1.0 和 V3.2.0 独立版可直接升级，旧目录会自动备份。** 已自行修改的版本请保留原件，让维护者核对差异。新同事按同样步骤安装。

1. 电脑准备好 Codex 和 Python 3（建议 3.10 或更高）。从[正式发布页](https://github.com/qukaile1/aoyi-bid/releases/latest)下载 `aoyi-media-bid.zip`。无需 GitHub 账号、令牌或 Git。下载同一发布页的 `SHA256SUMS`，可让 Codex 先核对压缩包的 SHA-256。若不一致，停止并重新获取。
2. 解压到新目录，在 Codex 打开可以看见 `aoyi-media-bid` 文件夹和本说明的目录。发送下面的安装指令。
3. 看到“安装并复核通过”或“已安装相同版本”后，另开会话，输入 `$aoyi-media-bid 请说明你当前使用的版本和更新检查结果`。看不到技能时先重启 Codex。请保留提示中的旧版备份位置。

> 请确认当前文件夹是奥意标书助手的正式安装包。若已有插件版，请停止并提示我。否则用 Python 3 运行 aoyi-media-bid/scripts/setup_skill.py --upgrade ，报告安装版本和备份位置。若提示本地有修改，请保留原目录。

## 日常使用

每个项目建议另开会话，附上完整采购文件、附件、答疑和最新更正。说明项目、标包及允许使用的资料。以下示例可直接复制。

- `$aoyi-media-bid 先解析一标段的项目内容、截止时间、评分重点、资格要求和缺件，只使用本次附件。`
- `$aoyi-media-bid 按最高档要求列目录，试写其中一项技术样章，另列评分差距和应补证明。`
- `$aoyi-media-bid 编制一标段整包预审稿。按需制作图示和三维效果图。合册后核对 Word 与 PDF 的实际页数，列出未满足的条款。`

原表、暗标和外部页数限制优先。样章只核本次范围。整本按每包至少 600 个有效页的内部目标复核。需人工核对企业证明、方案可执行性、材料授权、报价、签章和送达。请勿将标书发到 GitHub。

## 有空间设计时

> $aoyi-media-bid 只做一标段的空间方案。先按评分办法说明每张图要证明什么，再用同一模型出主图、鸟瞰、正面、侧透、人视、细部、夜景和平面图。交可编辑源，逐图做艺术和工程复核，列出不能确认的条件。

按招标硬要求和设计范围选图，白天项目可说明免做夜景的依据。新版支持实做模型、逐图退改和交付前复核。请把场地底图、可用尺寸、预算边界和已获授权的素材一并提供。只做概念时会标出假设。

普通编标不依赖渲染软件。建模出图要有可用三维工具。可选的 GLB 本地出图脚本还需 Node.js、Three.js、Playwright 和 Chromium，安装包不含这些第三方工具。缺环境时按实报告未完成项。核查脚本只验证文件和记录，审批、报价和施工需另行确认。

## 每次任务的更新检查

开始新任务时，技能先要求 Codex 运行一次版本检查。发现新版只提醒，继续使用本机版本。要切换版本，请在新任务开始前明确说以下内容。

> 请检查并升级奥意标书助手到最新正式版。先确认安装方式，只更新现用方式。检查下载校验值，保留原目录备份和本地改动。升级后报告版本，勿改动投标文件。

检查脚本仅读取本机技能清单，向 GitHub 查询最新非预发布版的三段式版本号。API 不可用时只检查官方发布页的跳转目标，不执行远端内容。断网或超时沿用本地版。离线环境可设置 `AOYI_BID_OFFLINE=1` 或要求本次跳过，不影响本地编标。没有脚本权限时只报告未检查。更新后请另开会话核对版本。正式发布前后可能存在短暂缓存延迟。

## 给技术同事

独立安装在解压目录执行以下命令。macOS/Linux 用 `python3`，Windows 可换成 `py -3`。两条命令分别负责本地校验和新装或升级。已安装目录位于 `$CODEX_HOME/skills/aoyi-media-bid`，未设置时使用用户目录下的 `.codex`。先校验后备份，失败会尝试复原。恢复时先将当前版移到技能目录外，再将对应备份下的整个 `aoyi-media-bid` 文件夹移回原位。

```sh
python3 aoyi-media-bid/scripts/setup_skill.py
python3 aoyi-media-bid/scripts/setup_skill.py --upgrade
```

只允许全新安装时改用 `--install`。默认备份在 `$CODEX_HOME/skill-backups/`。从仓库源码运行时，在上述路径前追加 `plugins/aoyi-bid/skills/`。在已安装技能目录中可单独运行 `python3 -B scripts/check_update.py --json` 或附加 `--offline`。不要用旧解压目录的脚本判断已装版本。

**可选的插件市场方式**适合已配置 Git 与 Codex CLI 的团队。独立版用户不要再安装第二份。插件版使用市场更新，不在插件缓存中运行独立安装脚本。此方式跟踪 main 分支，主分支只用于发布已测试内容。

```sh
codex plugin marketplace add https://github.com/qukaile1/aoyi-bid.git --ref main
codex plugin add aoyi-bid@aoyi-public
```

更新执行 `codex plugin marketplace upgrade aoyi-public`，核实无错误后另开会话查看实际加载版本。可从技能列表选用奥意传媒标书助手。部分客户端显示为 `$aoyi-bid:aoyi-media-bid`。详情见 [Codex 插件市场文档](https://developers.openai.com/plugins/build/plugins#add-a-marketplace-from-the-cli)。

安装、选法、清单、GLB 结构和更新检查用 Python 标准库。创建 Word 需要 python-docx，版式检查需要 pypdf，有效页复核优先 pypdfium2，也可用 pypdf。渲染、绘图、建模、字体和企业资料源按本机条件准备。安装程序不会自动安装这些工具。
