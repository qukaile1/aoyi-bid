"""全量能力目录与适用性建议。只读已解析的本包计划，结果留在内部供人核定。"""
import re
from collections import Counter


def _entry(label, owner, stage, guide):
    return dict(label=label, owner=owner, stage=stage, guide=f"references/{guide}.md")


CATALOG = {
    "intake": _entry("招标解析与投前研判", "投标负责人", "intake", "handover"),
    "strategy": _entry("4A 策略方法选择", "策略总监", "art", "select"),
    "propagation": _entry("智能传播与受众行动", "传播策略", "art", "propagation"),
    "creative": _entry("创意比稿与飞机稿", "创意组", "art", "creative"),
    "scoring": _entry("评分办法拆解与逐项应答", "总编", "plan", "scoring"),
    "sample": _entry("代表样章与样件", "总编", "draft", "deliverables"),
    "director": _entry("影视导演与创意预演", "导演", "draft", "director"),
    "idea": _entry("主创意与场景落地", "策划", "bulk", "creative"),
    "art": _entry("主视觉与创意实图", "美术指导", "bulk", "art-direction"),
    "mockup": _entry("跨载体应用与场景样机", "美术指导", "bulk", "art-direction"),
    "model": _entry("三维建模与同版多视角", "空间设计", "bulk", "modeling"),
    "script": _entry("视频脚本表", "编导", "bulk", "delivery/film"),
    "shots": _entry("逐镜分镜头表", "导演", "bulk", "delivery/film"),
    "board": _entry("逐镜独立画面", "导演", "bulk", "visuals"),
    "grid": _entry("九宫格分镜图", "导演", "bulk", "visuals"),
    "clip": _entry("样片与可播放演示", "剪辑", "bulk", "delivery/film"),
    "demo": _entry("界面设计与关键状态", "交互设计", "bulk", "interaction"),
    "prototype": _entry("可运行交互原型", "交互设计", "bulk", "interaction"),
    "flow": _entry("业务流程图", "流程设计", "bulk", "visuals"),
    "architecture": _entry("架构与信号图", "技术负责人", "bulk", "visuals"),
    "map": _entry("关系图与动线示意", "策划", "bulk", "visuals"),
    "data": _entry("原生数据图表", "数据分析", "bulk", "visuals"),
    "media": _entry("媒介投放与监播", "媒介", "bulk", "delivery/buying"),
    "social": _entry("新媒体运营与内容矩阵", "运营", "bulk", "delivery/social"),
    "live": _entry("现场调度与联排", "现场制片", "bulk", "delivery/event"),
    "schedule": _entry("项目排期与 Roadmap", "制片统筹", "bulk", "schedule"),
    "gantt": _entry("甘特图与工序依赖", "项目经理", "bulk", "schedule"),
    "staff": _entry("人员分工与交接表", "制片统筹", "bulk", "official"),
    "original": _entry("原件与真实记录", "取证岗", "business", "evidence-price"),
    "performance": _entry("商务业绩适用性与合同对应", "商务负责人", "business", "evidence-price"),
    "commercial": _entry("商务资格与核价", "商务负责人", "business", "commercial"),
    "creative_review": _entry("创意总监评审与实样复验", "创意总监", "review", "creative"),
    "rehearsal": _entry("履约资源与工期推演", "项目经理", "review", "rehearsal"),
    "panel": _entry("六岗模拟评审", "投标总监", "review", "panel"),
    "official": _entry("公文格式与 Word 合册", "排版", "assembly", "official"),
    "volume": _entry("每包有效页数与外部限页", "总编", "assembly", "volume"),
}
# 同一画面在派工和 Word 入稿各有一条记录，只归到一个能力项。
OUTPUT_KEYS = {key: key for key in (
    "script", "shots", "staff", "grid", "board", "schedule", "idea", "art", "demo",
    "flow", "architecture", "map", "prototype", "clip", "model", "data", "original",
)}
MUST, SHOULD, OMIT, ASK = "必须执行", "建议执行", "不适用", "需人工确认"
_WHOLE = {
    "intake": "逐份核定本包原件、补遗、递交时点及资格依据。",
    "scoring": "每条要求应有去向，评分项还须对应最高档条件。",
    "sample": "整包展开前用代表样章核对最难落实的要求及适用实物。",
    "performance": "先核本包业绩认定条件，未要求时记录依据，不能虚构合同。",
    "commercial": "整包需核主体、原表、人员及价格口径，不代替授权报价。",
    "rehearsal": "检查已写入本包的工期、资源与履约依赖。",
    "panel": "整包按同版成果分岗审读，记录独立性和未核范围。",
    "official": "按本包指定格式和分册要求核可编辑源件及渲染结果。",
    "volume": "按最终渲染实核有效页，采购限页优先，内部下限单列。",
}
_CREATIVE = {"strategy", "creative", "creative_review", "idea", "art", "mockup", "model", "director",
             "script", "shots", "board", "grid", "demo", "prototype"}
