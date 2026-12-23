#!/usr/bin/env python3
"""单包目录与成稿复核。字段及判定规则见 references/volume.md。"""
import argparse
import hashlib
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

TARGET = 600


def require(ok, message):
    if not ok:
        raise ValueError(message)


def filled(value):
    return isinstance(value, str) and value.strip().lower() not in {
        "", "-", "待填", "待核", "待补", "未核", "缺失", "todo", "tbd", "..."}


def number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def array(record, key, where):
    items = record.get(key)
    require(isinstance(items, list) and items, f"{where} 缺少非空数组 {key}")
    return items


def check_plan(data):
    require(isinstance(data, dict) and filled(data.get("package")), "必须指定一个标包 package")
    total = data.get("technical_total")
    require(number(total), "technical_total 应为非负数")
    req = array(data, "requirements", "本包")
    require(all(filled(r) for r in req) and len(req) == len(set(req)), "需求编号为空或重复")
    # 整包先对照原文登记表，避免只对已派写的编号做闭环检查。
    if "requirement_text" in data and data.get("scope") != "sample":
        originals = data["requirement_text"]
        require(isinstance(originals, dict) and all(filled(k) for k in originals),
                "requirement_text 应按非空需求编号登记原文")
        omitted = sorted(originals.keys() - set(req))
        absent = sorted(set(req) - originals.keys())
        empty = sorted(k for k, value in originals.items() if not filled(value))
        issues = [label + "、".join(ids) for label, ids in (
            ("原文未列入需求清单 ", omitted), ("需求缺原文编号 ", absent),
            ("需求原文为空 ", empty)) if ids]
        require(not issues, "；".join(issues))
    missing, points, pages, subs = set(req), [], 0, []
    chapters = array(data, "chapters", "本包")
    locked = array(data, "locked_outline", "原件核定目录")
    require(len(chapters) == len(locked), "章数与核定目录不符")
    for i, ch in enumerate(chapters, 1):
        require(isinstance(ch, dict) and all(filled(ch.get(k)) for k in ("name", "source")),
                f"第{i}章缺名称或原件位置")
        score = ch.get("max")
        require("max" in ch and (score is None or number(score)), f"第{i}章分值有误，无评分填 null")
        if score is not None:
            require(filled(ch.get("best")), f"第{i}章缺最高档依据")
            points.append(score)
        frozen = locked[i-1]
        require(isinstance(frozen, dict) and frozen.get("name") == ch["name"]
                and "max" in frozen and frozen["max"] == score, f"第{i}章名称或分值与核定目录不符")
        items = array(ch, "subs", ch["name"])
        titles = array(frozen, "subs", ch["name"])
        require(len(titles) == len(items), f"第{i}章子项数与核定目录不符")
        per = frozen.get("per_item")
        if per is not None:
            require(number(per) and score is not None and math.isclose(per*len(items), score, rel_tol=0, abs_tol=1e-8),
                    f"第{i}章单项分乘子项数与满分不符")
        for j, sub in enumerate(items, 1):
            where = f"{i}.{j}"
            require(isinstance(sub, dict), f"{where} 子项格式错误")
            for key in ("name", "why", "write", "proof"):
                require(filled(sub.get(key)), f"{where} 缺 {key}")
            require(titles[j-1] == sub["name"], f"{where} 子项名称或顺序与核定目录不符")
            ids = array(sub, "req", where)
            require(all(filled(r) and r in req for r in ids), f"{where} 存在空或未知需求编号")
            missing.difference_update(ids)
            n = sub.get("pages")
            require(type(n) is int and n >= 0, f"{where} pages 应为非负整数，共页项可填 0")
            pages += n
            subs.append((where + " " + sub["name"], sub))
    require(math.isclose(math.fsum(points), total, rel_tol=0, abs_tol=1e-8),
            f"章分值合计 {math.fsum(points):g} 与 {total} 不符")
    require(not missing, "无应答位置 " + "、".join(sorted(missing)))
    other = data.get("other_pages", 0)
    cap = data.get("external_limit")
    require(type(other) is int and other >= 0, "other_pages 应为非负整数")
    require(cap is None or (type(cap) is int and cap > 0), "external_limit 应为正整数")
    print(f"{data['package']}｜目录映射 {len(req)} 条，{len(subs)} 节，技术分值合计 {total:g}")
    return pages, other, subs


