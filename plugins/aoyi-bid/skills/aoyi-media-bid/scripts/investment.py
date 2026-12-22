#!/usr/bin/env python3
"""按授权批次给出内部编标投入建议。只建空记录或只读检查，不决定报价、参投或递交。"""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import sys

import workbench as wb

LEVELS = {
    "S": "重点投入。深查往届变化，原创方向比稿，按交付做视觉系列、模型或样片，另排专项复审。",
    "A": "优势投入。围绕优势评分项做专属策略与关键样品，其余按包重写并逐项复核。",
    "B": "常规投入。复用已核工序与工具，集中处理本包差异、必交样品和高失分项。",
}
GATES = {
    "documents": "正式文件与更正",
    "qualification": "资格与符合性",
    "time": "截止节点与样品工期",
    "capacity": "履约资源与档期",
    "cost": "成本和预算可行性",
}
PROFILE = {
    "creative": ("核心", "局部", "固定"),
    "fit": ("强", "一般"),
    "extra": ("可增投", "限常规"),
}
FOLLOW = {
    "documents": "取原件和变更记录", "qualification": "核对本包准入条件和有效证明",
    "time": "复核送样、答疑及递交最早节点", "capacity": "查冲突和可用替补",
    "cost": "交商务核对含量、税费及工期成本",
}


def template(key, version):
    return dict(package=key, revision=version,
                gates={k: dict(status="待核", basis="") for k in GATES},
                profile={k: dict(value="", basis="") for k in PROFILE},
                due="", due_basis="", conflict_basis="", history=[], research_gap="",
                confirmed="", confirmation_basis="")


def evidence(value):
    return wb.filled(value) and not re.search(
        r"待核|待补|暂缺|未核|未确认|^(-|无|不详|待定|todo|tbd|通过|未知)$", value.strip(), re.I)


def confirmed(item):
    level = item.get("confirmed")
    if not level:
        return None
    basis = item.get("confirmation_basis")
    wb.require(level in LEVELS and evidence(basis) and not re.search(
        r"脚本建议|自动推荐|模拟|估计|预测|假设|事后推断", basis),
        "未找到投入等级的确认记录")
    return level


def research(item):
    rows = item.get("history", [])
    wb.require(isinstance(rows, list), "历年对照须为数组")
    seen = set()
    notes = []
    for row in rows:
        wb.require(all(evidence(row.get(k)) for k in ("key", "source", "fact", "difference", "action")),
                   "往届对照缺项目标识、可核来源、事实、差异或动作")
        key = row["key"].strip()
        wb.require(key not in seen, "同一往届标包请合并来源 "+key)
        seen.add(key)
        notes.append(f"参考 {key}｜{row['source']}｜{row['fact']}｜差异 {row['difference']}｜本包 {row['action']}")
    if not rows:
        notes.append(item.get("research_gap") or "暂无可比往届记录，只依据本包原件研判。")
    return notes


def overlaps(rows):
    owners = {}
    affected = set()
    for row in rows:
        key = row["package"]
        for slot in row.get("reservations", []):
            who = slot["resource"].strip().casefold()
            start, end = wb.instant(slot["start"]), wb.instant(slot["end"])
            for other, left, right in owners.get(who, []):
                if other != key and max(left,start) < min(right,end):
                    affected.update((key,other))
            owners.setdefault(who,[]).append((key,start,end))
    return affected


def assess(item, due=None, now=None, conflict=False):
    """只用已核的本包资源与评分条件分配额外投入，未知与已否定分开。"""
    stop, pending = [], []
    for key, title in GATES.items():
        check = item["gates"][key]
        status = check["status"]
        wb.require(status in ("待核", "满足", "不满足"), "门槛状态不明 "+title)
        if status == "待核" or not evidence(check.get("basis")):
            pending.append(title+"，"+FOLLOW[key])
        elif status == "不满足":
            stop.append(title+"，"+check["basis"])
    if conflict and not evidence(item.get("conflict_basis")):
        pending.append("档期重叠，核实同名资源、替补或调度记录")
    if item.get("due"):
        wb.require(evidence(item.get("due_basis")), "更正时间缺正式依据")
        due = item["due"]
    if not due:
        pending.append("核定当前有效截止时间")
    elif wb.instant(due) <= (now or datetime.now(timezone.utc)):
        stop.append("登记节点已到，核对最新更正及是否已递交")
    if stop or pending:
        return (None, "暂缓" if stop else "待核", stop+pending)
    profile = {}
    for name, choices in PROFILE.items():
        field = item["profile"][name]
        if not field.get("value") or not evidence(field.get("basis")):
            pending.append("补充 "+name+" 判断及依据")
            continue
        wb.require(field["value"] in choices, name+" 取值不符")
        profile[name] = field["value"]
    if pending:
        return None, "待核", pending
    if profile["extra"] == "限常规" or profile["creative"] == "固定":
        level = "B"
    elif profile["creative"] == "核心" and profile["fit"] == "强":
        level = "S"
    elif profile["fit"] == "强" or profile["creative"] == "核心":
        level = "A"
    else:
        level = "B"
    reason = [f"{k} {v}（{item['profile'][k]['basis']}）" for k,v in profile.items()]
    return level, "建议", reason


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "report"))
    parser.add_argument("root", type=Path)
    parser.add_argument("package", nargs="?")
    arg = parser.parse_args(argv)
    root = arg.root.resolve()
    rows = wb.validate(wb.load(wb.inside(root,"batch.json")))
    selected = [r for r in rows if not arg.package or r["package"] == arg.package]
    wb.require(selected,"批次中无该包")
    affected = overlaps(rows) if arg.action == "report" else set()
    if arg.action == "report":
        for warning in wb.conflicts(rows):
            print(warning, "复核 capacity 所列替补安排。")
    bad = False
    for row in selected:
        key = row["package"]
        try:
            folder, version = wb.revision(wb.inside(root,key,False))
            wb.require(folder.resolve()==folder.absolute(),"版次目录含链接")
            wb.context(folder,row,version)
            path = wb.inside(folder,"investment.json",False)
            if arg.action == "init":
                if path.exists():
                    wb.same(wb.load(path),key,version)
                    print(key,"已保留原研判记录")
                else:
                    wb.write(path,template(key,version))
                    print(key,"已建立本版待核记录")
                continue
            item = wb.load(path)
            wb.same(item,key,version)
            print(key,folder.name,row["project"],row["lot"])
            level,state,why = assess(item,row.get("due"),conflict=key in affected)
            print(state,level or "不分级","、".join(why))
            if level:
                print(LEVELS[level])
            for note in research(item):
                print(note)
            choice = confirmed(item)
            if choice:
                print("已记决定",choice, "重新核对条件与决定" if choice!=level else "与建议一致")
            else:
                print("投入未确认，交负责人判断。")
        except wb.ERROR as exc:
            print(key,"投入记录待核",exc)
            bad=True
    return int(bad)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except wb.ERROR as exc:
        sys.exit("研判未完成。"+str(exc))