_UNCLEAR = re.compile(r"待(?:定|明确|确认|澄清|商议)|尚未(?:明确|确定)|另行商定|是否(?:需要|提交|另交|制作|提供)")
_SCOPE = {
    "mockup": r"样机|载体实样|应用效果",
    "gantt": r"甘特|gantt",
    "model": r"建模|三维空间|模型视图",
    "grid": r"九宫格",
    "script": r"视频脚本|拍摄脚本|宣传片脚本",
    "staff": r"人员分工表|岗位分工表",
    "schedule": r"排期表|项目路线图|roadmap",
    "art": r"主视觉|视觉样稿|海报",
    "board": r"独立关键帧|逐镜画面|分镜(?:画面|制作|图)",
    "clip": r"样片|试剪片",
    "prototype": r"交互原型|可点击原型",
    "creative": r"创意比稿|飞机稿",
}
_NEG = r"(?:不需(?:要)?|无须|无需|不含|不提供|不要求|免交|不交|禁止|不得|不做|不用)(?:另行|额外|提供|另交|制作|提交|绘制|设计|附){0,3}"


_DIRECTING = re.compile(
    r"导演(?:稿|方案|阐述|创意|构思)|(?:创意|动态|影视)预演|拉片|参考片分析|参考视频.{0,6}(?:改编|创作)|"
    r"分镜|故事板|逐镜|多镜头|[一二三四五六七八九十\d]+镜[一二三四五六七八九十\d]+帧|声画台本|运镜|"
    r"(?:动画|视频|短片|影片|宣传片|拍摄|影视|电影)(?:脚本|写创意|编导创意)|"
    r"(?:原创|制作|拍摄|策划|创作|设计|创意).{0,9}(?:影视|短片|宣传片|专题片|形象片|纪录片|短剧|动画|视频)|"
    r"(?:影视|宣传片|形象片|专题片|短片|影片|视频|纪录片|动画|短剧)(?:原创|制作|拍摄|策划|创作|创意|叙事)|"
    r"(?<!交互)(?<!界面)(?<!按钮)(?<!页面)动效|样片|视频小样|试拍片|动画片|主题动画|片[头尾]动画|片头片尾创意"
)


def _director(task, text, work):
    """仅派导演稿。制作许可和样片范围仍由本包原文与实际决定控制。"""
    from visuals import OFF
    # 交付类型为 film 或派过编导岗，不能证明每一节都要导演稿。
    phrases = re.split(r"[；;，,。]", re.sub(r"\s+", "", text))
    requested = []
    for part in phrases:
        if re.search(r"(?:甲方|采购人)(?:已|负责)?提供(?:原|既有|已有)?(?:脚本|拍摄脚本|样片|宣传片|分镜)", part):
            continue
        if re.search(r"(?:" + OFF + r"|不制作|不交|不拍)(?:拍摄|编写|撰写)?(?:" + _DIRECTING.pattern + r")", part):
            continue
        if _DIRECTING.search(part) or task.get("delivery") == "film" and re.search(r"九宫格(?:总览|概览)?$", part):
            requested.append(part)
    if not requested and not work & {"board", "shots", "script", "grid", "clip"}:
        return OMIT
    return ASK if any(_UNCLEAR.search(part) for part in requested) else MUST


