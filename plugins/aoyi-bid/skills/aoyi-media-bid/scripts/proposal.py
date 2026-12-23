"""给每个技术子项分派提案任务。只处理当前包已解析的评分和需求，不改变计分。"""

import re

# 编号、主责、工作成果、首次复核、阅读入口。这里只分派，不虚报作品或数据。
JOBS = {
    "diagnosis": (
        "策略",
        "采购人现状、关键人群和一个可改变的障碍",
        "哪条公开事实改变了方案？如何排除供给问题？",
        "campaign.md",
    ),
    "topics": ("策划", "议题机会图及淘汰依据", "与历史主题相比，这个时点为什么值得投入？", "campaign.md"),
    "journey": ("体验", "受众决策路径和中断点", "走到哪一步需要额外凭据或人工承接？", "campaign.md"),
    "network": ("媒介", "传播影响力图谱", "节点靠什么取得信任，谁能接住后续行动？", "campaign.md"),
    "matrix": (
        "内容",
        "分阶段传播与多渠道内容实样",
        "同一事实换平台后，画面、入口和计数单位如何变化？",
        "campaign.md",
    ),
    "visibility": (
        "研究",
        "AI 回答事实核对与复测",
        "问题集、授权事实、环境和无法判定的样本是否保留？",
        "campaign.md",
    ),
    "dashboard": (
        "评估",
        "传播效果看板和调整办法",
        "看见哪个数会改变下一次排期，分母和时间窗是什么？",
        "campaign.md",
    ),
    "media": (
        "媒介",
        "投放排期、频次、预算和监播方案",
        "版位可购吗？怎样判定少播、重复曝光和补量？",
        "campaign.md",
    ),
    "art": (
        "美术指导",
        "主视觉与跨载体实样",
        "同一设计在具体载体上保留什么，调整什么？",
        "art-direction.md",
    ),
    "edit": (
        "剪辑",
        "在已授权素材内交剪辑方案或指定试剪",
        "镜头出处、可用时段、音乐与导出版本能否逐项核对？",
        "art-direction.md",
    ),
    "film": (
        "导演",
        "按本节要求交导演阐述、可编辑脚本或分镜表及指定的画面和样片",
        "镜头的动作、声音、时长和制作条件能否连起来？",
        "art-direction.md",
    ),
    "sample": ("创意制作", "可直接审看的创意小样", "评委实际能看到或试用哪件作品？", "portfolio.md"),
    "interaction": (
        "交互",
        "关键界面、操作反馈与恢复路径",
        "用户能独立完成任务并在出错后继续吗？",
        "interaction.md",
    ),
    "space": (
        "空间设计",
        "同版模型、视图和现场复测要点",
        "尺寸与动线如何支持真实人数和任务？",
        "modeling.md",
    ),
    "live": (
        "现场制片",
        "分钟级台本与场地或信号走查",
        "同一分钟谁在哪里，前一工序失误后谁能接手？",
        "rehearsal.md",
    ),
    "delivery": (
        "项目经理",
        "数量、人员、设备、时段与成本依据",
        "用同一批资源，承诺能按期完成吗？",
        "rehearsal.md",
    ),
}
GUIDE = {
    "S": "对关键选择做独立研究和对照试制，检验最难兑现的一项，按需组织专项评审。",
    "A": "围绕最影响得分的差异做专项研究和代表作，交叉核对制作和成本。",
    "B": "先验证可合法复用的结构，重新核对本包数量、场景和原件，原创投入集中在评分差异处。",
}


# 已确定的内容只做相应执行。作品范围以当包原文为准。
def footage_scope(t, req):
    # 从小节限定判断。整章共用采购清单不可覆盖小节。混合创作按作品拆开。
    if t["task"] not in ("film", "network", "story", "execute"):
        return ""
    own = " ".join((t["heading"], t.get("focus", ""), t.get("write", "")))
    if len(req) == 1:
        own += " " + req[0]
    if re.search("原创拍摄|另行拍摄|实拍制作|并拍摄|另拍|另制|自行拍摄", own):
        return ""
    if re.search(
        "(?:只|仅)(?:需|做|负责)?(?:剪辑|试剪|混剪|重剪|剪制)|(?:已有|既有|原有|提供的?)(?:视频)?素材.{0,6}(?:剪辑|混剪|试剪)|(?:剪辑|混剪|试剪).{0,6}(?:已有|既有|原有|提供的?)素材",
        own,
    ):
        return "edit"
    if (t["delivery"] == "buying" and t["mode"] == "execute") or re.search(
        "(?:只|仅)(?:需|做|负责)?(?:投放|播放|播出|采买|购买版位)|(?:买|购)版位播放|(?:甲方|采购人)提供成片.{0,8}(?:投放|监播|播出)",
        own,
    ):
        return "placement"
    return ""


