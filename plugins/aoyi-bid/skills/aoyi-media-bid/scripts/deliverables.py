"""从节级派工回查成稿和作品。只检查实物结构与页位，不代替内容、版权或审美判断。"""
import argparse
import hashlib
import re
from pathlib import Path

from pages import compact
from workbench import ERROR, digest, filled, inside, load, require, same

LABELS = dict(script="视频脚本表", shots="分镜头表", staff="岗位分工表", idea="入选创意",
              board="分镜画面", grid="九宫格", art="创意实图", demo="界面样稿", schedule="项目排期")
CATEGORIES = {
    "art": {"主视觉", "海报", "包装", "品牌", "文创", "视觉样稿", "新媒体", "媒介", "导视", "展陈", "舞美"},
    "board": {"分镜"}, "demo": {"交互界面", "视觉样稿"}, "schedule": {"排期"},
}
HEADERS = {
    "script": ("时段|时间|时码|秒|时长", "画面|动作|场景", "声音|音效|音频|旁白|同期声|对白|解说"),
    "shots": ("镜号|镜头号|镜次|序号", "时码|时段|时间|时长|秒", "景别|运镜|机位|镜头", "画面|动作"),
    "staff": ("岗位|人员|角色|工种|姓名", "职责|分工|任务|负责|工作内容"),
    "schedule": ("阶段|任务|事项|工作|节点|活动|内容", "日期|时间|工期|进度|起止|时段|时点|节点|周次"),
}


def assign(task, text, choices, sub):
    """覆盖范围来自局部任务。交付提示和原件要求在派写前一次定下。"""
    task.pop("outputs", None)
    if task["task"] == "proof":
        return
    keys = list(task.get("tables", {})) + [key for key in choices if key in CATEGORIES]
    if ("board" in choices and not re.search(r"(?:禁用|不使用|不采用|无需|无须|不用|不需(?:要)?|不含|不交|不要|不要求|不做|不|不得|禁止)(?:另行|另附|提供|制作|提交|出具|附加|交付){0,2}九宫格", text)):
        keys.append("grid")
    if (task.get("mode") != "execute" and not task.get("footage_scope")
            and re.search(r"主创意|创意(?:构思|策略|方案|主张|阐述|概念|提案|方向)|核心创意|创意大概念", text)
            and not re.search(r"(?:无需|不用|不含|不交|不要求)(?:另行|提供|提交)?(?:主|核心)?创意", text)):
        keys.append("idea")
    # 采购原表、另行提交、文字限制、共享要求等，显式核定。不用一键豁免。
    extra = sub.get("also_show", [])
    require(isinstance(extra, list) and all(k in LABELS for k in extra), "未知入稿类型")
    require(not extra or filled(sub.get("basis")), "追加成品须写本节依据")
    for k in extra:
        require(k not in CATEGORIES and k != "grid" or k == "grid" and "board" in choices,
                "作品请用 visuals 按原文派工，九宫格须有分镜画面")
        keys.append(k)
    if keys:
        task["outputs"] = {k: LABELS[k] for k in keys}


def blanks(task):
    out = {}
    for kind in task.get("outputs", {}):
        row = {"word": "", "anchor": "", "page": None}
        if kind in HEADERS or kind == "grid":
            row["table"] = None
        if kind in CATEGORIES:
            row["item"] = ""
            row["picture"] = None
        out[kind] = row
    return out


def _pictures(doc, element):
    pics = []
    for node in element.xpath(".//a:blip"):
        from docx.oxml.ns import qn
        rid = node.get(qn("r:embed"))
        if not rid or rid not in doc.part.related_parts:
            continue
        part = doc.part.related_parts[rid]
        if not part.content_type.startswith("image/") or not part.blob:
            continue
        crop = node.getparent().find(qn("a:srcRect"))
        rect = tuple(int(crop.get(k, "0")) for k in "ltrb") if crop is not None else (0,)*4
        pics.append((hashlib.sha256(part.blob).hexdigest(), rect))
    return pics


def _word(path):
    try:
        from docx import Document
        doc = Document(path)
        tables = []
        for t in doc.tables:
            rows = []
            for tr in t._tbl.tr_lst:
                row = []
                for cell in tr.tc_lst:
                    words = compact("".join(cell.xpath(".//w:t/text()")))
                    row.append((words, _pictures(doc, cell)))
                rows.append(row)
            tables.append(rows)
        return compact("".join(doc._element.body.xpath(".//w:t/text()"))), tables, _pictures(doc, doc._element.body)
    except ImportError as exc:
        raise ValueError("核对入稿对象需要 python-docx") from exc
    except Exception as exc:
        raise ValueError("请核对 Word 结构和图片关系 "+path.name) from exc


def _number(row, key, size):
    n = row.get(key)
    require(type(n) is int and 1 <= n <= size, key+" 序号超界或未填")
    return n-1