def ranges(value, size):
    """一基闭区间，先限界再展开。"""
    if value == "":
        return set()
    require(isinstance(value, str), "页段应为字符串，例如 1,3-6")
    selected = set()
    for chunk in value.split(","):
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", chunk.strip())
        require(match, f"页段格式有误 {chunk}")
        a, b = int(match[1]), int(match[2] or match[1])
        require(1 <= a <= b <= size, f"页段越界 {chunk}，实际共 {size} 页")
        selected.update(range(a, b + 1))
    return selected


def compact(pages):
    output = []
    for page in sorted(pages):
        if output and output[-1][1] == page - 1:
            output[-1][1] = page
        else:
            output.append([page, page])
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in output)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class PageView(NamedTuple):
    full: str
    center: str
    text: str


# 保留完整页面。上下参考区只产生待复核提示，不能据此判定硬重复或空白。
def limits(height):
    mm = 72 / 25.4
    if abs(height / mm - 297) <= 3:
        return 35 * mm, 37 * mm
    return height * .08, height * .08


def fallback_page(page):
    area = page.cropbox
    bottom, top = limits(float(area.height))
    mid = []

    def collect(text, cm, tm, *_):
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5] - float(area.bottom)
        if bottom <= y <= float(area.height) - top:
            mid.append(text)

    text = page.extract_text(visitor_text=collect) or ""
    content = page.get_contents()
    raw = content.get_data() if content is not None else b""
    resources = page.get("/Resources")
    refs = resources.get_object().get("/XObject") if resources else None
    images, drawing = [], []
    for args, op in content.operations if content is not None else ():
        if op == b"Do" and refs:
            images.append(digest(refs.get_object()[args[0]].get_data()))
        if op in (b"m", b"l", b"c", b"re", b"cm", b"S", b"f", b"sh", b"INLINE IMAGE"):
            drawing.append((args, op))
    painted = bool(images or re.search(rb"\b(?:Do|BI|S|s|f|F|B|b|sh)\b", raw))
    full = digest(raw + "".join(images).encode())
    center = digest(repr((images, drawing)).encode()) if painted else ""
    return text, PageView(full, center, "".join(mid)), not (text.strip() or painted)


def pdf_pages(path):
    try:
        import pypdfium2 as pdf
    except ImportError:
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ValueError("final 需 pypdfium2 或 pypdf。请改用已含其一的 Python 环境。") from None
        print("使用 pypdf，无法核对像素，纯图需逐页人工确认。")
        for page in PdfReader(str(path)).pages:
            yield fallback_page(page)
        return
    with pdf.PdfDocument(path) as doc:
        for i in range(len(doc)):
            page = doc[i]
            width, height = page.get_size()
            bottom, top = limits(height)
            words = page.get_textpage()
            text = words.get_text_bounded()
            mid = words.get_text_bounded(bottom=bottom, top=height - top)
            words.close()
            bitmap = page.render(scale=560 / max(width, height), grayscale=True)
            pixels = bytes(bitmap.buffer)
            rows = bitmap.height
            a = round(rows * top / height) * bitmap.stride
            b = (rows - round(rows * bottom / height)) * bitmap.stride
            center = pixels[a:b]
            bitmap.close()
            page.close()
            key = digest(center) if min(center, default=255) < 250 else ""
            yield text, PageView(digest(pixels), key, mid), min(pixels, default=255) > 249


# PDF 阅读顺序可能把页脚放在第二行，奇偶页的页码也可能在文字两侧。
_NUM = r"[0-9０-９〇零一二三四五六七八九十百千]+"
_DASH = r"[-－—–―−]+"
_FOLIO = rf"(?:{_DASH}{_NUM}{_DASH}|第{_NUM}页(?:[，,/／]?共{_NUM}页)?|{_NUM}[/／]{_NUM})"


def normalize(text):
    lines = [re.sub(r"\s+", "", s) for s in text.splitlines() if s.strip()]
    for i in range(len(lines)):
        if i < 3 or i >= len(lines) - 3:
            lines[i] = re.sub(rf"^{_FOLIO}|{_FOLIO}$", "", lines[i])
        if i in (0, len(lines) - 1) and re.fullmatch(r"\d+页?", lines[i]):
            lines[i] = ""
    return "".join(lines)


