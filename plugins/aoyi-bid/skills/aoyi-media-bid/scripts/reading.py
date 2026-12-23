#!/usr/bin/env python3
"""在同版 PDF 中定位行动与验收原句，生成私有评审阅读索引，不写入投标正文。"""

import argparse, os, sys
from pathlib import Path
from urllib.parse import quote

sys.dont_write_bytecode = True
from propagation import open_map, verify_plan
from pages import compact, extract_pdf, locate
from workbench import require, same, load, inside, ERROR
from review_bid import review_documents, evidence_pages


def pages(path, expected=None):
    rows, _ = extract_pdf(path, expected)
    return [compact(text) for text in rows]


def page_link(file, page, end=None):
    url = quote(file, safe="/")
    span = f"{page}-{end}" if end and end != page else str(page)
    return f"[{file} 第{span}页](./{url}#page={page})"


def read_index(folder, volume, checked=None):
    return make(folder, open_map(inside(folder, "signal.json")),
                load(inside(folder, "trace.json")), volume, checked=checked)


def make(folder, plan, trace, volume, *, checked=None):
    for x in (trace, volume):
        same(x, plan["package"], plan["revision"])
    require(volume.get("scope") != "sample", "样章不能作为整包阅读依据")
    require(
        not (trace["sample"] or plan.get("fragment") or plan["early"])
        and trace["map_seal"] == plan["seal"],
        "请使用同版整包记录",
    )
    verify_plan(plan, volume)
    require(set(trace["sections"]) == set(plan["tasks"]), "目录、版次或节号不一致")
    docs = volume["documents"]
    paths = {}
    for name, rec in docs.items():
        require(Path(name).name == name and name.lower().endswith(".pdf"), "分册缺失或不符")
        require(rec.get("package") == plan["package"] and rec.get("sha256"), "成册稿已更换或串包")
        paths[name] = inside(folder, name)
    sizes, valid = checked if checked is not None else review_documents(volume, list(paths.values()))
    cache = {}

    def content(name):
        if name not in cache:
            require(name in paths, "分册缺失或不符")
            cache[name] = pages(paths[name], docs[name]["sha256"])
            require(len(cache[name]) == sizes[name], "物理页数不一致，须复核 " + name)
        return cache[name]

    out = [
        "# " + plan["package"] + " · 内部阅读索引",
        "",
        "以下链接指向本版 PDF 物理页，印刷页码与书签另核。",
        "",
    ]
    gaps = []
    for pos, t in plan["tasks"].items():
        i, j = [int(v) - 1 for v in pos.split(".")]
        if j == 0:
            out.extend(["## " + t["chapter"], ""])
        item = trace["sections"][pos]
        require(item["heading"] == t["heading"], "子项标题变化 " + pos)
        out.extend(["### " + pos + " " + t["heading"], "", t["source"], ""])
        file = item["file"]
        for key, label in [("quote", "动作"), ("evidence", "验收")]:
            require(len(compact(item[key])) >= 6, "摘录须能唯一定位")
            matches = locate(content(file), item[key])
            marker = "待复核 "
            if len(matches) != 1:
                gaps.append(pos + " " + label + "匹配 " + str(len(matches)) + " 处，须重选原句或核跨页")
            else:
                first, last = matches[0]
                missing = [str(n) for n in range(first, last + 1) if n not in valid[file]]
                if missing:
                    gaps.append(pos + " " + label + "原句未完整落到已核有效页 " + file
                                + " 第" + "、".join(missing) + "页")
                else:
                    marker = ""
            links = "、".join(page_link(file, a, b) for a, b in matches[:4])
            out.extend([label + "　" + marker + links + "　" + item[key], ""])
        proof = volume["chapters"][i]["subs"][j].get("evidence")
        nums, problem = evidence_pages(proof, sizes, valid)
        if problem:
            gaps.append(pos + " 缺已核主证据页" + ("，" + problem if nums else ""))
        else:
            out.extend(["主证据　" + page_link(proof["file"], min(nums)) + "　物理页段 " + proof["pages"], ""])
    if "capabilities" in plan:
        from capabilities import answers, locked
        answer_gaps, differences, located = answers(folder,plan,locked(folder,plan),content,valid)
        gaps.extend(answer_gaps)
        out.extend(["## 原件逐条定位", "", f"已定位 {located}/{len(plan['requirements'])} 条。此数含明确偏离，不能当作满足数。", ""])
        if differences:
            out.extend(["明确偏离　"+"、".join(differences)+"。逐条核对是否允许及处置决定。", ""])
            gaps.append("存在明确偏离，不能自动放行 "+"、".join(differences))
    if plan.get("output_rules") == 1 and any(t.get("outputs") for t in plan["tasks"].values()):
        from deliverables import check as check_outputs
        issues = check_outputs(folder, plan, trace, load(inside(folder, "manuscript.json")),
                               load(inside(folder, "portfolio.json")), pages=content, valid=valid)
        gaps.extend(issues)
        if not issues:
            out.extend(["## 成稿实物索引", ""])
            for pos, t in plan["tasks"].items():
                section = trace["sections"][pos]
                for key, label in t.get("outputs", {}).items():
                    obj = section["outputs"][key]
                    out.append(pos+" "+label+"　"+page_link(section["file"],obj["page"]))
            out.append("")
    out.extend(
        ["## 另核事项", ""]
        + (["- " + g for g in gaps] or ["原句均有唯一页位，仍须逐节试跳目录、标题和图件。"])
    )
    return "\n".join(out) + "\n", gaps


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    base = a.folder.resolve()
    require(a.out.resolve().parent == base, "请将索引放在同一版次根目录")
    require(a.out.suffix.lower() == ".md" and not a.out.exists(), "请使用新的内部 Markdown 文件名")
    result, gaps = read_index(base, load(inside(base, "volume.json")))
    with a.out.open("x", encoding="utf-8") as f:
        f.write(result)
    print("已生成内部阅读索引，待复核", len(gaps), "处。整包页数与限额仍须用 review_bid.py final 核验。")
    return int(bool(gaps))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except ERROR + (ImportError, RuntimeError) as exc:
        sys.exit("阅读索引未完成。" + str(exc))
