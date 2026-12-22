"""自制静态 SVG 流程图、架构图的离线结构初筛。仍需渲染检查版面与可读性。

仅近似处理常用样式和隐藏条件，不实现浏览器级 CSS、几何或安全验证。
"""

import math
import re
from pathlib import Path
from xml.etree import ElementTree as ET


_SVG = "{http://www.w3.org/2000/svg}"
_NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?"
_BLOCKED = set(
    "image feimage script foreignobject iframe embed object video audio "
    "animate animatemotion animatetransform animatecolor set discard".split()
)
_HIDDEN = set(
    "defs marker symbol pattern clipPath mask filter metadata title desc "
    "linearGradient radialGradient style".split()
)
_SHAPES = {
    "rect": ("width", "height"),
    "circle": ("r",),
    "ellipse": ("rx", "ry"),
    "line": (),
    "polyline": ("points",),
    "polygon": ("points",),
    "path": ("d",),
}
_CASCADE = "visibility fill stroke fill-opacity stroke-opacity stroke-width font-size".split()
_PROPS = set(_CASCADE) | set("display opacity width height r rx ry d".split())
_SIZE = 8 * 1024 * 1024


def _tag(name):
    return name.rsplit("}", 1)[-1]


def _zero(value):
    return bool(re.fullmatch(r"[+-]?(?:0+(?:\.0*)?|\.0+)(?:[a-z]+|%)?", value.strip(), re.I))


def _content(value):
    return bool(re.search(r"[^\s\u200b-\u200f\u2060\ufeff]", value or ""))


def _geometry(tag, props):
    if tag == "line":
        return any(props.get(k + "1", "0") != props.get(k + "2", "0") for k in ("x", "y"))
    for key in _SHAPES[tag]:
        value = props.get(key, "").strip()
        if not value or _zero(value) or (key not in {"d", "points"} and value.startswith("-")):
            return False
    return True


def _declarations(css):
    result = {}
    for part in css.split(";"):
        key, sep, value = part.partition(":")
        key = key.strip().lower()
        if sep and key in _PROPS:
            result[key] = value.split("!")[0].strip().lower()
    return result


def _inspect(root):
    ids, refs, rules = {}, set(), {}

    def reference(value):
        value = value.strip()
        if not value.startswith("#") or len(value) == 1 or any(c.isspace() for c in value):
            raise ValueError("SVG 仅允许指向图内 ID 的引用，禁止外链或内嵌资源")
        refs.add(value[1:])

    def css_check(value):
        value = re.sub(r"/\*.*?\*/", "", value, flags=re.S)
        if "\\" in value or re.search(r"@\s*import\b|javascript\s*:|expression\s*\(", value, re.I):
            raise ValueError("SVG 样式含导入、脚本或无法复核的转义")
        for token in re.finditer(r"\burl\s*\(", value, re.I):
            end = value.find(")", token.end())
            if end == -1:
                raise ValueError("SVG 样式引用不完整")
            target = value[token.end() : end].strip()
            if len(target) >= 2 and target[0] in "\"'" and target[-1] == target[0]:
                target = target[1:-1]
            reference(target)
        return value

    for n, el in enumerate(root.iter()):
        if n >= 50000:
            raise ValueError("SVG 节点超过 50000 个，超出离线初筛范围")
        tag = _tag(el.tag).lower()
        if tag in _BLOCKED:
            raise ValueError(f"静态 SVG 不允许位图、脚本、动画或嵌入元素 <{tag}>")
        for attr, value in el.items():
            key = _tag(attr).lower()
            if key == "id":
                if not value or any(c.isspace() for c in value) or value in ids:
                    raise ValueError(f"SVG 的 ID 为空、含空白或重复：{value[:80]}")
                ids[value] = el
            elif key.startswith("on") or key in {"base", "src", "srcset"}:
                raise ValueError(f"SVG 不允许事件或外部资源属性 {key}")
            elif key == "href":
                reference(value)
            elif key == "style":
                el.set(attr, css_check(value))
            elif key in {
                "fill",
                "stroke",
                "filter",
                "mask",
                "clip-path",
                "cursor",
                "marker",
                "marker-start",
                "marker-mid",
                "marker-end",
                "color-profile",
                "background",
                "background-image",
                "mask-image",
                "shape-inside",
                "shape-subtract",
            }:
                css_check(value)
        if tag == "style":
            css = css_check("".join(el.itertext()))
            for block in css.split("}"):
                selectors, sep, body = block.partition("{")
                if sep:
                    props = _declarations(body)
                    for selector in selectors.split(","):
                        rules.setdefault(selector.strip(), {}).update(props)
    missing = refs.difference(ids)
    if missing:
        raise ValueError(f"SVG 内部引用缺少对应 ID：{min(missing)[:80]}")
    return ids, rules


