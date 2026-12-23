"""按本包评分子项选择传播动作。此模块不联网，不把方案评分当成评标分。"""

import re

from interfaces import classify

# 交付任务、判断问题、工作证据。实际范围由原件和主编复核。
TASKS = {
    "proof": ("", "核对证明主体、有效期、原件位置及本包认定条件，方法和创意均不作为证明。"),
    "sense": ("12", "确认对象在哪一步受阻。区分理解、动机与服务供给，写核实办法和改变选题的条件。"),
    "story": ("3", "把核过的细节做成受众可见的选择，比较表达差异，写入样稿、试读反馈和退改条件。"),
    "space": ("35", "让观众动作决定视线、动线、尺度与互动，标明模型视角、实测条件及联排复验。"),
    "film": ("35", "把一个决策障碍落成镜头、同期声和版本，明确哪一处试映误解会触发重拍或重剪。"),
    "network": ("4", "逐个交代谁先触达、谁解释、谁承接行动。核排期、资源授权、去重和缺播补救。"),
    "social": ("45", "用一次真实或待验证的疑问组织栏目与渠道分工，写审签、答复升级、回访和下期调整。"),
    "live": ("5", "按信号和人员交接写联排、现场判断、异常切换、回看与对时记录。"),
    "after": ("6", "跟踪一条售后请求从收件、定级、分派到复验关闭，标明免费边界、响应窗口和重开条件。"),
    "risk": ("56", "从一个可观察的故障写触发、暂停权限、替代动作、恢复测试、记录和下次预防。"),
    "handoff": ("5", "写清输入、责任、时限和前后工序，缺人、迟交、缺资源时由谁在什么条件下接手。"),
    "quality": ("56", "对照规定规格和样本逐次核验，列不合格处置、复验责任与验收凭据。"),
    "learn": ("6", "区分曝光、理解和行为。说明分母、窗口、数据许可、混杂因素、复测和调整依据。"),
    "visibility": ("16", "固定问题、版本和采集环境，以获准事实逐项辨错，保留原答、纠错入口与复测记录。"),
    "execute": ("5", "在采购人给定内容和工艺范围内写作业顺序、检查点、交接物与偏差处置。"),
}
RULES = [
    (
        "proof",
        r"类似项目业绩|同类业绩|业绩证明|同类合同|人员资质|资格证件|履约证明|社保证明|资格证书|人员证书|职称证|获奖证|证书原件|资质证明|授权书|合同复印件",
    ),
    ("visibility", r"AI\s*可见|生成式引擎|大模型回答|智能问答|生成式搜索|\bGEO\b|回答可见度"),
    ("handoff", r"转办|升级处理|升级处置|交接与分派"),
    ("quality", r"复核时限|复核流程|回复审核"),
    ("social", r"留言分流|留言分类|普通留言"),
    ("after", r"售后|免费服务|维保"),
    (
        "risk",
        r"应急|风险|预案|突发|故障|舆情|中断|灾备|投诉|危机|预警|防控|恶劣天气|安全保障|安全措施|安全管理|消防|疏散",
    ),
    ("learn", r"效果评|成效评|归因|复盘|监测分析|数据分析|传播效[能果]|影响力评|转化率|数据反馈|绩效评价"),
    ("quality", r"验收|品控|质保|质量|复验|售后|交付标准|版权|保密|审校|审查|审签|审核|打样|校对|检查机制"),
    (
        "handoff",
        r"岗位|职责|分工|团队|人员|组织架构|工期|进度|进场|撤场|时间安排|日程|协调|保障体系|资源配置|设备清单",
    ),
    (
        "sense",
        r"AI工作流|智能体应用|知识库搭建|选题研判|议题研判|选题评估|议题筛选|选题优先|选题策划|受众洞察|受众分析",
    ),
    (
        "space",
        r"三维|舞美|氛围营造|设计布置|场地布置|舞台|展台|展陈|展位|效果图|平面布局|建模|空间设计|美陈|动线|导视|场景搭建",
    ),
    ("live", r"直播|导播|推流|播控|转播|联排|彩排|信号切换"),
    ("film", r"视频|影片|拍摄|微电影|宣传片|短片|分镜|脚本|剪辑|纪录片|样片|摄影|摄像"),
    ("social", r"代运营|运营|社群|新媒体|公众号|账号|留言|评论|互动回复|栏目"),
    (
        "network",
        r"投放|媒介|媒体|渠道|矩阵|排期|监播|平台分发|宣传推广|宣传计划|宣传方案|传播网络|传播策略|引流",
    ),
    ("sense", r"洞察|理解|分析|难点|需求|背景|调研|研判|定位|受众|目标|现状|议题|选题|痛点"),
    (
        "story",
        r"策划|创意|设计|亮点|创新|主题|文案|宣传风格|宣传形式|体验|叙事|理念|形象|海报|主视觉|节目|互动|文化内涵|内容规划|品牌策略",
    ),
    ("execute", r"执行|实施|印刷|制作|搭建|安装|流程|组织|物料|保障|培训|布展|配送|服务响应|实施步骤|现场"),
]
MODELS = {"选题": "ME-01", "叙事": "ME-02", "图谱": "ME-03", "匹配": "ME-04", "归因": "ME-05", "可见度": "ME-06"}
GEN = {"story", "space", "film"}
READ = {
    "proof": [],
    "sense": ["CI-02", "ST-01"],
    "story": ["ST-02", "ST-03"],
    "space": ["VA-02", "ST-05"],
    "film": ["VA-03", "OP-03"],
    "network": ["CI-03", "ST-04"],
    "social": ["OP-04", "ST-04"],
    "live": ["OP-02", "OP-05"],
    "risk": ["OP-05", "CI-07"],
    "after": ["CI-07", "OP-06"],
    "handoff": ["CI-07", "OP-06"],
    "quality": ["CI-07", "OP-06"],
    "learn": ["ME-05", "ME-07"],
    "visibility": ["ME-06", "ME-07"],
    "execute": ["CI-07", "OP-06"],
}
GROUP = dict(CI="06A", ME="06D", ST="06C", VA="04A", OP="05D", FX="07A", NXI="08A")
LOCAL = ("黄河|引黄|水渠|灌溉", "贺兰山", "葡萄酒|葡萄园|酒庄", "枸杞", "西夏", "星空|观星")
SCENES = {
    "tourism": "先验证开放、接驳或体验条件，再看游客能否作出可行选择。",
    "public": "核现行口径、适用情形与办事入口，留存纠错和疑问转办记录。",
    "education": "让学习者实际演示，标出误解与修订点，保护未成年人信息。",
    "agriculture": "把产地或工序证据转成可检验的识别、选购或产销对接动作。",
    "business": "按决策角色梳理需要的可信证据，核有效询问与后续承接。",
}


