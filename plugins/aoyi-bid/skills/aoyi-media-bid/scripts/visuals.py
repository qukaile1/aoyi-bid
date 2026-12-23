"""按评分子项给出内部制作指令。只读规则与项目清单，调用图像工具由当前 Codex 执行。"""

import re
from collections import Counter

from workbench import inside, digest, require

GUIDE = "references/visuals.md"
BUILTIN_IMAGE = (
    "重点创意、飞机稿、样机、关键帧与视觉 Demo 默认用 Codex 内置生图（image_gen）。核采购限制及素材授权后实际出图。"
    "不可用时仅暂停相关画面，给出备选方案等人确认。禁用 SVG 拼画或转存替代，不擅自调用第三方服务。"
)
# 单项可以同时需要一幅画、一张图和一个可以运行的成果。
ROUTES = {
    "art": ("imagegen", BUILTIN_IMAGE + "获准后生成原创底图与载体样机，另排准确文字。"),
    "board": (
        "imagegen",
        BUILTIN_IMAGE + "按镜号交独立画面，角色和场景沿用参考帧，默认加一页九宫格概览。镜头数与关键帧数分别核实。",
    ),
    "demo": (
        "imagegen",
        BUILTIN_IMAGE + "核代表画面和关键状态，实看界面文案、操作反馈与恢复。",
    ),
    "flow": ("svg", "编写可编辑 SVG。走完正常、退回、异常与恢复路径，核决策条件和箭头。"),
    "architecture": ("svg", "编写可编辑 SVG。核组织、系统或信号边界，注明连接方向和对象，分清主备。"),
    "map": ("svg", "按可核实关系绘制可编辑 SVG，注明关系含义。需真实位置时使用已核底图。"),
    "prototype": ("prototype", "交付可点击原型或可运行页面，走通关键路径和失败恢复，记录测试和版本。"),
    "clip": ("video", "按规定制作可播放文件，验时长、画幅、声音、字幕与播放，不用静帧代交。"),
    "model": ("3d", "按同一模型出视图，核尺寸和机位。需要创意贴图时另制底图。"),
    "schedule": (
        "native",
        "按原件选择原生可编辑排期。跨阶段用 Roadmap，依赖工期用甘特图，发布用内容日历，"
        "关键换场按分钟复算。核责任岗、交接和查验凭据，标明待确认条件。",
    ),
    "data": ("native", "从核准数据生成原生可编辑图表，核单位、基期、分母及数值。"),
    "original": ("source", "使用经授权的真实材料，核来源、有效性和原件页位。不得合成事实证明。"),
}
DIAGRAMS = {"流程图", "架构图", "关系图"}
CREATIVE = {"主视觉", "海报", "品牌", "包装", "文创", "分镜", "交互界面", "影片", "视觉样稿"}
RASTER = {".png", ".jpg", ".jpeg", ".webp"}
FORBID = r"(?:不得|禁用|禁止|不允许|不可|不采用|不能)(?:使用|采用|由|通过|用|采用生成式)?(?:生成式)?(?:AI|人工智能|AIGC|机器生成|生成式工具)|(?:禁止|不得)生成(?:图片|图像)"
NOART = r"(?:只|仅)(?:需|限|要求)?(?:交|提供|提交|制作|用)?(?:文字|脚本|分镜文字|文案|文字脚本|书面说明)|纯文字|(?:无须|无需|不需|不需要|禁止|不得|不含|不要求)(?:另行|额外)?(?:出图|绘图|画面|配图|图片)"
OFF = r"(?:无须|无需|不用|不要|不得|不需(?:要)?|不做|不含|不涉及|不要求|不提供|免交|不提交|禁止)(?:做|制作|设计|提供|提交|绘制|另交|另附|出具|生成|另外|单独|新增|开发|任何|可点击|可运行|可播放|交付|使用|原创|实际|完整|视频|动态|静态|交互式|文字|画面|的){0,4}"


