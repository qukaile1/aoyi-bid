# 奥意传媒标书助手 · Aoyi Bid

一套面向文旅、活动、政务宣传与品牌项目的中文 Codex Skill。读入采购文件后，先讲清采购任务、资格条件和容易失分的地方，再按评审标准逐项写作、核对证据、排版成册。

**[下载团队安装包](https://github.com/qukaile1/aoyi-bid/releases/latest/download/aoyi-media-bid.zip)**　·　[一页说明](docs/quickstart.pdf)　·　[安装与升级](docs/install.md)　·　[版本记录](CHANGELOG.md)

## V4.0 可以直接做什么

> $aoyi-media-bid 只用这批线索和附件，按项目和包号分别研判，列最早期限、冲突和缺件。选定范围后按最高档写，实际出样，做六岗评审和数量、成本、报价交叉检查，保留续写位置。

- [分包工作区](plugins/aoyi-bid/skills/aoyi-media-bid/references/workbench.md)支持本地线索表、分包并行、文件变化提示、返修与联合检查。
- [采购人研究与作品](plugins/aoyi-bid/skills/aoyi-media-bid/references/portfolio.md)把事实、推断、创意与实物关联。新增农业与教育场景。
- [长篇一致性](plugins/aoyi-bid/skills/aoyi-media-bid/references/manuscript.md)检查复用风险和共享数字。[商务](plugins/aoyi-bid/skills/aoyi-media-bid/references/commercial.md)核本包证明、案例、成本与报价。
- [六岗模拟评审](plugins/aoyi-bid/skills/aoyi-media-bid/references/panel.md)保留依据、分歧和返工意见。[真实结果复盘](plugins/aoyi-bid/skills/aoyi-media-bid/references/outcomes.md)另记来源与未知数据。
- [升级计划与验收范围](docs/v4-plan.md)说明从线索到复盘的分工和验证边界。工具不会自动登录 LeadFlow 或 IMA，不代替独立审稿、审批或递交。

## 三步开始

1. 下载上方的安装包并解压。公开下载无需 GitHub 账号。打开 Codex，选择解压后包含 `aoyi-media-bid` 的文件夹。
2. 将下面一段发给 Codex。旧版独立安装的同事也可使用这条指令。建议对照[正式发布页](https://github.com/qukaile1/aoyi-bid/releases/latest)的 SHA256SUMS 核验下载文件，勿混用插件和独立安装。
3. 看到安装成功或同版已安装，另开会话，附采购文件、附件及最新更正，写明标包和所需范围。

> 请先检查解压目录中的奥意标书助手，用 Python 3 运行 aoyi-media-bid/scripts/setup_skill.py --upgrade 。新装或备份升级独立版后，告诉我版本和结果。发现本地修改或已用插件版就先停止，不覆盖。

## 直接复制一句

**先判断值不值得投**

> $aoyi-media-bid 请审读一标段，把硬门槛、截止时间、评分办法、必交材料和现有缺口分别列明。只使用本次附件。

**先看写法**

> $aoyi-media-bid 按技术评分项逐条列目录，选分值最高的一项写出样章。说明最高档还缺哪些证明，另附内部审稿意见。

**先看空间创意**

> $aoyi-media-bid 只做一标段的空间方案。先按评分办法说明每张图要证明什么，再用同一模型出主图、鸟瞰、正面、侧透、人视、细部、夜景和平面图。交可编辑源，逐图做艺术和工程复核，列出不能确认的条件。

**编制整包**

> $aoyi-media-bid 请编制一标段整包预审稿。按评分办法最高档逐项写，空间方案按需建模出图，使用指定格式，其他自编内容按公文版式合册，逐包报告实际有效页数和缺件。

## 助手会做什么

- 把评分办法、技术要求和合同履约义务对应到具体章节。缺证明时明确报缺，综合评分项不虚构子分。
- 按采购内容选择创意方法，形成可执行的脚本、传播节奏和验收材料。展陈、活动与舞美项目按[空间美术指导](plugins/aoyi-bid/skills/aoyi-media-bid/references/spatial-art.md)落实到轮廓、材料和灯光。从[同一模型出图](plugins/aoyi-bid/skills/aoyi-media-bid/references/modeling.md)，按[评审记录](plugins/aoyi-bid/skills/aoyi-media-bid/references/scene-review.md)核对视角、质量和成本。
- 交付可编辑 Word 预审稿和独立内部核对材料。指定模板和限页优先，普通技术正文以段落和作品为主。**每个标包整本至少 600 个有效页是奥意内部目标**，不代表采购法规要求。样章只按本次范围统计。
- 识别缺件和版本差异。结果须由经办人复核，尤其是报价、团队、业绩、版权、签章和送达。助手不会自行递交或承诺中标。

## 更新与隐私

V3.2.0 起，在 Codex 调用本技能开始新的编标任务时，技能指示 Codex 先运行只读脚本，检查当前版本和本仓库最新正式发布号。新版本先提醒，用户明确要求后再升级。同一任务的续写不反复检查。无后台常驻进程，无权执行脚本或网络不可用时将说明检查状态，继续本地工作。**原有 V3.1.0 独立版需要先升级一次。**

版本检查仅访问 GitHub 的固定公开端点，不读取标书、不上传项目资料、账号或本机版本。网站可见正常网络请求信息。保密项目可声明“本次离线，不检查更新”，或预先设置 `AOYI_BID_OFFLINE=1`。该选项仅控制版本检查。Codex、企业资料库和第三方工具的权限及数据处理分别管理。

仓库不包含企业资质、合同、案例原件、凭据、字体或客户素材。使用 IMA 等资料源须单独接入并授权。请勿在 GitHub 问题、讨论或提交中附上真实标书、个人信息和报价底稿。

## 维护与许可

[发布与验证](docs/releasing.md) · [主技能](plugins/aoyi-bid/skills/aoyi-media-bid/SKILL.md) · [MIT 许可证](LICENSE)

许可适用于本仓库原创代码与文档。第三方名称、公开方法与案例用于说明，不代表授权、合作或背书。第三方原件、软件、字体及生成素材按各自许可与项目要求使用。
