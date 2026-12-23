"""从同包技术要求与评分点定位交互体验，避免跨章节重复出图。"""

import re

from visuals import BUILTIN_IMAGE

SURFACE = re.compile(
    r"(?<![A-Za-z0-9])H[ -]?5(?![A-Za-z0-9])|小程序|交互(?:式)?(?:页面|界面|网页|原型|屏|大屏)|"
    r"互动(?:网页|页面|应用|界面|屏)|触(?:摸|控)屏|移动端页面|网页设计|交互设计|网页原型|交互体验设计|用户操作流程|手机端界面|微站|落地页|"
    r"报名页|预约页|投票页|结果页|活动页|扫码(?:报名|预约|投票|生成)|"
    r"用户界面|界面(?:原型|设计|效果图)|可点击原型|(?:APP|应用|网站|客户端|手机端)(?:首页|界面|交互|页面)|"
    r"(?<![A-Za-z])(?:UI|UX)(?![a-zA-Z])",
    re.I,
)
EXEMPT = re.compile(
    r"(?:无需|不需要|无需新建|不含|不涉及|不要求|不提供|不建设|不采购|不制作|不设计|不开发|不做|禁止)(?:另行|新建|设计|制作|开发|提供|提交)?(?:任何)?$"
)
FIXED = re.compile(
    r"仅(?:需)?(?:在|向)?(?:现有|已有|指定)|仅(?:负责)?(?:发布|投放|挂链|上架|维护|运维|跳转)|不(?:得|需)改版|沿用原界面|界面已定稿|禁止重新设计"
)
DESIGN = re.compile(
    "页面|界面|交互|原型|用户体验|生成|预约|投票|报名|扫码|预览|分享|转发|提交|触控|展示设计"
)
ROLE = dict(story=7, social=5, sense=2, space=4, network=3, film=1, execute=1)


def surface(text):
    for m in SURFACE.finditer(text):
        if not EXEMPT.search(text[: m.start()].rstrip()):
            return True
    return False


def classify(text):
    """同一条款内排除单纯提及现有平台、否定要求和后台管理语境。"""
    for part in re.split(r"[。；\n]", text):
        if re.search(
            "(?:无需|不需要|不含|不涉及|禁止|不做).{0,6}(?:H5|小程序|交互页面|界面设计|微站)", part, re.I
        ) and not re.search("(?:另需|新增|但需)", part):
            continue
        if not surface(part):
            continue
        if FIXED.search(part) and not re.search("新增|新建|重新设计|开发.{0,5}页面", part):
            continue
        if re.search(
            r"仅.{0,10}(转发|推送|链接|上传|发稿)|只需跳转|仅作发布渠道|已有小程序.{0,8}(推送|发布|转发)",
            part,
        ):
            continue
        return True
    return False


def decide(text):
    if re.search("触摸屏|触控屏|互动屏|交互大屏", text):
        return "现场大屏，核站位、触及范围、无人操作复位与下一位隐私。"
    if re.search("小程序", text):
        return "小程序内按宿主导航、授权与返回规则设计，处理内容安全区和跨端差异。"
    if re.search("电脑端|网页后台|桌面端|PC端", text, re.I):
        return "桌面端按指针、键盘和窗口宽度设计。"
    return "移动端参考 iOS 的层次、排版、触控和即时反馈，适配实际承载端。"


def route_interfaces(data, tasks, source):
    """每条需求只定一个主写位置，评分项可补充独立要求。"""
    found = {}
    for pos, t in tasks.items():
        i, j = (int(n) - 1 for n in pos.split("."))
        ch = data["chapters"][i]
        sub = ch["subs"][j]
        override = sub.get("ui")
        if override not in (None, "design", "fixed", "omit") or (
            override and not sub.get("basis", "").strip()
        ):
            raise ValueError("交互范围校正须给 ui 取值及原件依据 " + pos)
        if t["task"] == "proof" or override == "omit":
            continue
        direct = " ".join([t["heading"], t["focus"], t["write"]])
        parent = t["chapter"] + " " + (t["best"] or "") if len(ch["subs"]) == 1 else ""
        signal = classify(direct) or classify(parent)
        priority = ROLE.get(t["task"], 0) + int(signal) * 12 + int(bool(DESIGN.search(direct))) * 3
        if t["task"] in {"risk", "after", "quality", "handoff"}:
            priority -= 20
        if override:
            priority += 50
        hits = [k for k in t["req"] if classify(data["requirement_text"][k])]
        if not hits and (signal or override):
            hits = [f"评分项{pos}"]
        for k in hits:
            context = data["requirement_text"].get(k, "") + " " + direct + " " + parent
            found.setdefault(k, []).append((priority, pos, context, override))
    groups = {}
    for k, rows in found.items():
        priority, pos, context, override = max(rows, key=lambda x: x[0])
        task = tasks[pos]
        fixed = task["mode"] == "execute" or override == "fixed"
        if fixed and override == "design":
            raise ValueError("原件创作范围与交互设计冲突，先复核 " + pos)
        if (
            not override
            and not fixed
            and priority <= 0
            and task["task"] in {"risk", "after", "quality", "handoff"}
        ):
            task.setdefault("ui_review", []).append(k)
            continue
        item = dict(
            section=pos,
            scope="fixed" if fixed else "design",
            surface=decide(context),
            guide="references/interaction.md",
        )
        if fixed:
            item["action"] = "核对现有页面、跳转和交付凭据，沿用指定界面。"
        else:
            item["action"] = BUILTIN_IMAGE + (
                "按原件与禁用限制处理同版关键屏，核入口、操作反馈、结果、失败恢复与纸面可读性。"
            )
            if source != "none":
                for key in ("VA-04", "ME-04"):
                    if key not in task["refs"]:
                        task["refs"].append(key)
                task["steps"] = "".join(x for x in "123456" if x in task["steps"] + "5")
        groups[k] = item
        task.setdefault("interfaces", {})[k] = item
    return groups


def review_work(work, check):
    """仅核内部工作记录，文件必须通过 portfolio 的类型、指纹及权属复核。"""
    ux = work.get("ux", {})
    if not isinstance(ux, dict) or any(
        not check(ux.get(key))
        for key in ("surface", "goal", "entry", "action", "result", "recovery", "label")
    ):
        raise ValueError("界面稿须注明承载端、用户目标、入口、操作、结果、失败恢复与主按钮")
    if len({ux[k].strip() for k in ("entry", "action", "result", "recovery")}) != 4:
        raise ValueError("须分开记录入口、操作、完成与恢复路径")
    if ux.get("type") not in ("mockup", "prototype", "actual"):
        raise ValueError("注明界面效果图、原型预览或真实界面")
    if ux["type"] == "prototype" and not check(ux.get("test")):
        raise ValueError("可交互原型须提供实际操作记录和交付位置")


def match_portfolio(plan, portfolio):
    """项目成册前将已识别的页面任务与当前作品清单逐项对照。"""
    expected = {k for k, row in plan.get("interfaces", {}).items() if row["scope"] == "design"}
    if any(t.get("ui_review") for t in plan.get("tasks", {}).values()):
        raise ValueError("交互需求的主答位置尚未核定，按原件补充或校正")
    if not expected:
        return
    links = set()
    for item in portfolio.get("required", []):
        if item.get("kind") != "交互界面":
            continue
        keys = item.get("covers")
        if not isinstance(keys, list) or not keys or not set(keys) <= expected:
            raise ValueError("界面作品须关联本包交互需求，核对 covers")
        links.update(keys)
    if expected - links:
        raise ValueError("下列交互要求缺界面作品 " + "、".join(sorted(expected - links)))