# 图名或明确的排期任务才派工。按已有档期投放、核对排期等不另制图。
SCHEDULE = re.compile(
    r"(?<!技术)(?<!传播)roadmap(?![A-Za-z])|(?:项目|活动|进度|实施|履约|阶段)路线图|甘特[图表]|gantt(?:chart)?|"
    r"(?:投放|内容|运营|发布)日历|传播节奏图|排期(?:[表图]|泳道图)|进度(?:计划)?[图表]|里程碑(?:计划)?[图表]|"
    r"分钟级(?:时间轴|台本|换场|转场|切换|流程|排期)|(?:换场|转场|切换).{0,6}(?:时间轴|到分钟|分钟级)|"
    r"(?:编制|提交|制定|提供|安排|绘制|列出|编排|给出|制作|做).{0,10}(?:排期|进度计划|进度安排)(?!说明)|"
    r"^(?:项目|活动|总体|整体|总|全案|全程|项目总|项目实施|实施总|媒体|媒介|投放|制作|发布|拍摄|传播|内容|履约|实施|执行|工作|计划){0,4}(?:排期|进度计划|进度安排)$",
    re.I,
)
SKIP_SCHEDULE = re.compile(
    r"无须|无需|不需|不用|不要|不得|免交|不做|不含|不涉及|不要求|不提供|不提交|禁止|不另|不必|不设|"
    r"沿用|依照|按(?:照)?(?:已定|核准|既有|原有|指定|采购人|甲方|原)?的?(?:排期|进度)|"
    r"核对|核实|复核|校对|以.+为准|由(?:采购人|甲方)(?:负责|提供|给定|确定)|截图|原件|扫描件"
)
NO_CHART = re.compile(
    r"(?:仅|只)(?:限|需|要求)?(?:交|提交|提供|用)?(?:文字|书面说明)|纯文字|"
    r"(?:无需|无须|不得|不含|不要求|禁止|不要|不需要)(?:额外|另行|任何|提交|包括|提供|绘制|制作){0,3}"
    r"(?:出图|绘图|图表|图示|任何图)"
)


# Table hints concern section copy only. They never authorise illustration or replace evidence.
TABLE_TOPICS = {
    "script": (r"(?<!分镜)(?<!分镜头)(?<!运维)(?<!测试)(?<!代码)(?<!自动化)(?<!应急)(?<!演练)脚本|解说词与画面|声画台本",
               "按时段列画面与动作、旁白与同期声、屏幕文字。"),
    "shots": (r"分镜(?:头)?|逐镜|镜头清单|镜号", "逐镜列镜号、时长、景别与运镜、画面与动作、声音。按镜号对应应交画面。"),
    "staff": (r"(?:人员|团队|工作|岗位|项目组|成员|职责|摄制组)(?:职责|责任|任务)?分工|岗位职责|人员职责|岗位分配|职责分配|人员安排|职责划分",
              "逐岗列岗位、主要职责、协作交接、交付成果。身份及资格另据原件。"),
}
NO_TABLE = re.compile(
    r"(?:不得|禁止|不用|无需|不需(?:要)?|不含|不允许|不要求|不采用|不使用|不做|不要)(?:另行|绘制|制作|使用|用|采用|附|提交|任何|自制|以){0,3}(?:表格|图表|制表|列表)|"
    r"纯文字|(?:仅|只)(?:需|限|允许)?(?:交|提交|提供|用|以)?(?:文字段落|连续文字|自然段|段落|纯文本)|"
    r"(?:按|用|沿用|照填|采用|套用|填写)(?:照)?(?:指定|采购人|附件|规定|提供的|给定的){1,3}(?:原表|表式|表格|表单|模板)|指定原表|沿用原表|按原表|照填原表"
)
WRITTEN_FILM = r"分镜(?:头)?(?:脚本|明细|清单|表)|脚本表|文字分镜|镜头表|(?:仅|只)(?:要求|需|限)?(?:交|给|提供|提交|编制|编写|撰写)?(?:视频|短视频|拍摄|短片|宣传片|影片|动画|电影)脚本"