def profile(plan):
    """每个已知能力恰有一项。缺授权不判为已完成，局部计划不扩大至整包。"""
    from visuals import FORBID_CREATION, PLACEMENT_ONLY, REVIEW_ONLY, film_boundary

    tasks = plan["tasks"]
    if not tasks:
        raise ValueError("缺少可评估的评分小节")
    whole = not (plan.get("fragment") or plan.get("early"))
    result = {}
    for key, info in CATALOG.items():
        if key in _WHOLE:
            state = MUST if whole else OMIT
            why = _WHOLE[key] if whole else "本次是局部或前期任务，未进入整包" + info["label"] + "。"
        else:
            state = OMIT
            why = "本次已解析范围未要求" + info["label"] + "，也没有相应派工。"
        result[key] = dict(status=state, reason=why, sections=[])

    def mark(key, pos, why, state=MUST):
        row = result[key]
        if pos not in row["sections"]:
            row["sections"].append(pos)
        rank = (OMIT, SHOULD, MUST, ASK)
        if rank.index(state) > rank.index(row["status"]):
            row.update(status=state, reason=why)

    counts = Counter(r for t in tasks.values() for r in t.get("req", []))
    requirements = plan.get("requirements", {})
    limits = "；".join(map(str, plan.get("constraints", [])))
    has_creation = False
    for pos, t in tasks.items():
        req = [requirements.get(r, "") for r in t.get("req", [])]
        own = [str(t.get(x) or "") for x in ("heading", "focus", "write")]
        own.extend(requirements.get(r, "") for r in t.get("req", []) if counts[r] == 1)
        text = "；".join(own)
        context = "；".join([limits, *req, *own[:3]])
        outputs = set(t.get("outputs", {}))
        visuals = set(t.get("visuals", {}))
        if "grid" in outputs and "board" not in outputs:
            visuals.discard("board")  # 仅交一张总览时不加九幅原图。
        if (outputs | visuals) - OUTPUT_KEYS.keys():
            raise ValueError("能力目录缺少已派类型 " + pos)
        for kind in sorted(outputs | visuals):
            key = OUTPUT_KEYS[kind]
            mark(key, pos, "本节已派" + CATALOG[key]["label"] + "，按对应章节核实际成果。")

        role, jobs = t.get("task"), set(t.get("jobs", []))
        if re.search("业绩|同类合同|类似项目合同", text):
            mark("performance", pos, "核对本方合同范围和本包任务的对应关系。")
        if role == "proof":
            continue
        placement = PLACEMENT_ONLY.search(context) or t.get("footage_scope") == "placement" or (
            t.get("mode") == "execute" and t.get("delivery") == "buying")
        if placement or "media" in jobs:
            mark("media", pos, "涉及投放或媒介资源，核版位、频次及实播证据。")
        if role == "social" or "matrix" in jobs:
            mark("social", pos, "核对栏目或各渠道内容、发布节奏、审批与计数口径。")
        if "live" in jobs:
            mark("live", pos, "现场执行需落实人员时点、信号交接及中断处理。")
        if "schedule" in outputs | visuals:
            if not re.search(_NEG + r"(?:甘特|gantt)", context, re.I):
                if re.search(r"甘特|gantt", text, re.I):
                    mark("gantt", pos, "本节明确要求甘特图，使用已核准排期底表。")
                elif re.search(r"前置|依赖|关键路径|并行工序", text):
                    mark("gantt", pos, "多工序有依赖，宜用同一份排期底表展现前后关系。", SHOULD)
        fixed = (placement or t.get("mode") == "execute" or t.get("footage_scope")
                 or REVIEW_ONLY.search(context) or FORBID_CREATION.search(context))
        work = outputs | visuals
        inherited = [requirements.get(r, "") for r in t.get("req", []) if counts[r] > 1]
        boundary = film_boundary(text) or film_boundary("；".join([limits, *inherited]), shared=True)
        if boundary and not work & {"art", "demo", "model", "prototype", "idea"}:
            fixed = True
        if not fixed:
            if not boundary:
                directing = _director(t, text, work)
                if directing != OMIT:
                    reason = ("先确认本节的导演创作范围及交付形式。" if directing == ASK else
                              "按本节影视任务核导演稿和时间线，制作前另核版本及授权范围。")
                    mark("director", pos, reason, directing)
            # “谁拍摄、谁剪辑”可以只要求排岗。专业名词本身不授予额外创作权限。
            production_only = bool(work) and work <= {"staff", "schedule", "data", "flow", "architecture", "map", "original"}
            concept = bool(work & {"art", "idea", "model", "board", "grid", "demo", "script", "shots", "prototype"}
                           or not production_only and jobs & {"art", "film", "sample", "space", "interaction"})
            strategy = bool(concept or jobs & {"diagnosis", "topics", "journey", "network", "matrix"}
                            or role in {"sense", "story", "social"})
            if strategy:
                has_creation = True
                mark("strategy", pos, "有自主策划空间，按受众问题选用适合本节的方法。")
                mark("propagation", pos, "需将受众障碍、触点和行动转化为可验收的方案。")
            if concept:
                mark("creative_review", pos, "核对选定创意、脚本或样机与最终交付的一致性。")
                if (plan.get("start_mode") != "reuse" and not re.search(_NEG + r"(?:创意比稿|比稿|飞机稿)", context)
                        and not ({"grid"} == outputs and "board" not in visuals)):
                    mark("creative", pos, "在获准的创作范围内比较两种呈现，内部小样不增加承诺件数。")
            if "art" in work and not re.search(_NEG + r"(?:场景|载体|视觉)?样机", context):
                if re.search(_SCOPE["mockup"], text) or t.get("routing_basis", {}).get("art"):
                    mark("mockup", pos, "本节需展示在实际载体上的应用效果，核对载体比例和场景。")
                elif re.search("跨载体|延展|多尺寸|适配", text):
                    mark("mockup", pos, "涉及多载体适配，可选代表性介质验证构图。", SHOULD)
        for part in re.split(r"[；;。]", text):
            if not _UNCLEAR.search(part):
                continue
            for key, topic in _SCOPE.items():
                if re.search(topic, part, re.I) and not (fixed and key in _CREATIVE):
                    mark(key, pos, "本节的" + CATALOG[key]["label"] + "范围未定，先核原件并给出可行选项。", ASK)
    if not has_creation:
        for key in _CREATIVE | {"propagation"}:
            if result[key]["status"] == OMIT:
                result[key]["reason"] = "现有范围无相应自主创作任务，不追加" + CATALOG[key]["label"] + "。"
    if plan.get("start_mode") == "reuse" and result["creative"]["status"] == OMIT:
        result["creative"]["reason"] = "已选沿用原方案，未授权另起方向，不重开比稿。"
    return result
