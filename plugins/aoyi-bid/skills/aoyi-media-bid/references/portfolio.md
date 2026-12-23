# 采购人研究与作品清单

涉及 Word 另行排版导出预览时，在作品封存前将实际用到的 PNG 或 JPEG 以 `word_preview` 登记。按[入稿与交付](deliverables.md)核同版对象，另审预览是否与源件一致。

按包记录，由执行者填写。只做局部研究、创意片段或审图时取对应部分。研究转入自主创作时按[问题选法](select.md)和[比稿流程](creative.md)执行，按[图件与 Demo](visuals.md)选工具、交实物。评审先看作品，指出支持评分的可见事实，再看说明。图文、时长、权利或成品不符就退回对应工序。

## 从原件提出三个问题

本包让谁在何时做什么？去年的做法哪些能延续？评委会从作品里查什么？先核本次文件、答疑与更正。允许联网时按需查采购人官网、公共采购原站、官方账号、历届活动和公开结果。可先看近三年，机构更名、项目拆分、预算口径变化和渠道停用分开记录。资金、受众、交付范围不同不直接类比。

- 只取本包相关事实。记标题、链接或文件名、发布或适用时间、页码或段落、摘录范围和实际核对日。区分预算、成交与履约。搜索摘要只作线索。
- 观察和推断分开。某时段未见账号发布，不能推断未执行、原因或预算偏好。列能推翻判断的证据、验证办法及替代方向。证据不足暂停相关创作，给补证或限定材料等选项，等负责人选择。
- 每项关键策略引用事实编号，指出据此改了哪个画面、动作、触点或成本项。无来源的创意假设写明推演。

## 建清单和绑定文件

在技能目录运行[作品复核](../scripts/portfolio.py)，路径换成工作区当前包版本。依次新建、填表、绑定、实审、核查。系列分派前另跑下文的 brief。

```sh
python3 scripts/portfolio.py init 工作区/demo-01/R0001/portfolio.json --package demo-01 --revision 1
python3 scripts/portfolio.py seal 工作区/demo-01/R0001/portfolio.json
python3 scripts/portfolio.py check 工作区/demo-01/R0001/portfolio.json
```


- `init` 仅新建。scope、industry、basis 写范围、行业及依据。research 各项填 id、source、location、checked（实际核对日 YYYY-MM-DD）、fact，推断 inference 须有 verify。可直接引用采购条款。strategy 写 audience、decision、action，evidence 列事实编号。受限无可核事实时 research 与 evidence 均为空数组，填 research_limit 和待验证假设。
- `required` 各项填唯一 id、clause、kind、正整数 count 和 spec。kind 可用主视觉、海报、包装、品牌、文创、分镜、影片、新媒体、展陈、舞美、导视、媒介、交互界面、流程图、架构图、关系图、视觉样稿、排期、其他。按原件计件或套，共用作品合并条款定位，组合交付另核构成。源件、镜头和母版不拆增件数。无需作品时 required、works 留空数组，填 no_works_reason。
- `works` 每件填 item 对应条目 id，file 写包版目录内实际文件相对路径，purpose 写用途，credit 写制作者、工具与来源，rights 写授权范围。原生源件和预览同版保存。按下面适用类型补字段。
- `seal` 前 status 为“待核”，review 留空。脚本核常用文件头、数量、完全重复文件、字段和版本，生成同目录 portfolio.bound.json。逐件打开核构图、文字、比例、来源、授权、AI 限制和用途，另核原生格式、字体、实物、播放和测试结果。review 写本件观察，同系列不能照抄。符合后才改 status 为“通过”，运行 check。脚本不能证明画面同源、权利成立或操作成功。绑定后事实、文件或说明改变另开版重审。旧记录沿用原验法，续作补齐适用字段。

## 按作品类型补记录

- **原创画面、画面分镜、视觉 Demo**　required 加 `"render":"imagegen"`。该字段只说明制作类型。credit 据实写实际工具、模型及来源，rights 留授权依据，重点画面按[出图条件](visuals.md)核对。脚本无法单凭图片判断生成模型。单张 PNG、JPG 或 WebP 可直接登记 file。多图或另行排版时 works 用 images 数组列实际原图相对路径。分镜另按下节登记，shots 每镜 image 对应 images 中的画面。确需回放或呼应时，后镜 reuse 写依据。逐镜核实。
- **自编逻辑图**　流程图、架构图、关系图自动核 SVG，其他逻辑图可加 `"render":"svg"`。file 直接填 SVG，另送预览时可写 `"file":"图件/信号.png","svg":"图件/信号.svg"` 或用 PDF 预览。校验不用于采购原件、字标或含照片的混合画面。
- **交互界面**　required 的 kind 填“交互界面”，covers 数组关联 interfaces 中设计任务的需求号或评分项键，如 `["F11"]`。每件 works 登记实际预览和 ux。surface、goal 写承载端和目标，entry、action、result、recovery 分别写入口、操作、结果、失败恢复，label 为主按钮原文。type 选 mockup、prototype 或 actual。原型另填 test，记实际路径、结果与打开位置。按[界面验收](interaction.md)实测。
- **重点场景**　先完成[场景复核](scene-review.md)。required 加 `"spatial":true`，scene 填该套 review.json 相对路径，顶层 scenes 汇总各套路径。file 登记已送审原图，脚本逐图对摘要。另附排版稿单独按套登记。工作区联合检查逐套复核。
- **排期**　[路线图、日历和换场时间轴](schedule.md)用 kind 为“排期”的一项登记，不填 render。file 直接写可编辑 XLSX、DOCX 或 PPTX 路径，交预览时可写 `"file":"图件/排期.pdf","schedule_source":"底表/排期.xlsx"`。两者同版绑定，只计一件。另行核起止、审批、数量和时差。其他指定软件按采购格式交源文件，用“其他”登记可读预览并逐件复核源文件。
- **其他原件**　数据图表、实机截图或录屏、模型视图、实拍及指定原件不加 render。原型、视频和组合交付另核实际运行件、剪辑源及采购指定格式。

## 系列母版和影视时码

同系列自主视觉作品两件及以上或采购明确要求套系时启用[系列母版](art-direction.md)。纯执行、单件且无套系要求时免填。

1. 顶层 art 数组每套填 id、字符串 version、master（本版 PNG、JPG、WebP、SVG 或 PDF 主稿预览）、approval（选定记录或规范出处）和 rights。symbol 写核心与辅助图形，palette 写色值及用途，typeface 写字形层次与许可字体，layout 写主体、留白与可变部分。
2. 分派前运行 `python3 -B scripts/portfolio.py brief 工作区/demo-01/R0001/portfolio.json`，发同版主稿和实际摘要。required 用 series 引用系列 id，独立件用 outside_series 说明依据。各件 works 的 visual 填 series、version、master_sha256 与载体适配 adapt。换版重审，不能只改摘要。

影视按需单独登记。只交导演阐述时不虚构影片。required 的 film 用 board 表示分镜、clip 表示样片，精确指定片长时填 exact_ms。clip 内审用可播放 MP4。works 的 film 写 choice、light、sound、production、duration_ms 和 shots，依次记录导演取舍、光线、声音、制作依赖、总片长和镜头数组。每镜 start_ms、end_ms 用自零连续递增的整数毫秒，叠化只算一次，末镜止点等于片长。frame 写景别和机位运动，action 写动作，audio 写对白、现场声或静音。