def table_hints(task, text, limits=""):
    """原表和章节交付边界优先。多个小节共用的条款不重复派表。"""
    text = re.sub(r"\s+", "", text)
    if task["task"] == "proof" or NO_TABLE.search(text) or NO_TABLE.search(limits):
        return {}
    result = {}
    parts = re.split(r"[。；;，,、]|但(?:仍需|须|需)?", text)
    for key, (pattern, detail) in TABLE_TOPICS.items():
        if key == "script" and not re.search("影视|影片|电影|广告片|微剧|短剧|视频|短片|宣传片|纪录片|拍摄|动画|分镜|声画|编导|专题片", text) and task["task"] != "film":
            continue
        if re.search(r"(?:免交|不用|无需|不需要|不得|禁止|不提供|不提交|不含|不要求|不要|无须|不制作)(?:另交|另做|提供|提交|制作|编写|编制|撰写|短视频|视频|拍摄|短片|宣传片|文字|新的|原创){0,4}(?:" + pattern + ")", text + "；" + limits):
            continue
        for part in parts:
            if not re.search(pattern, part) or re.search(r"(?:仅|只)(?:核对|审查|审阅|校对|检查)|(?:采购人|甲方)(?:已|负责)?提供|已提供|沿用既有|原件扫描|合同复印件", part):
                continue
            result[key] = detail
            break
    return result