def check_diagram(path: Path) -> dict:
    """返回 viewBox 和可见候选图元、文本计数。结构不合格或无法读取时抛出 ValueError。"""
    try:
        with Path(path).open("rb") as source:
            raw = source.read(_SIZE + 1)
        if len(raw) > _SIZE:
            raise ValueError("SVG 超过 8 MiB，超出离线初筛范围")
        xml = raw.decode("utf-8-sig")
        if "\x00" in xml or re.search(r"<!\s*(?:DOCTYPE|ENTITY)|<\?xml-stylesheet", xml, re.I):
            raise ValueError("SVG 不允许 DTD、实体声明、外部样式表或空字节")
        root = ET.fromstring(xml)
    except (OSError, UnicodeError, ET.ParseError) as exc:
        raise ValueError(f"无法读取或解析 UTF-8 SVG：{exc}") from exc
    if root.tag not in ("svg", _SVG + "svg"):
        raise ValueError("根元素必须是 SVG 的 <svg>")
    parts = re.split(r"\s*,\s*|\s+", root.get("viewBox", "").strip())
    if len(parts) != 4 or not all(re.fullmatch(_NUMBER, p) for p in parts):
        raise ValueError("SVG viewBox 必须包含四个数值")
    box = list(map(float, parts))
    if not all(map(math.isfinite, box)) or min(box[2:]) <= 0:
        raise ValueError("SVG viewBox 数值必须有限且宽高为正")
    ids, rules = _inspect(root)
    counts = {"viewBox": box, "texts": 0, "shapes": 0}
    visits = 0

    def walk(el, inherited, depth=0, instance=False):
        nonlocal visits
        visits += 1
        if depth > 96 or visits > 50000:
            raise ValueError("SVG 嵌套过深、引用循环或展开节点过多")
        tag = el.tag.removeprefix(_SVG)
        if tag.startswith("{") or (tag in _HIDDEN and not (instance and tag == "symbol")):
            return False
        props = {**inherited, **el.attrib}
        classes = ["." + c for c in el.get("class", "").split()]
        for selector in ["*", tag, *classes, *(tag + c for c in classes), "#" + el.get("id", "")]:
            props.update(rules.get(selector, {}))
        props.update(_declarations(el.get("style", "")))
        if props.get("display") == "none" or _zero(props.get("opacity", "")):
            return False
        child_props = {k: props[k] for k in _CASCADE if k in props}
        if tag == "use":
            href = el.get("href") or el.get("{http://www.w3.org/1999/xlink}href")
            if href:
                walk(ids[href.strip()[1:]], child_props, depth + 1, True)
            return False

        def paint(key):
            color = props.get(key, "black" if key == "fill" else "none")
            return color.strip().lower() not in {"none", "transparent"} and not _zero(
                props.get(key + "-opacity", "")
            )

        visible = props.get("visibility") not in {"hidden", "collapse"} and (
            (tag != "line" and paint("fill"))
            or (paint("stroke") and not _zero(props.get("stroke-width", "")))
        )
        if visible and tag in _SHAPES and _geometry(tag, props):
            counts["shapes"] += 1
        label = tag in {"text", "tspan", "textPath", "a"}
        readable = label and visible and not _zero(props.get("font-size", ""))
        has_text = readable and _content(el.text)
        for child in el:
            content = walk(child, child_props, depth + 1)
            has_text |= (label and content) or (readable and _content(child.tail))
        if tag == "text" and has_text:
            counts["texts"] += 1
        return has_text

    walk(root, {})
    if not counts["texts"]:
        raise ValueError("SVG 缺少可见、非空且可编辑的 <text> 文字")
    if not counts["shapes"]:
        raise ValueError("SVG 缺少可见的矢量图形结构")
    return counts


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    args = p.parse_args()
    try:
        result = check_diagram(args.file)
    except (ValueError, OSError) as exc:
        p.exit(1, "SVG 待修正。" + str(exc) + "\n")
    print(
        "SVG 结构初筛通过。文本",
        result["texts"],
        "处，图元",
        result["shapes"],
        "个。另核渲染、方向与版面。",
    )