def tasks_for(t, req):
    role = t["task"]
    if role == "proof":
        return []
    own = " ".join((t["heading"], t.get("focus", ""), t.get("write", "")))
    ctx = own + " " + t["chapter"]
    matched = " ".join(req)

    def has(p):
        return bool(re.search(p, ctx, re.I))

    def direct(p):
        return bool(re.search(p, own, re.I))

    jobs = []
    if t.get("footage_scope") == "placement":
        return ["media", "delivery"]
    if t.get("footage_scope") == "edit":
        return ["edit", "delivery"]
    creative = t["mode"] != "execute"
    design=creative and any(k["scope"]=="design" for k in t.get("interfaces",{}).values())
    # 工种出现在时间表标题中，不代表另有创作委托。
    from visuals import SCHEDULE

    if (not design and role in {"story", "film", "space", "social"}
            and SCHEDULE.search(re.sub(r"\s+", "", own))
            and not re.search(
                r"分镜|脚本|样稿|样机|飞机稿|创意|设计稿|样片|原型|效果图|另(?:交|附|做)|与|和|及|并|、|，|；",
                own + " " + matched,
            )):
        return ["delivery"]
    if role in ("handoff", "risk", "after", "quality"):
        if design:jobs.extend(["journey","interaction","sample"])
        if role == "risk" and has("现场|演出|直播|会务|展演|联排|客流|人流|场地|疏散"):
            jobs.append("live")
        return jobs + ["delivery"]
    if role == "sense" or creative and direct("项目理解|总策划|受众洞察|策略定位|需求分析|调研"):
        jobs.append("diagnosis")
    if creative and (direct("选题|议题|内容方向|热点|总策划") or role == "social" and has("栏目|运营规划")):
        jobs.append("topics")
    if creative and (direct("用户|受众|参与|报名|预约|客群|旅程|总策划|体验") or t.get("interfaces")):
        jobs.append("journey")
    if role == "network" or creative and direct("达人|意见领袖|社群联动|媒体资源|传播节点"):
        if creative:
            jobs.append("network")
        jobs.append("media")
    if creative and (
        role == "social"
        or direct(
            "主题战役|分阶段|传播节奏|矩阵|多平台|渠道组合|预热|整合营销|广告战役|总策划|宣传推广|推广方案|宣传形式|宣传频率"
        )
    ):
        jobs.append("matrix")
    if (
        role == "visibility"
        or "ME-06" in t["refs"]
        or direct(r"AI\s*可见度|大模型回答|生成式搜索|智能问答核验")
    ):
        jobs.append("visibility")
    if role == "learn" or "ME-05" in t["refs"] or direct("看板|监测|复盘|成效|归因|转化率|仪表盘|驾驶舱"):
        jobs.append("dashboard")
    if creative:
        if role in ("space", "story") or direct("主视觉|海报|展板|视觉识别|文创|包装设计|品牌形象|飞机稿|视觉样机|场景样机"):
            jobs.append("art")
        if (
            role == "film"
            or direct("样片|脚本|影片|分镜|宣传片|纪录片|导演|主题短视频|专题片|短视频创作|视频拍摄")
            or t["delivery"] == "film"
            and role == "story"
        ):
            jobs.append("film")
        if role == "space" or direct("舞美|舞台设计|展台设计|场地布置|建模|三维效果"):
            jobs.append("space")
        if design:
            jobs.append("interaction")
        if (
            role in ("story", "social", "space", "film")
            or "interaction" in jobs
            or direct("小样|试制|试稿|样品|样稿|样片|试拍|飞机稿|载体样机|场景样机|视觉样机")
        ):
            jobs.append("sample")
    if (
        role == "live"
        or has("现场执行|仪式流程|展演|会务|场地布置|开幕式|活动实施|联排|人流|客流|环节衔接|场内动线")
        or (
            role == "execute"
            and t["delivery"] == "event"
            and re.search("场次|互动|演出|现场|开场|接待", matched)
        )
    ):
        jobs.append("live")
    if role in ("execute", "live", "network", "space", "film") or not jobs:
        jobs.append("delivery")
    return list(dict.fromkeys(jobs))