def pick(task, text, blocked, no_chart=False):
    """只主动判断本节实际承担的图种。共享要求和大章评分不替小节加作品。"""
    if task["task"] == "proof":
        return ["original"]
    text = re.sub(r"\s+", "", text.replace("\n", "；"))
    bits = [s for s in re.split(r"[。；;，,、]|但(?:仍需|需|须|要|请)?|另需|以及", text) if s]

    def has(p):
        return any(re.search(p, s, re.I) and not re.search(OFF + "(?:" + p + ")", s, re.I) for s in bits)

    result = []
    text_only = re.search(NOART, text)
    scheduled = [s for s in bits if SCHEDULE.search(s) and not SKIP_SCHEDULE.search(s)]
    no_chart = no_chart or NO_CHART.search(text)
    if scheduled:
        if not no_chart:
            result.append("schedule")
        # “宣传片拍摄排期表”只给排期任务。并列要求的作品仍分别派工。
        bits = [s for s in bits if s not in scheduled or re.search("与|和|及|并|同时|另", s)]
    if not no_chart and has(
        "流程图|流程架构|审核流程|业务流程|操作流程|服务流程|工作流程|处置流程|应急预案|异常处理路径|交接流程|泳道图|流程示意|状态图|检查步骤|服务过程控制|受众路径图|用户旅程图"
    ):
        result.append("flow")
    if not no_chart and has(
        "架构图|组织架构|系统架构|技术架构|组织结构图|数据流图|拓扑图|信号路径|信号链路|播控系统|指挥层级|组网图|系统分层"
    ):
        result.append("architecture")
    if not no_chart and has(
        "关系图|技术路线图|技术roadmap|传播路线图|传播roadmap|逻辑结构图|层级图|影响力图谱|关系网络图|传播路径图|矩阵关系|逻辑图|思维导图|示意性动线"
    ):
        result.append("map")
    if not no_chart and has("柱状图|折线图|饼图|趋势图|数据图表|统计图|原生图表"):
        result.append("data")
    if has(
        "真实(?:交付|项目|案例|后台|运行|系统|平台)?截图|实机截图|真实照片|历史照片|过往作品|实拍原片|原件扫描|授权书原件|现有系统演示|既有系统演示|上线截图"
    ):
        result.append("original")
    if task.get("footage_scope") or task["mode"] == "execute":
        if task.get("footage_scope") == "edit" and has("样片|成片|视频demo|试剪片"):
            result.append("clip")
        return result

    jobs = task["jobs"]
    ui = [i["scope"] for i in task.get("interfaces", {}).values()]
    fixed = "fixed" in ui and "design" not in ui
    existing = has(
        "仅(?:需|用|提供|提交|展示)?(?:实机|实拍|现有|已有|真实)|沿用(?:原稿|定稿|现有)|现有系统演示|既有系统演示|只用原图|仅展示原图|已有成片|采购人提供的成片"
    )
    if (
        not fixed
        and not existing
        and not text_only
        and has(
            "可点击|可操作原型|可运行|交互式demo|可交互demo|可操作demo|功能demo|原型演示|实现交互|可操作页面|在线原型"
        )
    ):
        result.append("prototype")
    clip = has("样片|成片交付|可播放|视频demo|动态分镜|动态样稿|动画demo|视频小样|试拍片")
    if clip and not text_only and not existing:
        result.append("clip")
    if (
        not text_only
        and not existing
        and (
            ("space" in jobs and "schedule" not in result)
            or has("三维建模|空间建模|模型视图|多视角效果图|场地平面布置图")
        )
    ):
        result.append("model")
    if blocked or text_only or existing:
        return result
    # 涉及创意图时需实际生图。逻辑图、原件和空间视图走各自的制作方式。
    if has(
        "主视觉|飞机稿|(?:重点|创意|视觉|场景|包装|投放|产品|实景|海报|车内屏|大屏|户外|车厢)样机|创意图|创意画面|概念效果图|美术效果图|创意效果图|创意绘画|手绘插图|海报|宣传画|插画|插图|宣传配图|原创配图|画面设计|视觉样稿|氛围图|概念画|文创设计|文创包装|包装设计|包装效果图|产品效果图|文创效果图|IP形象|品牌形象|宣传折页|形象海报|背景纹理|原创贴图|创意配图|长图设计|电商详情页|图文封面|平面广告|邀请函设计|形象设计|场景概念图|视觉设计稿|创意绘制|手绘风格"
    ) or (
        not result
        and has(
            "画图|配图设计|(?:概念|原创|创意)绘图|氛围效果图|原画设计|宣传图片|产品样机|主题画面|^配图$"
        )
    ):
        result.append("art")
    # 明确的文字分镜表不单独触发制图，另要样帧、故事板或样片时保留。
    frame_request = has("九宫格分镜|分镜九宫格|九帧分镜|关键帧|样帧|故事板|画面分镜|分镜(?:头)?图|逐镜出图|配图|分镜画面")
    written = not (clip or frame_request) and (
        has(WRITTEN_FILM)
        or re.search(r"(?:(?:采购人|甲方)(?:已|负责)?提供|已提供|(?:仅|只)(?:核对|审查|审阅|校对|检查)).{0,8}(?:脚本|分镜)", text)
    )
    board = has(
        "分镜|故事板|关键帧|主题短视频|宣传片拍摄|短视频拍摄|视频拍摄|拍摄宣传片|宣传片创意|宣传片脚本|短片创意|拍摄方案分镜|九宫格故事板|电影脚本|拍摄脚本|短视频创作|动画脚本|视频脚本"
    )
    needs_frames = board or has("样帧|分镜画面") or (
        "film" in jobs and (clip or has("短片|宣传片|关键镜头"))
    )
    if not written and needs_frames and not re.search(
        "(?:无需|不需(?:要)?|不含|不涉及|禁止)(?:绘制|制作|提交|提供)?(?:视频)?分镜", text
    ):
        result.append("board")
    if not fixed and (
        "design" in ui
        or "prototype" in result
        or has(
            "demo|界面效果图|视觉原型|界面设计|界面样稿|互动页面|界面原型|页面样稿|交互样稿|交互体验的?关键状态|互动原型|原型页面|UI样机|界面小样|交互demo"
        )
    ):
        if not (
            (clip or has("分镜demo"))
            and "board" in result
            and "design" not in ui
            and not has("界面|交互|页面")
        ):
            result.append("demo")
    return result