def caution(text, body, middle):
    lines = [re.sub(r"\s+", "", s) for s in text.splitlines() if s.strip()]
    head = "\n".join(lines[:7])
    if (re.search(r"^(?:[本总卷册]?目录(?:[（(]续[）)])?|封面|分隔页|版权页|响应文件封面|.*?文件索引|.*?验收索引)$", head, re.M)
            or len(re.findall(r"[.．·…]{3,}\d+$", "\n".join(lines), re.M)) >= 2
            or re.search(r"编审用[/／]|技术标试编|内部核对表|符合性核对与附件位置", head)
            or ("政府采购计划编号" in head and "响应供应商" in body and "项目名称" in body)):
        return "疑似封面、目录或内部页，待复核"
    if (re.search(r"附件留位|预审留位|空白(?:格式|表格|模板)|未签署表式|仅作格式预览|待据实填列|待填写|仅预留证明", body)
            or len(re.findall(r"[_＿]{3,}", body)) >= 2):
        return "疑似空表或未填材料，待复核"
    if len(middle) < 80:
        return "短页或疑似非实质页，待复核"
    if re.search(r"(.{8,80})\1{2,}", body):
        return "疑似模板或重复填充，待复核"
    return None


def inspect_page(text, visual, blank, seen, shells, location, figure, confirm):
    if blank:
        return "空白"
    body = normalize(text)
    view = visual if isinstance(visual, PageView) else PageView(visual, "", text)
    middle = normalize(view.text)
    keys = [("visual", view.full)]
    if len(body) >= 40 and not figure:
        keys.append(("text", digest(body.encode())))
    for key in keys:
        if key in seen:
            return "重复，已计 " + seen[key]
    # 版心相同可能只是正文相同而边注、签章或图例不同，因此只提示，允许有据确认。
    soft = []
    if view.center:
        soft.append(("center", view.center, digest(middle.encode())))
    if not figure and len(middle) >= 40:
        soft.append(("body", digest(middle.encode())))
    shell = digest(re.sub(r"\d+", "#", middle).encode())
    if not confirm:
        if figure and isinstance(visual, PageView) and not view.center and not middle:
            return "版心无可辨图文，需确认图页边缘的实质内容"
        for key in soft:
            if key in seen:
                return "版心疑似重复，待核边注或图件差异 " + seen[key]
        if not figure:
            if not body:
                return "无可提取正文，需逐页核图"
            problem = caution(text, body, middle)
            if problem:
                return problem
            if shell in shells:
                return "疑似模板或重复填充，待复核"
    if not body and not figure:
        return "无正文，独立图页须核图"
    for key in keys + soft:
        seen.setdefault(key, location)
    shells.add(shell)
    return None


def review_documents(data, paths):
    docs = data.get("documents", {})
    names = [p.name for p in paths]
    require(isinstance(docs, dict) and len(names) == len(set(names)), "分册清单错误或同名文件重复")
    require(set(docs) <= set(names), "清单有未传入的分册")
    seen, shells, valid, sizes, hashes = {}, set(), {}, {}, set()
    for path in paths:
        name = path.name
        with path.open("rb") as stream:
            h = hashlib.sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(block)
        sha = h.hexdigest()
        print(f"{name} sha256={sha}")
        require(sha not in hashes, "同一 PDF 重复传入")
        hashes.add(sha)
        rec = docs.get(name, {})
        require(isinstance(rec, dict), f"{name} 复核清单有误")
        if rec:
            require(rec.get("package") == data["package"], f"{name} 标包不符，禁止跨包合并")
            require(rec.get("sha256") == sha, f"{name} 文件指纹不符，成册稿已更换或串包，须对当前版本重新复核")
        try:
            pages = list(pdf_pages(path))
        except Exception as exc:
            raise ValueError(f"无法读取 {name}，请核对 PDF 或运行环境。{exc}") from exc
        size = sizes[name] = len(pages)
        require(size, f"{name} 没有物理页")
        reviewed = ranges(rec.get("reviewed", ""), size)
        tags = {}
        for key in ("exclude", "figures", "confirm"):
            notes = rec.get(key, {})
            require(isinstance(notes, dict), f"{key} 须为页段与理由的映射")
            for span, reason in notes.items():
                require(filled(reason), f"{name} {span} 缺少复核理由")
                for n in ranges(span, size):
                    if n in tags and key == "confirm" and tags[n][0] == "figures":
                        require(reason.strip() != tags[n][1].strip(), f"{name} 第{n}页须另写图件差异")
                        tags[n] = "confirmed_figure", reason
                    else:
                        require(n not in tags, f"{name} 第{n}页复核标记冲突")
                        tags[n] = key, reason
        skipped, kept = defaultdict(list), set()
        for n, page in enumerate(pages, 1):
            key, note = tags.get(n, ("", ""))
            figure = key in ("figures", "confirmed_figure")
            if key == "exclude":
                reason = "排除 " + note
            elif n not in reviewed and not figure:
                reason = "未判明，暂不计"
            else:
                reason = inspect_page(*page, seen, shells, f"{name}#{n}", figure, key in ("confirm", "confirmed_figure"))
            if reason:
                skipped[reason].append(n)
            else:
                kept.add(n)
        valid[name] = kept
        print(f"{name} 物理 {size}，有效 {len(kept)}，计入页段 {compact(kept) or '无'}")
        for reason, nums in skipped.items():
            print(f"  {compact(nums)}  {reason}")
    return sizes, valid