def match(text):
    return next((k for k, p in RULES if re.search(p, text, re.I)), None)


def sublens(sub):
    return sub.get("write", "") + " " + sub.get("why", "")


def choose(brief, ch, sub, req):
    """子项优先。父项最高档用于补充，避免同一大项下所有任务都读同一批材料。"""
    name = sub["name"]
    title = ch["name"]
    local = " ".join((name, sub.get("focus", "")))
    best = ch.get("best") or ""
    own = local + " " + title
    # 大章共同履约条款不可支配具体小节。最高档只有一项时可直接细化任务。
    specific = own + " " + (best if len(ch["subs"]) == 1 else "")
    scope = " ".join([specific, *req])
    delivery = sub.get("delivery", brief["delivery"])
    mode = sub.get("mode", brief["mode"])
    if mode not in ("strategy", "sample", "execute") or (brief["mode"] == "execute" and mode != "execute"):
        raise ValueError("创作范围越界或待核，先按采购文件核实")
    own_kind = match(name) or match(sub.get("focus", ""))
    parent = match(title)
    # 没有明确类别的“报名页”也属于本节交付，不借兄弟项的“审核”决定岗位。
    if own_kind in (None, "execute", "space") and sub.get("ui") not in ("omit", "fixed") and classify(local):
        if not re.search("三维|舞美|场地布置|展位|展台|空间设计", local):
            own_kind = "story"
    kind = own_kind or parent or (match(best) if len(ch["subs"]) == 1 else None) or match(" ".join(req))
    if kind in (None, "execute") and len(ch["subs"]) == 1:
        kind = match(best) or match(" ".join(req)) or kind
    kind = kind or {"social": "social", "film": "film", "buying": "network", "brand": "story"}.get(
        delivery, "execute"
    )
    if (kind == "execute" and mode != "execute" and delivery == "brand"
            and re.search("包装|字标|标志|视觉识别", local)
            and not re.search("按稿|指定|定稿|来样|印刷|配送|运输|装箱|封装|制作安装", local)):
        kind = "story"
    # 对大类下的短标题保留语境，例如“项目团队/策划”是岗位。
    short_role = re.fullmatch("策划|摄影|摄像|设计|编导|剪辑|直播|创意|导演|制片|运维", name.strip())
    if (
        (parent in ("handoff", "quality", "after", "risk") and not own_kind)
        or (parent == "handoff" and short_role)
        or (parent in ("handoff", "quality", "after") and own_kind == "execute")
        or (parent == "after" and own_kind == "handoff" and re.search("人员|团队|岗位", name))
    ) and kind not in ("proof", "risk", "visibility", "after"):
        kind = parent
    if "task" in sub:
        if sub["task"] not in TASKS or not sub.get("basis", "").strip():
            raise ValueError("人工校正须有任务类型及条款依据")
        kind = sub["task"]
    if mode == "execute" and kind in ("story", "space"):
        kind = "execute"
    steps, question = TASKS[kind]
    refs = list(READ[kind])
    model = None

    def hit(pattern):
        return bool(re.search(pattern, scope, re.I))

    if kind == "proof":
        return kind, steps, question, [], None
    if mode == "execute":
        refs = [k for k in refs if not k.startswith(("VA", "ST", "FX", "NXI"))]
        if kind == "network" and delivery == "buying":
            return (
                kind,
                "456",
                "核对指定时段与版位，逐次匹配排期和实播凭据，明确缺播判定、补播申请与复核。",
                ["CI-07", "OP-06"],
                None,
            )
        if kind == "film":
            question = "按已定脚本逐镜核拍摄、审片、补拍条件与交接，不自改内容。"
            steps = "5"
        if delivery == "production" and kind in ("execute", "quality", "risk", "handoff", "after"):
            refs = ["CI-07"]
    if (
        mode == "execute"
        and delivery == "production"
        and kind not in ("risk", "handoff", "quality", "after")
    ):
        return (
            "execute",
            "56",
            "按定稿核对打样、色差、规格与批次，写明不合格记录、返工条件和签收凭据。",
            ["CI-07"],
            None,
        )
    if kind == "sense":
        if hit("选题|议题|机会|优先级|主题价值"):
            model = "选题"
        elif hit("影响力图谱|关键人|利益相关"):
            model = "图谱"
    elif kind in GEN and mode != "execute":
        model = "匹配" if kind == "space" or hit("场景适配|跨平台|渠道适配") else "叙事"
    elif kind == "network":
        model = "匹配" if hit("版位|点位|适配|时段|场景") else "图谱"
    elif kind == "social":
        model = "选题" if hit("选题|热点|议题") else "匹配"
    elif kind == "visibility":
        model = "可见度"
    elif kind == "learn":
        model = "归因"
    if model and MODELS[model] not in refs:
        refs.append(MODELS[model])
    if kind in ("film", "social", "live", "risk", "quality", "handoff", "execute", "learn", "network"):
        if kind == "live" or (
            kind in ("risk", "quality", "execute")
            and re.search("直播|转播|联排|导播|推流|网络故障", specific)
        ):
            refs.append("05B/B-10")
        if kind == "social" and hit("转办|留言|投诉|评论"):
            refs.append("05B/F-02")
        if kind == "social" and hit("发布审核|图文|公众号"):
            refs.append("05B/B-09")
        if kind == "film" and hit("脚本|分镜|拍摄"):
            refs.append("04/B-06")
        if kind == "quality" and (delivery == "film" or re.search("成片|视频|工程文件", specific)):
            refs.append("04/T-28")
        if kind == "learn" and hit("声量|占比|月报"):
            refs.append("12/T-15")
        if kind == "learn" and "tourism" in brief["scene"] and hit("周报|短视频"):
            refs.append("06B/T-11")
        if kind in ("quality", "handoff") and re.search("转办|留言|舆情|投诉|回应|答疑", specific):
            refs.append("05B/F-02")
        if kind in ("risk", "social") and hit("转办|留言|舆情|投诉|回应|答疑"):
            refs = [r for r in refs if r not in ("OP-05", "ST-04", "ME-04")] + ["05B/F-02", "OP-04"]
            if kind == "social" and model == "匹配":
                model = None
            if kind == "risk":
                refs.append("OP-05#投诉")
            if hit("医院|医疗"):
                refs.append("05B/T-23")
            question = (
                "按留言类型明确承接岗位、预警与升级条件、回复审批权限、时限起算、退回重审和复核留痕。"
            )
    if mode != "execute" and kind in GEN | {"sense", "social", "network"}:
        if kind in GEN and (kind == "story" or hit("创意|创新|互动|风格|差异|表现手法")):
            if re.search("公交|户外|站台", specific + " " + brief.get("theme", "")):
                fx = 5
            elif re.search("展会|会展|展台|博览会", specific):
                fx = 4
            elif "public" in brief["scene"] or "education" in brief["scene"]:
                fx = 2
            elif "tourism" in brief["scene"]:
                fx = 1
            else:
                fx = 3
            refs.append("FX-0" + str(fx))
        if brief.get("ningxia"):
            tokens = scope + " " + brief.get("theme", "")
            refs += ["NXI-0" + str(i) for i, p in enumerate(LOCAL, 1) if re.search(p, tokens)]
            if re.search("闽宁|东西部协作", tokens):
                refs.append("08/NX-03")
            if re.search("中卫|沙漠", tokens):
                refs.append("08/T-17")
            if re.search("非遗美食|非遗小吃", tokens):
                refs.append("04/T-09")
    if (
        kind in ("story", "space")
        and re.search("互动|打卡|体验|H5", specific + " " + sublens(sub))
        and mode != "execute"
    ):
        refs.append("VA-04")
    if mode != "execute" and kind == "story" and re.search("总策划|整体策划|定位|主题", own):
        refs.insert(0, "CI-02")
        steps = "123" if re.search("总策划|定位|策略", local) else steps
    if (
        mode != "execute"
        and kind in GEN
        and re.search("短视频|影片|专题片|分镜|脚本", specific + " " + sublens(sub))
    ):
        refs.append("VA-03")
    if (
        mode != "execute"
        and kind in GEN
        and re.search("三维|建模|舞美|舞台|空间布局|效果图", specific + " " + sublens(sub))
    ):
        refs.append("VA-02")
    if kind in ("network", "social", "story", "sense") and hit("AI[ ]?可见|生成式引擎|大模型回答"):
        refs.append("ME-06")
    if kind == "network" and hit("复盘|归因|效果评估|转化率"):
        refs.append("ME-05")
    if mode != "execute" and kind in GEN and hit("H5|小程序") and "VA-04" not in refs:
        refs.append("VA-04")
    if kind in ("sense", "social", "story", "execute", "quality") and re.search(
        r"智能体|AI\s*工作流|知识库搭建|智能传播应用", specific, re.I
    ):
        refs += ["CI-01", "06B/F-05"]
        if "public" in brief["scene"]:
            refs.append("06B/T-07")
        question += "只列本包拟试用流程和人工复核点，说明授权、冲突退回和不用工具时的备选。"
    if kind == "story" and mode != "execute" and "tourism" in brief["scene"] and hit("推介会|文旅推介"):
        refs += ["CI-04", "VA-01"]
    if kind in ("quality", "handoff", "film") and re.search(
        "素材归档|源文件|母版|素材管理|镜头复用", specific
    ):
        refs += ["06B/F-06"]
        if mode != "execute":
            refs.append("VA-05")
    if (
        kind in ("story", "space", "film")
        and mode != "execute"
        and re.search("样片|样稿|实物样品|答辩|展示样图", specific)
    ):
        refs.append("ST-06")
    if kind == "execute" and delivery == "event":
        refs.insert(0, "OP-02")
    if kind == "risk" and re.search("天气|疏散|消防|供电|电力|人流|人群|踩踏|现场安全", local):
        refs = [r for r in refs if r not in ("OP-05", "05B/B-10")] + ["OP-06"]
        question = "按场所和时段列出需核定的风险条件、谁有权暂停、如何通知现场、何时获准恢复及复验记录。专业阈值和措施依据场地方、专业责任方及本包有效文件单核。"
    if kind == "risk" and re.search("事前|风险评估|风险分析|预判", local):
        question = "演练前按场所与时段识别暴露点、发生条件和影响，说明预防措施与转入相应预案的依据。"
    if mode == "execute":
        refs = [k for k in refs if not k.startswith(("ST-", "FX-", "VA-", "NXI-"))]
    return kind, steps, question, list(dict.fromkeys(refs)), model


