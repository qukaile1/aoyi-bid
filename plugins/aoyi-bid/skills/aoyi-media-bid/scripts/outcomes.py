#!/usr/bin/env python3
"""按本地批次复核真实投标结果，统计已核样本。不联网，不写回企业库。"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
import re
import sys

import workbench as wb

KNOWN = ("中标", "未中标")
STATES = KNOWN + ("未投", "待核", "未公示", "项目终止")
SCORES = {"technical": "技术", "business": "商务", "price": "价格"}
METRICS = {"hours": "编标工时", "expense": "编标费元", "profit": "履约利润元"}
FIELDS = (*METRICS, "bid", "award", *SCORES)


def template(package, revision):
    return dict(package=package, revision=revision, result="待核", basis="", project_type="",
                methods=[], amount_basis="", score_origin="", maxima={k: None for k in SCORES},
                sources={k: "" for k in FIELDS}, losses=[], hypothesis="", next="",
                **{k: None for k in FIELDS})


def amount(value, name, signed=False):
    wb.require(type(value) in (int, float) and
               re.fullmatch(r"-?[0-9]{1,15}(?:\.[0-9]{1,6})?", str(value)), name+" 需有限数字")
    v = Decimal(str(value))
    wb.require(signed or v >= 0, name+" 不得为负")
    return v


def actual(note):
    wb.require(wb.filled(note) and not re.search(
        r"模拟|假设|预测|估算|预估|试算|内部评审|panel\.json|待核|待补|待定|未核|^(?:无|todo|tbd)$", note, re.I), "缺已核实的真实依据")


def review(item):
    state = item["result"]
    wb.require(state in STATES, "结果分类未知")
    if state != "待核":
        actual(item["basis"])
    methods = item.get("methods", [])
    wb.require(isinstance(methods, list) and all(map(wb.filled, methods)), "方法应为文字数组")
    for field in ("project_type", "hypothesis", "next"):
        wb.require(isinstance(item.get(field, ""), str), field+" 需文字")
    scores, values = [], {}
    for key in FIELDS:
        if item.get(key) is None:
            continue
        actual(item["sources"][key])
        v = values[key] = amount(item[key], key, key=="profit")
        if key in SCORES:
            wb.require(state in KNOWN and item.get("score_origin") == "正式反馈", "仅录已核正式得分")
            maximum = amount(item["maxima"][key], key+" 满分")
            wb.require(0 <= v <= maximum and maximum > 0, "得分越界 "+key)
            scores.append(f"{SCORES[key]} {v}/{maximum}")
        elif key in ("bid", "award", "profit"):
            wb.require(wb.filled(item.get("amount_basis")), "缺金额口径")
            wb.require(key != "profit" or state == "中标", "仅中标包能记录实际履约利润")
            wb.require(key != "award" or state in KNOWN, "结果无定论时不填中标金额")
            wb.require(key != "bid" or state != "未投", "未投不能填实际报价")
    losses = item.get("losses", [])
    wb.require(isinstance(losses, list), "失分记录须为数组")
    seen = set()
    for loss in losses:
        wb.require(state in KNOWN and item.get("score_origin") == "正式反馈", "失分须有正式依据")
        actual(loss["basis"])
        name = loss["item"]
        wb.require(wb.filled(name) and name.strip() not in seen, "失分项缺失或重复")
        seen.add(name.strip())
        value = amount(loss["score"], name)
        maximum = amount(loss["max"], name+" 满分")
        wb.require(value < maximum, "失分项需低于满分")
        scores.append(f"{name} 实得 {value}/{maximum}")
    return state, values, scores, seen


def resolved(root, row):
    work, number = wb.revision(wb.inside(root, row["package"], False))
    wb.context(work, row, number)
    return work, number


def init(path, key, number):
    wb.require(path.name == "outcome.json" and number > 0, "须使用本版 outcome.json 和正整数版次")
    root = path.absolute().parents[2].resolve()
    rows = wb.validate(wb.load(wb.inside(root, "batch.json")))
    row = next((r for r in rows if r["package"] == key), None)
    wb.require(row is not None, "批次中无该包")
    work, n = resolved(root, row)
    wb.require(work == path.parent.resolve() and n == number, "请核对当前标包目录及版次")
    wb.write(path, template(key, number))
    print("已建立待核记录。仅填已获准的真实结果，不复制模拟评审分。")


def report(root, package=None):
    rows = wb.validate(wb.load(wb.inside(root, "batch.json")))
    selected = [r for r in rows if package is None or r["package"] == package]
    wb.require(selected, "批次中无该包")
    states, losses = Counter(), Counter()
    groups, metrics = defaultdict(Counter), defaultdict(list)
    for row in selected:
        key = row["package"]
        try:
            work, n = resolved(root, row)
            path = wb.inside(work, "outcome.json", False)
            if not path.exists():
                states["未登记"] += 1
                print(key, "未登记")
                continue
            item = wb.load(path)
            wb.same(item, key, n)
            state, values, scores, seen = review(item)
            sector = str(row.get("sector") or "行业待分")
            kind = item.get("project_type") or "类型待分"
            methods = list(dict.fromkeys(m.strip() for m in item.get("methods", [])))
            print(key, sector, kind, state, " / ".join(methods), "，".join(scores))
            print("内部假设", item.get("hypothesis") or "暂无", "下次验证", item.get("next") or "未形成结论")
            states[state] += 1
            losses.update(seen)
            if state in KNOWN:
                groups[sector, kind][state] += 1
            for name in METRICS:
                if name in values:
                    metrics[name].append(values[name])
        except wb.ERROR as exc:
            print(key, "异常记录已排除", exc)
            states["异常"] += 1
    print("，".join(f"{s} {states[s]}" for s in (*STATES, "未登记", "异常")))
    known = sum(states[s] for s in KNOWN)
    fraction = f"{states['中标']}/{known}" if known else "暂无已核样本"
    print("已核中标数 / 有结论的投标数", fraction, "其余不进分母", len(selected)-known)
    for (sector, kind), group in sorted(groups.items()):
        print(sector, kind, "已核中标数 / 有结论的投标数", f"{group['中标']}/{sum(group.values())}")
    for name, label in METRICS.items():
        entries = metrics[name]
        print(label, f"合计 {sum(entries)}，已填 {len(entries)} 包" if entries else "暂无实录")
    for name, count in sorted(losses.items()):
        if count > 1:
            print("重复失分", name, count, "包，复读原始反馈后决定是否调整做法")
    print("仅统计已登记证据的历史样本。缺值不作零分，不能预测胜率或推断因果。")
    return int(bool(states["异常"]))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    cmd = p.add_subparsers(dest="cmd", required=True)
    new = cmd.add_parser("init")
    new.add_argument("path", type=Path)
    new.add_argument("--package", required=True)
    new.add_argument("--revision", type=int, required=True)
    read = cmd.add_parser("report")
    read.add_argument("root", type=Path)
    read.add_argument("package", nargs="?")
    a = p.parse_args(argv)
    if a.cmd == "init":
        init(a.path, a.package, a.revision)
        return 0
    return report(a.root.resolve(), a.package)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except wb.ERROR as exc:
        sys.exit("复盘受阻。"+str(exc))
