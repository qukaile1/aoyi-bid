# 奥意传媒标书助手 · Aoyi Bid

面向文旅、活动、政务宣传与品牌项目的中文 Codex Skill。助手按评分标准拆解招标文件、制作样稿、核对证据和排版，项目负责人掌握取舍。

**[下载团队安装包](https://github.com/qukaile1/aoyi-bid/releases/latest/download/aoyi-media-bid.zip)**　·　[一页说明](docs/quickstart.pdf)　·　[安装与升级](docs/install.md)　·　[版本记录](CHANGELOG.md)

## V5.2.0 怎么用

开始编制整包中的技术方案、技术标、样章或单独的创意与技术试写前，若你没说明创作方向，助手会先问一句。

> 这个项目之前有可沿用的方案吗？是基于原方案深化，还是从头策划？

- **基于原方案深化**　指定采用的版本。助手先通读，再按每项最高档要求补足执行、分工和验收。缺原稿时先补文件。
- **从头策划**　直接按采购要求重新构思，无须交旧方案。

只说“有方案”仍需确认是否沿用。未附文件或未答复时，助手不代选。已说明方向、续写沿用已确认选择，或只做招标解析、商务核对时，不再问这道题。

### 排期与选稿

> $aoyi-media-bid 沿用附件中的活动方案，先给一页项目路线图。把审样、出片、投放、联排、撤场、验收和售后排在一起，放大最紧的一段。请保留可编辑底表，工期有冲突就给选项。

- **项目排期**　多阶段任务优先看[Roadmap 与关键交接](plugins/aoyi-bid/skills/aoyi-media-bid/references/schedule.md)。看工期依赖用甘特图，追发布用节奏图或内容日历，换场按分钟核机动和缺口。
- **创意总监审稿**　有创作空间时，按[项目选择飞机稿和样机](plugins/aoyi-bid/skills/aoyi-media-bid/references/art-direction.md)。参考三个奖项的[内部审稿问题](plugins/aoyi-bid/skills/aoyi-media-bid/references/creative.md)，先看作品、给退改条件，再由负责人选方向。沿用已定方案时不重新比稿。六岗评审保持独立。
- **重点视觉**　优先核实指定的 Google Imagen 接入、权限和素材范围。安装包不含模型服务或凭证。缺条件时先暂停相应画面，等你从可行方案中选择。禁止用 SVG 代画或冒称使用指定模型。排期、原件核查等独立任务继续。

### 交付与升级

- **交付范围**　默认正文只有技术标和商务标。采购文件指定的模板、原表、必交件和分册规则优先。评分核对表、取材记录和内部待办留在工作区。
- **篇幅和版式**　重点方案展开写，简单事项说清即可。排期保留可编辑底表，交接和退回路径可用流程图。自编正文按[公文版式](plugins/aoyi-bid/skills/aoyi-media-bid/references/official.md)编排，页码用 Word 页脚域，必要的页眉写入页眉区。
- **升级旧版**　未改动的 V5.1.2 独立版可直接升级，安装程序会备份旧目录。插件版按原市场渠道更新。旧任务保留原稿和决定，续写前先核对版本与资料变化。

## 整包默认用 B 模式协同

整包编制时，**B 模式**请人确认是否参投、创意方向、标书规划、代表性样章、商务方案和最终预审稿。项目研究和模拟评审没有疑点时可继续。希望每个阶段都确认可选 A，只做指定的一步可选 C。

**三种模式下，核对获准材料后仍拿不准，助手都要停下相关工作。** 助手合并同一标包、同一版、同阶段的独立问题，说明选项、推荐理由和影响。已确认且依据未变的事项不重复问。未回复不视为同意。选择按标包和版次记录，撤回决定或依据改变后重新确认受影响的事项。详见[协同规则](plugins/aoyi-bid/skills/aoyi-media-bid/references/collaboration.md)。

## 批量任务

> $aoyi-media-bid 只用这批线索和附件，按项目和包号分别研判，列最早期限、冲突和缺件。分别等我确认参投范围，保留各包续写位置。

- [分包工作区](plugins/aoyi-bid/skills/aoyi-media-bid/references/workbench.md)支持本地线索表、分包并行、文件变化提示、返修与联合检查。
- [采购人研究与作品](plugins/aoyi-bid/skills/aoyi-media-bid/references/portfolio.md)把事实、推断、创意与实物关联。涵盖农业与教育场景。
- [长篇一致性](plugins/aoyi-bid/skills/aoyi-media-bid/references/manuscript.md)检查复用风险和共享数字。[商务](plugins/aoyi-bid/skills/aoyi-media-bid/references/commercial.md)核本包证明、案例、成本与报价。
- [六岗模拟评审](plugins/aoyi-bid/skills/aoyi-media-bid/references/panel.md)保留依据、分歧和返工意见。[真实结果复盘](plugins/aoyi-bid/skills/aoyi-media-bid/references/outcomes.md)另记来源与未知数据。
- [履约推演](plugins/aoyi-bid/skills/aoyi-media-bid/references/rehearsal.md)复核排期与资源。[评审试读](plugins/aoyi-bid/skills/aoyi-media-bid/references/reading.md)从评分条款追到正文、作品和证明，可核对跨相邻两页的引文。

## 三步开始

1. 下载上方的安装包并解压。公开下载无需 GitHub 账号。打开 Codex，选择解压后包含 `aoyi-media-bid` 的文件夹。
2. 将下面一段发给 Codex。旧版独立安装的同事也可使用这条指令。请对照[正式发布页](https://github.com/qukaile1/aoyi-bid/releases/latest)的 SHA256SUMS 核验下载文件，勿混用插件和独立安装。
3. 看到安装成功或同版已安装，另开会话，附采购文件、附件及最新更正，写明标包和所需范围。

> 请先核对来源和安装方式。已有插件版或本地改动时停下，保留原件。否则用 Python 3 运行 aoyi-media-bid/scripts/setup_skill.py --upgrade ，告诉我安装版本和备份位置。

## 直接复制一句

**在原方案上扩写**

> $aoyi-media-bid 只交技术标和商务标。先读完我附的原方案，再按评分办法和技术要求扩写。保留原定主题、活动安排和数量。碰到冲突先告诉我。重点写清现场怎么执行和验收，排期看路线图和交期明细，审核退回路径用流程图。

**从头策划**

> $aoyi-media-bid 一标段从头策划，不沿用旧方案。按本次采购文件和评分要求，先试写一节活动策划。

**只改一个评分项**

> $aoyi-media-bid 只用附件，按活动安全这一项的最高档和技术要求，改写我标出的两段。保留原有人员和时限，缺少的依据单列，其余章节不动。

**C 模式，只做招标解析**

> $aoyi-media-bid 用 C 模式，只审读一标段，把硬门槛、截止时间、评分办法、必交材料和现有缺口分别列明。只使用本次附件。

**A 模式，每个阶段确认**

> $aoyi-media-bid 用 A 模式做一标段。每阶段给我成果、风险、需要谁决定和下一步，等我确认。技术标先做代表性样章。

**先看空间创意**

> $aoyi-media-bid 只做一标段的空间方案。先按评分办法说明每张图要证明什么，再用同一模型出主图、鸟瞰、正面、侧透、人视、细部、夜景和平面图。交可编辑源，逐图做艺术和工程复核，列出不能确认的条件。

**B 模式，编制整包**

> $aoyi-media-bid 请编制一标段整包预审稿。先研判是否值得投，等确认后按最高档逐条写。样章经我确认再展开，按采购指定格式和公文版式合册，报告实际有效页数及缺件。

## 助手会做什么

- 把评分办法、技术要求和合同履约义务对应到具体章节。缺证明时明确报缺，综合评分项不虚构子分。
- 按采购内容和受众问题[选择创意方法](plugins/aoyi-bid/skills/aoyi-media-bid/references/select.md)，形成可执行的脚本、传播节奏和验收材料。展陈、活动与舞美项目按[空间美术指导](plugins/aoyi-bid/skills/aoyi-media-bid/references/spatial-art.md)落实到轮廓、材料和灯光。从[同一模型出图](plugins/aoyi-bid/skills/aoyi-media-bid/references/modeling.md)，按[评审记录](plugins/aoyi-bid/skills/aoyi-media-bid/references/scene-review.md)核对视角、质量和成本。
- [画面、分镜与演示](plugins/aoyi-bid/skills/aoyi-media-bid/references/visuals.md)按交付要求制作。流程图、架构图用可编辑 SVG。交互页面体现操作与反馈，要求点击时需制作并实测原型。
- 交付可编辑 Word 预审稿。按内容决定各节篇幅，不平分字数或页数。指定模板和限页优先。**每个标包整本至少 600 个有效页是奥意内部目标**，不代表采购法规要求。样章只按本次范围统计。
- 识别缺件和版本差异。结果须由经办人复核，尤其是报价、团队、业绩、版权、签章和送达。助手不会自行递交或承诺中标。

## 更新与隐私

V3.2.0 起，在 Codex 调用本技能开始新的编标任务时，技能指示 Codex 先运行只读脚本，检查当前版本和本仓库最新正式发布号。新版本先提醒，用户明确要求后再升级。同一任务的续写不反复检查。无后台常驻进程，无权执行脚本或网络不可用时将说明检查状态，继续本地工作。**原有 V3.1.0 独立版需要先升级一次。**

版本检查仅访问 GitHub 的固定公开端点，不读取标书、不上传项目资料、账号或本机版本。网站可见正常网络请求信息。保密项目可声明“本次离线，不检查更新”，或预先设置 `AOYI_BID_OFFLINE=1`。离线设置也会限制技能脚本的在线取材。Codex、企业资料库和第三方工具的权限及数据处理分别管理。

仓库不包含企业资质、合同、案例原件、凭据、独立字体文件或客户素材。使用 IMA 须单独接入并授权，只读本次允许的资料。明确要求“只用本次附件”时不读取内部资料库或本地副本。请勿在 GitHub 问题、讨论或提交中附上真实标书、个人信息和报价底稿。

## 维护与许可

[发布与验证](docs/releasing.md) · [主技能](plugins/aoyi-bid/skills/aoyi-media-bid/SKILL.md) · [MIT 许可证](LICENSE)

许可适用于本仓库原创代码与文档。第三方名称、公开方法与案例用于说明，不代表授权、合作或背书。第三方原件、软件、字体及生成素材按各自许可与项目要求使用。