def topic(key):
    return key.split("/")[0] if "/" in key else GROUP[key.split("-")[0]]


# 同一标题在不同评分档下要交出的证据可能完全不同。保留原档全文供人工补足。
TESTS = [
    ("独特|创新|创意新颖|差异化", "做可比较的片段，指出项目事实如何改变作品及淘汰另一案的理由。", "ST-05"),
    (
        "因地制宜|贴合|地域|地方特色|本土",
        "锁定一条当期本地事实，在作品或现场方案中指出由它改变的选择。",
        "",
    ),
    (
        "社会影响|社会价值|活动价值|转化效果|成效可测|效果评估|效果监测|量化评估|评估指标",
        "提出可观察的行为和取数口径，写清基线、分母、复测、归因边界和退改条件。",
        "ME-05",
    ),
    (
        "时限|响应时间|快速.{0,3}响应|及时响应",
        "逐项交代计时起点、责任、时限来源、超时升级、复核及回执。",
        "",
    ),
    (
        "分工|岗位职责|专业配置|数量充足",
        "用同一时段的任务反推人员、交接口令、替补条件与可核凭据。岗位分工优先用可编辑表。",
        "CI-07",
    ),
    (
        "多渠道|匹配宣传平台|媒体组合|平台适配|精准投放",
        "按渠道拆开受众、消息形态、承接、授权和去重证据。",
        "ME-04",
    ),
    (
        "流程清晰|操作性|可实施|可行性|解决措施|流程具有",
        "拿一次实际或拟议任务走完工序，列异常分支、复验条件与留档。",
        "",
    ),
    ("样片|样稿|效果图|实物样品|展示样图", "把规定规格、件数和当次实际作品逐件对齐，明确提交位置。", ""),
    ("对照组|基线|样本量|归因", "分开交代样本选择、参照条件、采集窗口和无法分离的影响。", "ME-05"),
    ("AI[ ]?可见度|生成式搜索|大模型回答", "固定问题与核验事实，检查错误、遗漏和复测差异。", "ME-06"),
]


def rubric(ch, sub, kind, mode, refs):
    if kind == "proof":
        return [dict(trigger="原件核验", test=TASKS["proof"][1])]
    best = ch.get("best") or ""
    text = best + " " + sub.get("focus", "")
    checks = []
    for pattern, test, extra in TESTS:
        m = re.search(pattern, text, re.I)
        if not m:
            continue
        if extra == "ST-05" and (kind not in GEN or mode == "execute"):
            continue
        if extra.startswith("ME") and (
            kind not in GEN | {"social", "network", "learn", "visibility", "sense"}
            or (mode == "execute" and kind not in ("learn", "visibility"))
        ):
            continue
        if (
            len(ch["subs"]) > 1
            and extra == "ME-06"
            and not re.search(pattern, sub["name"] + " " + sub.get("focus", ""), re.I)
        ):
            continue
        if extra and extra not in refs:
            refs.append(extra)
        checks.append(dict(trigger=m[0], test=test))
    return checks