def evidence_pages(e, sizes, valid):
    """阅读索引和计页使用同一份分册顺序、跨册去重结果和完整页段。"""
    if not isinstance(e, dict) or e.get("status") != "verified" or not filled(e.get("note")):
        return set(), "证据缺失或未核"
    name = e.get("file")
    if not filled(name) or name not in valid:
        return set(), "证据分册未定位"
    refs = ranges(e.get("pages", ""), sizes[name])
    missing = refs - valid[name]
    if not refs or missing:
        return refs, "证据未落到已核有效页 " + name + " " + (compact(missing) or "未填页段")
    return refs, None


def review_evidence(subs, sizes, valid):
    gaps = []
    for label, sub in subs:
        _, problem = evidence_pages(sub.get("evidence"), sizes, valid)
        if problem:
            gaps.append(label + " " + problem)
    for problem in gaps:
        print("待复核", problem)
    print(f"证据记录 {len(subs) - len(gaps)}/{len(subs)}。最高档条件需逐条人工审查，脚本不判分。")
    return not gaps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "sample", "final"))
    parser.add_argument("manifest", type=Path)
    parser.add_argument("pdf", nargs="*", type=Path)
    parser.add_argument("--check-reading", action="store_true", help="终审同时复核同目录的原句与证据索引，不写文件")
    args = parser.parse_args()
    if args.check_reading and args.mode != "final":
        parser.error("仅 final 可联查阅读索引")
    if bool(args.pdf) != (args.mode != "plan"):
        parser.error("plan 只收 JSON，sample 另需样章 PDF，final 另需同包当前版本全部 PDF 分册")
    data = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    require(isinstance(data,dict) and filled(data.get("package")), "必须指定一个标包 package")
    if args.mode == "sample":
        sizes, valid = review_documents(data, args.pdf)
        physical, n = sum(sizes.values()), sum(map(len, valid.values()))
        print(f"{data['package']}｜仅本次样章，物理 {physical} 页，排除或未核 {physical-n} 页，实核有效 {n} 页。")
        print(f"相对整包 {TARGET} 页下限还差 {max(TARGET-n, 0)} 页。仅统计样章，未作整包验收或评分判断。")
        return int(not n)
    require(data.get("scope") != "sample" or args.mode != "final", "清单标明样章，不能用于整本验收")
    pages, other, subs = check_plan(data)
    cap = data.get("external_limit")
    if args.mode == "plan":
        n = physical = pages + other
        print(f"仅为规划，目录 {pages} 页，其他 {other} 页，预计有效 {n} 页。未核成稿。")
        evidence_ok = True
    else:
        sizes, valid = review_documents(data, args.pdf)
        physical, n = sum(sizes.values()), sum(map(len, valid.values()))
        print(f"本包渲染共 {physical} 页，排除或未核 {physical-n} 页，实核有效 {n} 页。")
        evidence_ok = review_evidence(subs, sizes, valid)
    if cap is not None:
        print(f"采购整包上限 {cap} 页优先。" + ("超限，须压缩。" if physical > cap else ""))
        if cap < TARGET:
            print("外部限制与内部下限冲突，递交版遵守采购限制。")
    gap = max(TARGET - n, 0)
    print(f"未达内部下限 {TARGET} 页，还差 {gap} 页。" if gap else f"本次{ '规划' if args.mode == 'plan' else '实核' }页数达到内部下限 {TARGET} 页。")
    if args.check_reading:
        from reading import read_index
        folder = args.manifest.parent.resolve()
        require([p.resolve() for p in args.pdf] == [folder / name for name in data["documents"]],
                "联查请按本版清单顺序传入同目录全部 PDF")
        _, gaps = read_index(folder, data, checked=(sizes, valid))
        for problem in gaps:
            print("阅读索引待复核", problem)
        print("本版原句与证据索引待复核", len(gaps), "处，未写文件。")
        evidence_ok = evidence_ok and not gaps
    return int(bool(gap or not evidence_ok or (cap is not None and physical > cap)))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"复核中止，结果不可用。{exc}", file=sys.stderr)
        sys.exit(2)
