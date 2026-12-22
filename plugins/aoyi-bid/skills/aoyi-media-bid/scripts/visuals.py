"""按评分子项给出内部制作指令。只读规则与项目清单，调用图像工具由当前 Codex 执行。"""

import re
from collections import Counter

from workbench import inside, digest, require

GUIDE = "references/visuals.md"
# 单项可以同时需要一幅画、一张图和一个可以运行的成果。
ROUTES = {
    "art": ("imagegen", "直接调用内置 image_gen 生成原创底图和各载体实样，实看后另排准确文字。"),
    "board": (
        "imagegen",
        "直接调用 image_gen 分镜出图。同一角色和场景沿用参考帧，按镜序核动作、光向和声画时码。",
    ),
    "demo": (
        "imagegen",
        "直接调用 image_gen 生成视觉 Demo 的代表画面和关键状态。核界面文案、操作反馈和恢复。",
    ),
    "flow": ("svg", "编写可编辑 SVG。走完正常、退回、异常与恢复路径，核决策条件和箭头。"),
    "architecture": ("svg", "编写可编辑 SVG。核组织、系统或信号边界，注明连接方向和对象，分清主备。"),
    "map": ("svg", "按可核实关系绘制可编辑 SVG，注明关系含义。需真实位置时使用已核底图。"),
    "prototype": ("prototype", "交付可点击原型或可运行页面，走通关键路径和失败恢复，记录测试和版本。"),
    "clip": ("video", "按规定制作可播放文件，验时长、画幅、声音、字幕与播放，不用静帧代交。"),
    "model": ("3d", "按同一模型出视图，核尺寸和机位。需要创意贴图时另制底图。"),
    "data": ("native", "从核准数据生成原生可编辑图表，核单位、基期、分母及数值。"),
    "original": ("source", "使用经授权的真实材料，核来源、有效性和原件页位。不得合成事实证明。"),
}
DIAGRAMS = {"流程图", "架构图", "关系图"}
RASTER = {".png", ".jpg", ".jpeg", ".webp"}
FORBID = r"(?:不得|禁用|禁止|不允许|不可|不采用|不能)(?:使用|采用|由|通过|用|采用生成式)?(?:生成式)?(?:AI|人工智能|AIGC|机器生成|生成式工具)|(?:禁止|不得)生成(?:图片|图像)"
NOART = r"(?:只|仅)(?:需|交|提供|提交|制作|要求|用)?(?:文字|脚本|分镜文字|文案|文字脚本|书面说明)|纯文字|(?:无需|不需要|禁止|不含|不要求)(?:另行|额外)?(?:出图|绘图|画面|配图|图片)"
OFF = r"(?:无需|不需(?:要)?|不做|不含|不涉及|不要求|不提供|免交|不提交|禁止)(?:制作|设计|提供|提交|绘制|另附|出具|生成|另外|单独|新增|开发|任何|可点击|可运行|可播放|交付|使用|原创|实际|完整|视频|动态|静态|交互式|文字|画面|的){0,4}"


def pick(task, text, blocked):
    """只主动判断本节实际承担的图种。共享要求和大章评分不替小节加作品。"""
    if task["task"] == "proof":
        return ["original"]
    text = re.sub(r"\s+", "", text)
    bits = [s for s in re.split(r"[。；;，,、\n]|但需|另需", text) if s]

    def has(p):
        return any(re.search(p, s, re.I) and not re.search(OFF + "(?:" + p + ")", s, re.I) for s in bits)

    result = []
    if has(
        "流程图|流程架构|审核流程|业务流程|操作流程|服务流程|工作流程|处置流程|应急预案|异常处理路径|交接流程|泳道图|流程示意|状态图|检查步骤|服务过程控制|受众路径图|用户旅程图"
    ):
        result.append("flow")
    if has(
        "架构图|组织架构|系统架构|技术架构|组织结构图|数据流图|拓扑图|信号路径|信号链路|播控系统|指挥层级|组网图|系统分层"
    ):
        result.append("architecture")
    if has(
        "关系图|技术路线图|传播路线图|逻辑结构图|层级图|影响力图谱|关系网络图|传播路径图|矩阵关系|逻辑图|思维导图|示意性动线"
    ):
        result.append("map")
    if has("柱状图|折线图|饼图|趋势图|数据图表|统计图|原生图表"):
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
    text_only = re.search(NOART, text)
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
        and ("space" in jobs or has("三维建模|空间建模|模型视图|多视角效果图|场地平面布置图"))
    ):
        result.append("model")
    if blocked or text_only or existing:
        return result
    # 涉及创意图时需实际生图。逻辑图、原件和空间视图走各自的制作方式。
    if has(
        "主视觉|创意图|创意画面|概念效果图|美术效果图|创意效果图|创意绘画|手绘插图|海报|宣传画|插画|插图|宣传配图|原创配图|画面设计|视觉样稿|氛围图|概念画|文创设计|文创包装|包装设计|包装效果图|产品效果图|文创效果图|IP形象|品牌形象|宣传折页|形象海报|背景纹理|原创贴图|创意配图|长图设计|电商详情页|图文封面|平面广告|邀请函设计|形象设计|场景概念图|视觉设计稿|创意绘制|手绘风格"
    ) or (
        not result
        and has(
            "画图|配图设计|(?:概念|原创|创意)绘图|氛围效果图|原画设计|宣传图片|产品样机|主题画面|^配图$"
        )
    ):
        result.append("art")
    board = has(
        "分镜|故事板|关键帧|主题短视频|宣传片拍摄|短视频拍摄|视频拍摄|拍摄宣传片|宣传片创意|宣传片脚本|短片创意|拍摄方案分镜|电影脚本|拍摄脚本|短视频创作|动画脚本|视频脚本"
    )
    if (board or ("film" in jobs and (clip or has("短片|宣传片|关键镜头")))) and not re.search(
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
    global_stop = re.search(FORBID, str(plan.get("constraints", [])).replace(" ", ""), re.I)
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
        blocked = global_stop or re.search(
            FORBID,
            " ".join([text, t.get("best") or ""] + [plan["requirements"][k] for k in t["req"]]).replace(
                " ", ""
            ),
            re.I,
        )
        if blocked:
            for it in t.get("interfaces", {}).values():
                if it["scope"] == "design":
                    it["action"] = "按原件设计并验证关键状态，仅用获准的非生成式制作方法。"
            t["visual_limit"] = "停用生成式出图，按原件改用获准设计稿、实拍或人工绘制。"
        choices = pick(t, text, blocked)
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
            if blocked or t["mode"] == "execute" or t.get("footage_scope") or re.search(NOART, text):
                require(not set(override) & {"art", "board", "demo"}, "当前范围不允许新增生成图 " + pos)
            if any(i["scope"] == "design" for i in t.get("interfaces", {}).values()) and "demo" in choices:
                require("demo" in override, "须先核准界面范围 " + pos)
            if any(i["scope"] == "fixed" for i in t.get("interfaces", {}).values()):
                require(not set(override) & {"demo", "prototype"}, "既定界面须先核实范围 " + pos)
            choices = override
        if not choices:
            continue
        t["visuals"] = {}
        for key in choices:
            method, action = ROUTES[key]
            t["visuals"][key] = dict(method=method, action=action, guide=GUIDE)
            summary.setdefault(key, dict(method=method, action=action, sections=[]))["sections"].append(pos)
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
            item["kind"] not in {"分镜", "交互界面", "影片", "视觉样稿"} and not item.get("film"),
            "不能以逻辑图代替分镜、界面样稿或样片",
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