def _table(kind, rows, anchor):
    if kind == "grid":
        require(len(rows) == 3 and all(len(r) == 3 for r in rows), "九宫格须为三行三列")
        cells = [c for row in rows for c in row]
        require(any(anchor in label for label, _ in cells), "定位词须取自九宫格镜号与时码")
        require(all(len(pics) == 1 for _, pics in cells), "九宫格每格须有嵌入画面")
        require(len({pics[0] for _, pics in cells}) == 9, "九宫格有重复画面")
        times = []
        for label, _ in cells:
            match = re.search(r"^(.+?)(\d{2}):([0-5]\d(?:\.\d+)?)$", label)
            require(match is not None, "镜号或时码缺失")
            times.append(int(match[2])*60 + float(match[3]))
        require(all(a < b for a,b in zip(times,times[1:])), "九宫格时码须递增")
    else:
        require(len(rows) >= 2, "仅有表头或空表")
        head = "|".join(cell[0] for cell in rows[0])
        require(all(re.search(p, head) for p in HEADERS[kind]), "表头与派工不符")
        require(any(sum(1 for text, _ in r if text and text not in ("待填","待定","—","-")) >= 2
                    for r in rows[1:]), "缺实际数据行")
        require(any(anchor in "".join(c[0] for c in row) for row in rows[1:]), "定位词须取自指定表的数据行")


def _work(kind, row, portfolio, folder):
    code = row.get("item")
    items = [it for it in portfolio.get("required", []) if it.get("id") == code]
    require(filled(code) and len(items) == 1 and items[0]["kind"] in CATEGORIES[kind], "作品编号或类型不符")
    works = [w for w in portfolio.get("works", []) if w.get("item") == code]
    require(bool(works) and len(works) == items[0].get("count"), "无作品或数量不符")
    hashes = set()
    for work in works:
        require(work.get("status") == "通过" and filled(work.get("review")), "作品尚未逐件复核")
        path = inside(folder, work["file"])
        if kind == "schedule":
            from portfolio import bind_schedule
            bind_schedule(work, folder, {})
        elif kind == "board":
            from portfolio import film_plan
            require(items[0].get("film") == "board", "分镜需登记镜头时码")
            film_plan(items[0], work, path)
        if kind != "schedule":
            from portfolio import filetype
            for name in [work["file"], *work.get("images", []), *([work["word_preview"]] if "word_preview" in work else [])]:
                if Path(name).suffix.lower() in {".jpg",".jpeg",".png",".webp"}:
                    image = inside(folder, name)
                    filetype(image)
                    hashes.add(digest(image))
    return hashes


def check(folder, plan, trace, manuscript, portfolio, *, pages=None, valid=None):
    """初审核 Word 与作品，终审另核登记的 PDF 位置。返回所有缺项供一次退改。"""
    require(plan.get("output_rules") == 1, "旧派工未登记图表与创意，请按新版本重建派工、追溯后再验收")
    for data in (trace, manuscript, portfolio):
        same(data, plan["package"], plan["revision"])
    require(trace.get("map_seal") == plan["seal"], "追溯与派工版本不符")
    require(set(trace["sections"]) == set(plan["tasks"]), "追溯小节与派工不符")
    docs = {**manuscript.get("supporting", {}), **manuscript.get("documents", {})}
    words, errors = {}, []
    for pos, task in plan["tasks"].items():
        section = trace["sections"][pos]
        for kind, label in task.get("outputs", {}).items():
            try:
                rec = section.get("outputs", {}).get(kind)
                require(isinstance(rec, dict), "未交付")
                name = rec.get("word")
                require(filled(name) and name.lower().endswith(".docx") and name in docs, "缺登记的同版 Word")
                if name not in words:
                    src = inside(folder, name)
                    require(digest(src) == docs[name].get("sha256"), "Word 已换版")
                    words[name] = _word(src)
                body, tables, pics = words[name]
                anchor = compact(rec.get("anchor") or "")
                require(len(anchor) >= (12 if kind == "idea" else 6) and anchor in body, "Word 缺具体成稿原句")
                if kind in CATEGORIES:
                    hashes = _work(kind, rec, portfolio, folder)
                if kind == "grid" or kind in HEADERS and not (kind == "schedule" and rec.get("picture")):
                    _table(kind, tables[_number(rec, "table", len(tables))], anchor)
                elif kind in CATEGORIES:
                    pic = pics[_number(rec, "picture", len(pics))]
                    if kind != "schedule":
                        require(pic[0] in hashes, "Word 插图与登记画面不符")
                if pages is not None:
                    file = section["file"]
                    content = pages(file)
                    page = _number(rec, "page", len(content))
                    require(page+1 in valid[file] and anchor in content[page], "成稿定位词不在所报 PDF 有效页")
            except ERROR as exc:
                errors.append(f"{pos} {label} {exc}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    root = args.folder.resolve()
    from propagation import open_map
    issues = check(root, open_map(inside(root,"signal.json")), load(inside(root,"trace.json")),
                   load(inside(root,"manuscript.json")), load(inside(root,"portfolio.json")))
    for gap in issues:
        print("退回补实物", gap)
    if not issues:
        print("本版派工的 Word 对象及作品记录已关联。须另核画面内容、授权和终稿页位。")
    return int(bool(issues))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ERROR as exc:
        raise SystemExit(str(exc))
