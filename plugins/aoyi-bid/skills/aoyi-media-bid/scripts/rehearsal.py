#!/usr/bin/env python3
"""在当前标包内复算工序、资源、交付数量和费用归属。离线，不接受外部脚本。"""

import argparse
import os
from collections import defaultdict
from decimal import Decimal, DecimalException
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from commercial import indexed, labels, num, text, money
from workbench import same, require, load, write, inside, instant, ERROR


def initial(signal):
    return dict(
        package=signal["package"],
        revision=signal["revision"],
        map_seal=signal["seal"],
        window=dict(start="", end="", basis=""),
        resources=[],
        steps=[],
        exceptions=[],
        streams=[],
        metrics=[],
        media=[],
        needed={
            k: s
            for k, s in signal["requirements"].items()
            if any(k in row["req"] and row["task"] != "proof" for row in signal["tasks"].values())
        },
    )


def amount(v, why, positive=True):
    return num(v, why, 6, positive=positive)


def interval(row, limits=None):
    a, b = instant(row["start"]), instant(row["end"])
    require(a < b, "起止时间颠倒或时长为零")
    if limits:
        require(limits[0] <= a and b <= limits[1], "任务超出本次履约期或登记的测算窗口")
    return a, b


def simulate(data, signal, cost):
    same(data, signal["package"], signal["revision"])
    same(cost, signal["package"], signal["revision"])
    require(
        not signal.get("early") and not signal.get("fragment") and data["map_seal"] == signal["seal"],
        "局部计划或评分映射已更新，应按整包本版复核",
    )
    text(data["window"]["basis"], "履约窗口依据")
    limits = interval(data["window"])
    lines = indexed(cost["quote"], "报价")
    pool = indexed(data["resources"], "人员设备")
    capacity = {}
    for name, r in pool.items():
        require(type(r["capacity"]) is int and r["capacity"] > 0, "资源可用数应为正整数 " + name)
        text(r["basis"], "资源可用依据")
        capacity[name] = r["capacity"]
    steps = indexed(data["steps"], "履约工序")
    windows = {k: interval(v, limits) for k, v in steps.items()}
    events = defaultdict(list)
    covered = set()
    allocations = defaultdict(Decimal)
    for key, s in steps.items():
        for f in ("owner", "action", "handover"):
            text(s[f], key + " " + f)
        a, b = windows[key]
        for pre in labels(s.get("after", []), "前置工序", optional=True):
            require(pre in windows and windows[pre][1] <= a, key + " 前置工序未完成 " + pre)
        req = labels(s["requirements"], "关联需求")
        require(set(req) <= set(signal["requirements"]), key + " 涉及未知需求")
        covered.update(req)
        require(isinstance(s["uses"], dict) and s["uses"], key + " 未核人手或设备")
        for rid, n in s["uses"].items():
            require(rid in pool and type(n) is int and n > 0, key + " 未知资源或数量异常")
            events[rid].extend([(a, n, key), (b, -n, key)])
        # 单一交付分多步时，数量只计在实际产出工序。其他工序只记录其成本归属。
        refs = labels(s["charge_to"], "费用归属")
        require(set(refs) <= set(lines), key + " 未对应报价行")
        for q, quantity in s.get("outputs", {}).items():
            require(q in refs and quantity["unit"] == lines[q]["unit"], key + " 交付单位或费用归属不一致")
            allocations[q] += amount(quantity["qty"], key + "交付数")
    expected = initial(signal)["needed"]
    require(data.get("needed", expected) == expected, "需求清单和取材版次不同")
    for exc in data.get("exceptions", []):
        k = exc["id"]
        require(k in expected and k not in covered, "不适用项应只列一次且不与已排任务相交")
        text(exc["basis"], "非执行性条款定位与理由")
        covered.add(k)
    require(not set(expected) - covered, "履约动作未落位 " + ",".join(sorted(set(expected) - covered)))
    require(
        set(allocations) == set(lines),
        "未计入交付的报价行 " + ",".join(sorted(set(lines) - set(allocations))),
    )
    for q, row in lines.items():
        require(allocations[q] == amount(row["qty"], q + "报价数量"), q + " 工序产出与报价数量不同")
        require(isinstance(row["costs"], list) and row["costs"], q + " 无成本来源")
    peaks = {}
    for rid, changes in events.items():
        used = peak = 0
        active = set()
        for at, delta, key in sorted(changes):
            used += delta
            peak = max(used, peak)
            if delta > 0:
                active.add(key)
            else:
                active.discard(key)
            require(
                used <= capacity[rid],
                f"{rid} 在 {at.isoformat()} 同时需要 {used}，仅有 {capacity[rid]}，见 "
                + ",".join(sorted(active)),
            )
        peaks[rid] = peak
    flows = []
    for key, f in indexed(data.get("streams", []), "客流", optional=True).items():
        text(f["basis"], key + "流量依据")
        require(f["step"] in steps, "未关联场次 " + key)
        a, b = windows[f["step"]]
        available = Decimal(str((b - a).total_seconds())) / 60
        duration = amount(f["minutes"], "观察分钟")
        require(duration <= available, key + " 观察超过场次")
        gate = f["resource"]
        require(gate in steps[f["step"]]["uses"], key + " 未预留服务位")
        stations = steps[f["step"]]["uses"][gate]
        people = [
            amount(f["arrivals"], "时窗内到达人数", False),
            amount(f.get("queue", 0), "期初排队人数", False),
        ]
        require(all(x == int(x) for x in people), key + " 人数须为整数")
        demand = sum(people)
        per = amount(f["per_min"], "单服务位每分钟处理量")
        remaining = max(Decimal(0), demand - int(stations * duration * per))
        require(
            not remaining
            or (text(f.get("change"), key + " 积压处置") and text(f.get("retest"), key + " 复测依据")),
            key + " 有积压，须复测",
        )
        flows.append(dict(id=key, remaining=str(remaining)))
    media = media_check(data.get("media", []), lines, steps)
    metrics = {}
    for name, m in indexed(data.get("metrics", []), "指标", optional=True).items():
        for k in ("unit", "window", "source", "decision", "definition"):
            text(m.get(k), name + k)
        require(m["state"] in ("拟采", "实测", "演算"), name + " 数据性质未标明")
        x, y = m.get("numerator"), m.get("denominator")
        if m["state"] == "拟采":
            require(x is None and y is None, "拟采指标不能预填结果")
            metrics[name] = "拟采，尚无结果"
            continue
        a, b = amount(x, "分子", False), amount(y, "分母", False)
        require(m["unit"] in ("%", "倍"), "比率单位应为 % 或倍")
        if not b:
            metrics[name] = "分母为零，不可计算"
        else:
            if m["unit"] == "%":
                require(a <= b, "占比大于100%，核口径")
            metrics[name] = (
                m["state"] + " " + str(money(a / b * (100 if m["unit"] == "%" else 1))) + m["unit"]
            )
    return dict(
        steps=len(steps), resources=peaks, lines=len(lines), flows=flows, media=media, metrics=metrics
    )