def plan_visuals(plan, data):
    counts = Counter(k for t in plan["tasks"].values() for k in t["req"])
    limits = re.sub(r"\s+", "", str(plan.get("constraints", [])))
    global_stop = re.search(FORBID, limits, re.I)
    global_text_only = re.search(NOART, limits)
    global_chart_limit = NO_CHART.search(limits)
    summary = {}
    for pos, t in plan["tasks"].items():
        i, j = [int(v) - 1 for v in pos.split(".")]
        ch = data["chapters"][i]
        sub = ch["subs"][j]
        scope = [t["heading"], t.get("focus", ""), t.get("write", "")]
        if len(ch["subs"]) == 1:
            scope.extend([t["chapter"], t.get("best") or ""])
        scope.extend(plan["requirements"][k] for k in t["req"] if counts[k] == 1)
        text = "；".join(scope)
        hints = table_hints(t, text, limits)
        if hints:
            t["tables"] = hints
        blocked = global_stop or re.search(
            FORBID,
            " ".join([text, t.get("best") or ""] + [plan["requirements"][k] for k in t["req"]]).replace(
                " ", ""
            ),
            re.I,
        )
        if blocked or global_text_only:
            for it in t.get("interfaces", {}).values():
                if it["scope"] == "design":
                    it["action"] = "按原件设计并验证关键状态，仅用获准的非生成式制作方法。"
            t["visual_limit"] = "停用生成式出图，按原件改用获准设计稿、实拍或人工绘制。"
            if global_text_only:
                t["visual_limit"] = "本包有文字或出图限制，按原件核定允许的交付形式。"
        no_chart = global_chart_limit or NO_CHART.search(re.sub(r"\s+", "", text))
        choices = pick(t, text, blocked or global_text_only, no_chart)
        if "visuals" in sub:
            override = sub["visuals"]
            require(
                isinstance(override, list)
                and len(set(override)) == len(override)
                and set(override) <= set(ROUTES)
                and sub.get("basis", "").strip(),
                "图种调整须有条款依据 " + pos,
            )
            mandatory = set(choices) & {"original", "prototype", "clip", "model"}
            require(mandatory <= set(override), "不可省略实物、原型、模型或凭证 " + pos)
            if t["task"] == "proof":
                require(override == ["original"], "证明材料须取原件 " + pos)
            if no_chart:
                require(not set(override) & {"schedule", "flow", "architecture", "map", "data"},
                        "图表受限，须先核准范围 " + pos)
            if blocked or global_text_only or t["mode"] == "execute" or t.get("footage_scope") or re.search(NOART, text):
                require(not set(override) & {"art", "board", "demo"}, "当前范围不允许新增生成图 " + pos)
            if any(i["scope"] == "design" for i in t.get("interfaces", {}).values()) and "demo" in choices:
                require("demo" in override, "须先核准界面范围 " + pos)
            if any(i["scope"] == "fixed" for i in t.get("interfaces", {}).values()):
                require(not set(override) & {"demo", "prototype"}, "既定界面须先核实范围 " + pos)
            choices = override
        from deliverables import assign
        if NO_TABLE.search(text + limits):
            require(not set(sub.get("also_show", [])) & {"script", "shots", "staff"},
                    "本节表格受限，请按原表或指定格式编制 " + pos)
        if "board" in choices and not NO_TABLE.search(text + limits):
            t.setdefault("tables", {}).setdefault("shots", TABLE_TOPICS["shots"][1])
        assign(t, text, choices, sub)
        if re.search(r"(?:禁用|不使用|不采用|禁止|不得|无须|无需|不要求|不交|不需要)(?:提交|增加|制作|提供)?九宫格", limits):
            t.get("outputs", {}).pop("grid", None)
        if (re.search(r"(?:只|仅)(?:需|要求)?(?:提供|交|提交|做|制作|补|补充)?(?:一张|一页)?九宫格(?:分镜图|分镜|概览)",text)
                and "grid" in t.get("outputs", {}) and not re.search(r"另(?:交|附|需)|逐镜原图|分镜头表|独立帧",text)):
            # 限定为概览时不把一个单项委托升级成全片制作。
            t["outputs"].pop("board", None)
            t["outputs"].pop("shots", None)
            t.get("tables", {}).pop("shots", None)
        if not choices:
            continue
        t["visuals"] = {}
        for key in choices:
            method, action = ROUTES[key]
            if key == "board" and "grid" in t.get("outputs", {}) and "board" not in t["outputs"]:
                action = BUILTIN_IMAGE + "按原件仅交一张九宫格概览，镜号和时码另排。"
            elif key == "board" and "grid" not in t.get("outputs", {}):
                action = BUILTIN_IMAGE + "按原件逐镜交付独立画面，核镜号和时码。"
            guide = "references/schedule.md" if key == "schedule" else GUIDE
            t["visuals"][key] = dict(method=method, action=action, guide=guide)
            row = summary.setdefault(key, dict(method=method, action=action, guide=guide, sections=[]))
            row["sections"].append(pos)
    return summary


