# 整包能力评估与分阶段验收

每个标包独立执行。由助手维护以下记录，不把表单交给同事填写，不随标递交。仅做局部稿、单项评审或前期研究，按指定范围查原件和实际成果，不据此宣布整包完成。无权使用的资料不得读取。

## 开始与接续

先按[工作区](workbench.md)建立或恢复批次，按[协同规则](collaboration.md)核当前步骤。B 模式沿用六次关键决定。拿不准就带上原文位置、可行选项、推荐理由和影响，先停相关动作，已回答且依据未变不重问。不要把 35 项逐条交给用户点选。

从首轮解析就对照[能力目录](../scripts/registry.py)查缺。先核本包、附件、更正及否决条件，确认技术起点和创意权限。逐条拆出采购事项与评分最高档要素，分别编稳定编号，不能把一段多项折成一个笼统编号。总编反向通读原件，核目录外要求有无遗漏。研究阶段用临时清单。整包正式规划时按[派工](propagation.md)生成本版文件。以下命令在技能根目录执行，示例的 R0001 换成本版路径，文件名相对本版，示例不取内部资料。

```sh
python3 scripts/propagation.py plan R0001/volume.json R0001/signal.json --source none
python3 scripts/capabilities.py status R0001
```

标准整包派工会同时生成 capabilities.json 和 answers.json。研究、片段不生成。仅当新版本整包派工的空模板生成中断，才用 `capabilities.py init R0001` 补建。不得借此替换旧记录。

## 总编先定范围

核对 capabilities.json 的每一行。先看原件要评什么、需要看见什么，再看系统建议。写“各阶段起止时间和前后依赖”就查排期与工序关系，写“谁拍摄、谁剪辑、何时移交原片”就查人员分工表。仅投放已有成片不能自行加拍。没有触发词仍须判断，发现漏派或误派先改规划、重新分节派工，不能只改状态。

- **必须执行**　明确要求及已派必做项不能下调。对照各节 outputs、责任岗和 guide 完成实际成果。
- **建议执行**　在 take 写布尔值。采纳即进入阶段验收，不采纳在 reason 说明本包理由。影响报价、工期、承诺或授权时先问。
- **不适用**　逐项替换自动排除建议，用 reason 说明原件位置及本包业务边界。例如“附件二仅买已定稿影片的播出时段，不委托摄制”。不允许仅写无要求。
- **需人工确认**　按协同规则登记 doubt 或 major。取得明确答复后在 decision 填本包本版已同意的问题编号，按答复更新 status 和 reason。仍有疑问不能锁定。不得代答、编造审批人或用整个阶段的通过替代单个选择。

reviewed_by 填实际负责岗位或经办人。sources 逐份列本版原件相对路径，originals 按编号写 source、location（页码和条款或工作表单元格）、section（主答节号）。facts 写各章共用的已定事实和数量口径，键值均为文字。visual_rules 写统一的母版、配色、字体、比例、授权或不涉及的理由。匿名要求同样落实到交接材料的使用范围。

```sh
python3 scripts/capabilities.py seal R0001
python3 scripts/propagation.py read R0001/signal.json core
python3 scripts/propagation.py read R0001/signal.json 1.1
```

锁定后以 locked_scope 为准，候选建议仅供追溯。各写手先读共用事实、视觉规范、本人章节和已批准的决定，再读所分配能力的指南，核对本节原件、最高档、关联章节与交付物。交接仅传该岗获准内容。未锁定的建议只用于规划。锁定不代替用户决定。

## 交实物再推进

登记已完成的阶段成果。前期使用稳定存档，不绑定还会继续编辑的底稿。每项一次列全相关文件，注明页、对象、章节或镜号。可共同引用同一真实成果的不同位置。不能拿检查表、提示词、占位图、空文档或制作计划充当作品。

```sh
python3 scripts/capabilities.py proof R0001 scoring 评分拆解.md --note "附件二第3条，分解至第一章三项交付"
python3 scripts/capabilities.py check R0001 --stage plan
python3 scripts/capabilities.py proof R0001 staff 技术标定稿.docx --note "第三章表二，拍摄剪辑岗位及原片交接"
python3 scripts/capabilities.py check R0001 --stage bulk
```

示例只示范单项登记。按 status 列出的岗位和到期阶段逐项落实，依次为 intake、research、art、plan、draft、bulk、business、review、assembly。规划前已完成的解析、研究及创意在锁定后补登记。检查累计到本阶段，不提前索要后续实物。建议采纳项与必做项同查。

按[入稿规则](deliverables.md)同时核对每一节的作品、可编辑表格、Word 对象和 PDF 位置。主视觉用内置生图，保留创意总监复核。视频核脚本表、分镜表与适用的九宫格，排期核同源底表与 Roadmap，建模核同一模型多视图。商务业绩只写合同与本包的对应关系，禁止把核验过程、防御性话术和内部评语写进正文。保留采购规定、真实偏离和必要披露。

## 终审与换版

按[阅读核对](reading.md)用实际渲染件填写 answers.json 的 items。每个原件编号填写 status（已应答或明确偏离）、file（本版 PDF 相对路径）、page（从 1 起算的有效物理页整数）、quote（页中可定位的具体原句，至少六个有效字符）和 review（与要求、最高档逐点对照意见）。同页多条需分别找到对应依据。明确偏离单列并暂停自动放行。按[篇幅核对](volume.md)核整包有效页，采购限页优先。联合初审用 workbench.py audit 加 --draft，整包终审再做完整 audit。

缺项定位到原件编号、节号和责任岗。对操作者简报已核范围、缺项及下一步，不给出未经验证的覆盖率。程序只核已登记的项目、文件一致性和可定位性。人工仍须复读原件，逐项判断漏拆、实物质量、证明效力、是否满足最高档与可否履约。

换会话先用 workbench.py resume 恢复本包，再读 status、core 和本节。变更原件、方案、事实、视觉规范或已绑定成果时用 workbench.py revise 保留旧版，按受影响范围重新派工、取证和复核决定。旧项目升级不改原稿，续编时对照原决定按新版重建清单，不能把旧版通过直接算作本版通过。