def media_check(records, lines, steps):
    totals = defaultdict(Decimal)
    output = {}
    for key, m in indexed(records, "媒介排期", optional=True).items():
        for k in ("channel", "audience", "phase", "frequency", "basis", "receipt"):
            text(m[k], key + " " + k)
        q = m["line"]
        require(m["step"] in steps and q in steps[m["step"]]["charge_to"], key + " 排期与报价不匹配")
        spend = num(m["net"], "媒介未税成本")
        totals[q] += spend
        values = dict(net=str(spend))
        view = m.get("impressions")
        reach = m.get("reach")
        require(view is not None or reach is None, key + " 缺同口径展示量")
        if view is not None:
            n = amount(view, "展示量")
            values["cpm"] = str(money(spend * 1000 / n))
            if reach is not None:
                unique = amount(reach, "同平台同窗去重触达")
                require(unique <= n, "触达量超过展示量")
                values["mean_frequency"] = str(money(n / unique))
        output[key] = values
    for q, total in totals.items():
        budget = sum(
            money(amount(c["qty"], "成本数量") * amount(c["unit_net"], "成本单价", False))
            for c in lines[q]["costs"]
        )
        require(total <= budget, q + " 媒介成本超过本行全部已登记成本")
    return output


def main():
    from propagation import open_map

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("init", "check"))
    p.add_argument("folder", type=Path)
    a = p.parse_args()
    base = a.folder.resolve()
    signal = open_map(inside(base, "signal.json"),check_local=True)
    name = "rehearsal.json"
    if a.mode == "init":
        write(inside(base, name, False), initial(signal))
        print("已列本版需求，按真实工序填写。")
        return
    result = simulate(load(inside(base, name)), signal, load(inside(base, "commercial.json")))
    print(
        "内部履约推演", result["steps"], "道工序", result["lines"], "行产出。峰值用量", result["resources"]
    )
    print("时窗末积压估算", result["flows"], "分渠道测算", result["media"], "指标", result["metrics"])
    print("仅核登记约束，仍须核档期、现场条件、客流假设与完整费用。")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except ERROR + (DecimalException,) as exc:
        sys.exit("履约推演待核。" + str(exc))