def bind_sources(item, work, base, path, bound, filetype):
    """把实际出图源件纳入原作品封存。旧版未登记制作方式的作品沿用原检查。"""
    diagram = item["kind"] in DIAGRAMS
    method = item.get("render", "svg" if diagram else None)
    require(not diagram or method == "svg", "可编辑逻辑图须提交 SVG 源件")
    if method is None:
        return
    require(method in {"imagegen", "svg"}, "render 仅用于出图与逻辑图")
    if method == "svg":
        require(
            item["kind"] not in CREATIVE
            and not item.get("film"),
            "不能以 SVG 逻辑图代替创意画面、分镜、界面样稿或样片",
        )
        from svg_review import check_diagram

        name = work.get("svg", work["file"])
        src = inside(base, name)
        require(src.suffix.lower() == ".svg", "逻辑图缺可编辑 SVG 源件")
        require(path.suffix.lower() in RASTER | {".pdf", ".svg"}, "逻辑图须有可见预览")
        check_diagram(src)
        if path.suffix.lower() == ".svg":
            require(src == path, "请直接登记送审的 SVG 源件")
        bound[name] = digest(src)
        return
    require(
        not item.get("spatial") and work.get("ux", {}).get("type") != "actual",
        "生成画面不得充当封存模型视图或实机截图",
    )
    require(
        path.suffix.lower() in RASTER | {".pdf", ".docx", ".pptx", ".mp4"}, "请交付真实画面或含画面的作品"
    )
    images = work.get("images", [work["file"]] if path.suffix.lower() in RASTER else [])
    require(
        isinstance(images, list) and images and len(images) == len(set(images)),
        "缺独立的画面文件或重复登记",
    )
    for name in images:
        src = inside(base, name)
        require(src.suffix.lower() in RASTER, "请登记实际 PNG、JPG 或 WebP 画面")
        filetype(src)
        bound[name] = digest(src)
    if item.get("film") == "board" or item["kind"] == "分镜":
        require(item.get("film") == "board", "分镜须用 board 登记镜头时码")
        shots = work["film"]["shots"]
        require(all(s.get("image") in images for s in shots), "有镜头未关联实际画面")
        seen = set()
        for shot in shots:
            sha = bound[shot["image"]]
            require(
                sha not in seen or str(shot.get("reuse") or "").strip(),
                "多个镜头重复同一画面，须补独立帧或说明复用依据",
            )
            seen.add(sha)