def assign(plan, data):
    by_job = {}
    overrides = {}
    for i, c in enumerate(data["chapters"], 1):
        for j, s in enumerate(c["subs"], 1):
            if "jobs" in s:
                overrides[f"{i}.{j}"] = s
    for pos, t in plan["tasks"].items():
        jobs = tasks_for(t, [plan["requirements"][k] for k in t["req"]])
        if pos in overrides:
            s = overrides[pos]
            items = s["jobs"]
            if not (
                isinstance(items, list)
                and s.get("basis", "").strip()
                and len(set(items)) == len(items)
                and set(items) <= set(JOBS)
                and (items or t["task"] == "proof")
            ):
                raise ValueError("派工修订须有有效工种与原件依据 " + pos)
            if t["task"] == "proof" and items:
                raise ValueError("客观项须回原件 " + pos)
            if t["mode"] == "execute" and set(items) & {"art", "film", "sample", "interaction", "space"}:
                raise ValueError("固定执行不得擅加原创 " + pos)
            if t.get("footage_scope") and set(items) & {"art", "film", "sample", "space"}:
                raise ValueError("已有素材须先核实原创范围 " + pos)
            if "interaction" in jobs and "interaction" not in items:
                raise ValueError("须先按原件核实 ui 范围 " + pos)
            jobs = items
        t["jobs"] = jobs
        for key in jobs:
            by_job.setdefault(key, []).append(pos)
    return {
        key: dict(
            role=JOBS[key][0],
            output=JOBS[key][1],
            review=JOBS[key][2],
            guide="references/" + JOBS[key][3],
            sections=positions,
        )
        for key, positions in by_job.items()
    }


def assign_reviews(plan):
    """制作范围核定后按节派复核。保留写手分工和六岗独立评审。"""
    def add(key, role, output, review, guide, positions):
        if positions:
            plan["assignments"][key] = dict(
                role=role, output=output, review=review, guide=guide, sections=positions,
            )
            ids = plan["guides"].setdefault(guide, [])
            ids.extend(pos for pos in positions if pos not in ids)

    creative, schedule = [], []
    for pos, task in plan["tasks"].items():
        if task["task"] == "proof":
            continue
        visuals = set(task.get("visuals", {}))
        if "schedule" in visuals:
            schedule.append(pos)
        if task["mode"] not in ("strategy", "sample") or task.get("footage_scope"):
            continue
        if visuals & {"art", "board", "demo"} or set(task["jobs"]) & {
            "art", "film", "interaction", "space", "sample"
        }:
            creative.append(pos)

    add("creative_review", "创意总监", "选稿理由、退改处与复验结果",
        "按获准范围看作品与载体。观众能否看懂，画面与脚本是否一致？",
        "references/creative.md", creative)
    add("schedule_review", "制片统筹", "可编辑排期、关键交接与时限复核",
        "最紧的交接能否按时？谁决定调整，凭什么验收？",
        "references/schedule.md", schedule)


def sample_choices(plan):
    """用同一张人工选样表和实际创作权限生成内部建议，不增加应交件数。"""
    from pathlib import Path

    rows = {}
    path = Path(__file__).resolve().parents[1] / "references" / "art-direction.md"
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) == 3:
                rows[cells[0]] = dict(criterion=cells[1], suggestion=cells[2])
    brief = plan["brief"]
    scenes = set(brief["scene"])
    chosen = {}
    for pos, t in plan["tasks"].items():
        if (
            t["mode"] == "execute"
            or t.get("footage_scope")
            or not set(t["jobs"]) & {"art", "sample", "film", "interaction", "space"}
        ):
            continue
        context = " ".join(
            [brief.get("theme") or "", t["chapter"], t["heading"], t.get("focus", ""), t.get("write", "")]
        )
        delivery = t["delivery"]
        applicable = {
            "数字互动": "interaction" in t["jobs"],
            "节庆活动": delivery == "event"
            and re.search(
                "节庆|过年|春节|新春|庆典|文化节|艺术节|非遗节|丰收节|灯会|市集|旅游节|嘉年华|节日|庙会|节会",
                context,
            ),
            "新媒体运营": delivery == "social" or t["task"] == "social",
            "招商推介": re.search("招商|投资考察|引资|产业推介|园区推介", context),
            "农业品牌": "agriculture" in scenes
            and (delivery == "brand" or re.search("包装|品牌|产地|电商|农产品|货架", context)),
            "文旅推广": "tourism" in scenes,
            "政务宣传": "public" in scenes,
            "品牌建设": delivery == "brand" or re.search("品牌建设|视觉识别系统|品牌形象", context),
        }
        for name, applies in applicable.items():
            if applies:
                chosen.setdefault(name, dict(**rows[name], sections=[]))["sections"].append(pos)
    return chosen
