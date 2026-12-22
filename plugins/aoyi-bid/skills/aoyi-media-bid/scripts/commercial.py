#!/usr/bin/env python3
"""单包商务复核。读取已获准的本地清单，不查询 IMA，不定价，不改动报价表。"""
import argparse
from datetime import date
from decimal import Decimal, DecimalException, ROUND_HALF_UP, localcontext
import hashlib
import json
from pathlib import Path
import re
import sys


def template(package="", revision=1):
    return dict(
        package=package, revision=revision, bidder="", as_of="", basis="",
        cap=None, cap_basis="", declared_gross=None, evidence_scope="",
        proofs={"P1": dict(file="", sha256="", location="", holder="", kind="",
                           valid_from=None, valid_until=None, review="")},
        qualifications=[dict(basis="", kind="", proof="P1")],
        requirements=[dict(id="L1", source="", unit="", qty=None, unit_cap=None)],
        quote=[dict(id="L1", unit="", qty=None, unit_gross=None, rate=None,
                    line_gross=None, costs=[dict(name="", qty=None, unit_net=None, proof="")])],
        cases=[dict(id="C1", contract="", tags=[], dates={}, amount=None, proofs=[])],
        case_rules=[dict(basis="", tags=[], event="", start=None, end=None,
                         minimum=None, kinds=["合同"], count=1, selected=[])],
        score=dict(mode="", basis=""))


def require(value, reason):
    if not value:
        raise ValueError(reason)


def text(value, label):
    require(isinstance(value, str) and value.strip().lower() not in
            {"", "无", "-", "待核", "待定", "待补", "不详", "未核实", "todo", "tbd"}, label+"缺失")
    return value.strip()


def rows(value, label, optional=False):
    require(isinstance(value, list) and (value or optional), label+"需逐条填写")
    return value


def labels(value, label, optional=False):
    values = [text(x, label) for x in rows(value, label, optional)]
    require(len(set(values)) == len(values), label+"有重复")
    return values


def indexed(value, label, optional=False):
    result = {}
    for row in rows(value, label, optional):
        key = text(row["id"], label+"编号")
        require(key not in result, label+"重复 "+key)
        result[key] = row
    return result


def day(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value), "日期需为 YYYY-MM-DD")
    return date.fromisoformat(value)


def num(value, label, places=2, positive=False):
    require(re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,"+str(places)+r"})?", str(value)),
            f"{label}需非负数字，最多 {places} 位小数")
    x = Decimal(str(value))
    require(not positive or x > 0, label+"须为正")
    return x


def money(x):
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def unique(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, "重复字段 "+k)
        result[k] = v
    return result


def file_hash(root, name):
    relative = Path(text(name, "原件文件名"))
    require(not relative.is_absolute() and ".." not in relative.parts, "原件路径须在本包目录内")
    path = (root/relative).resolve()
    require(root in path.parents and path.is_file() and path.stat().st_size > 0, "缺原件、空文件或越界")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def evidence(data, folder):
    bidder = text(data["bidder"], "投标主体")
    cutoff = day(data["as_of"])
    proofs = data["proofs"]
    require(isinstance(proofs, dict), "proofs 应为原件编号到证明记录的映射")
    cache = {}

    def proof(key, own=True):
        key = text(key, "证明编号")
        require(key in proofs, "缺证明 "+key)
        item = proofs[key]
        if key not in cache:
            for field in ("location", "review", "holder", "kind"):
                text(item[field], key+" 的 "+field)
            for field, compare in (("valid_from", lambda x: x <= cutoff),
                                   ("valid_until", lambda x: x >= cutoff)):
                if item[field] is not None:
                    require(compare(day(item[field])), key+" 未生效或已过期")
            actual = file_hash(folder, item["file"])
            require(item["sha256"] == actual, key+" 原件变更或未核对摘要")
            cache[key] = item
        require(not own or item["holder"].strip() == bidder, key+" 主体不匹配")
        return item

    return proof


def screen(data, proof, check):
    cases = indexed(data["cases"], "案例", optional=True)
    cutoff = day(data["as_of"])
    for n, rule in enumerate(rows(data["case_rules"], "业绩规则", optional=True), 1):
        basis = text(rule["basis"], "业绩条款")
        count = rule["count"]
        require(type(count) is int and count >= 0, "案例数量须为非负整数")
        start = day(rule["start"]) if rule["start"] is not None else date.min
        end = day(rule["end"]) if rule["end"] is not None else date.max
        require(start <= end, "业绩日期区间颠倒")
        event = text(rule["event"], "业绩日期口径")
        minimum = num(rule["minimum"], "最低计分金额")
        tags = set(labels(rule["tags"], "服务标签"))
        kinds = set(labels(rule["kinds"], "证明类型"))
        eligible = {}
        for key, case in cases.items():
            try:
                contract = text(case["contract"], "业绩去重编号")
                require(tags <= set(labels(case["tags"], "案例标签")), "服务范围不符")
                when = day(case["dates"][event])
                require(start <= when <= min(end, cutoff), "业绩日期不符")
                require(num(case["amount"], "计分金额") >= minimum, "业绩金额不足")
                docs = [proof(k) for k in labels(case["proofs"], "案例证明")]
                require(all(item["contract"] == contract for item in docs), "证明不属同一业绩")
                require(kinds <= {d["kind"] for d in docs}, "证明类型不齐")
                eligible[key] = contract
            except (ValueError, OSError, KeyError, TypeError) as exc:
                print(f"业绩 {n} · {key} 未入选，{exc}")
        print(f"业绩 {n} · {basis}，可复核候选 {', '.join(eligible) or '无'}")
        if check:
            selected = labels(rule["selected"], "已选案例", optional=True)
            require(set(selected) <= eligible.keys(), "已选案例未满足本条筛选条件")
            require(len({eligible[k] for k in selected}) == len(selected), "同一业绩重复计入")
            require(len(selected) >= count, "已选案例数不足")


def quote(data, proof):
    text(data["basis"], "含税总价与核算口径")
    text(data["cap_basis"], "限价依据")
    requirements = indexed(data["requirements"], "采购清单")
    prices = indexed(data["quote"], "报价清单")
    missing = sorted(requirements.keys()-prices.keys())
    extra = sorted(prices.keys()-requirements.keys())
    require(not missing and not extra, f"报价缺项 {missing}，多列项 {extra}")
    total = net = cost = Decimal(0)
    for key, req in requirements.items():
        row = prices[key]
        text(req["source"], key+" 采购条款位置")
        require(text(req["unit"], key+" 计量单位") == row["unit"], key+" 计量单位不符")
        qty = num(row["qty"], key+" 报价数量", 6, True)
        require(qty == num(req["qty"], key+" 规定数量", 6, True), key+" 报价数量不符")
        unit = num(row["unit_gross"], key+" 含税单价", 6)
        if unit == 0:
            text(row.get("zero_basis"), key+" 零报价依据")
        if req["unit_cap"] is not None:
            require(unit <= num(req["unit_cap"], "单价上限", 6), key+" 超单价限价")
        rate = num(row["rate"], key+" 税率", 6)
        require(rate <= 1, "税率请填零至一之间的小数")
        amount = money(qty*unit)
        require(amount == num(row["line_gross"], "含税行金额"), key+" 含税行金额不符")
        subtotal = Decimal(0)
        for entry in rows(row["costs"], key+" 成本明细"):
            text(entry["name"], key+" 成本项")
            proof(entry["proof"], own=False)
            expense = num(entry["unit_net"], "未税成本单价", 6)
            if expense == 0:
                text(entry.get("zero_basis"), "零成本说明")
            subtotal += money(expense*num(entry["qty"], "成本数量", 6, True))
        total += amount
        net += money(amount/(1+rate))
        cost += subtotal
        print(f"{key} 含税 {amount}，未税成本 {subtotal}")
    require(total == num(data["declared_gross"], "报价总额", positive=True), "含税总价与分项不符")
    if data["cap"] is not None:
        require(total <= num(data["cap"], "含税限价"), "超过总限价")
    require(net > 0, "未税收入为零，请按原表复算")
    print(f"含税总价 {total}，折算税额 {total-net}，未税收入 {net}，未税成本 {cost}，"
          f"估算差额 {net-cost}，差额率 {money((net-cost)*100/net)}%")
    if net <= cost:
        text(data.get("margin_review"), "非正差额的人工复核记录")
    return total


def score(rule, total, proof):
    text(rule["basis"], "评审方法原文定位和口径")
    if rule["mode"] == "none":
        print("本包登记为无价格分，不模拟。")
        return
    if rule["mode"] == "manual":
        proof(rule["proof"], own=False)
        print("已登记人工复算材料，脚本未核验其他计分公式。")
        return
    require(rule["mode"] == "lowest_ratio" and rule.get("confirmed") is True,
            "未确认最低有效评审价比例公式，请先核对条款或按原件人工复算")
    points = num(rule["weight"], "价格满分", 6, True)
    places = rule["places"]
    require(type(places) is int and 0 <= places <= 6 and rule["rounding"] == "half_up",
            "仅支持价格分四舍五入至 0 至 6 位，其余方法请人工复算")
    deduction = num(rule["deduction"], "评审扣除率", 6)
    require(deduction < 1, "评审扣除率应小于一")
    if deduction:
        proof(rule["deduction_proof"])
    price = money(total*(1-deduction))
    require(price > 0, "本方评审价应为正")
    others = [num(v, "其他最低有效评审价假设", positive=True)
              for v in rows(rule["others"], "其他最低有效评审价假设")]
    for other in others:
        base = min(price, other)
        value = (base*points/price).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
        print(f"假设其他最低评审价 {other}，本方评审价 {price}，基准 {base}，模拟价格分 {value}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "hashes", "match", "check"))
    parser.add_argument("record", type=Path)
    parser.add_argument("--package", default="")
    parser.add_argument("--revision", type=int, default=1)
    args = parser.parse_args(argv)
    path = args.record
    require(path.suffix.lower() == ".json" and not path.is_symlink(), "请指定独立 JSON 清单")
    if args.action == "init":
        require(args.revision > 0, "版次须为正整数")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as f:
            json.dump(template(args.package, args.revision), f, ensure_ascii=False, indent=2)
        return
    data = json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal, object_pairs_hook=unique)
    root = path.parent.resolve()
    if args.action == "hashes":
        for key, item in data["proofs"].items():
            print(key, file_hash(root, item["file"]))
        return
    print("内部商务复核，仅核本包清单及已登记的原件摘要。")
    require(type(data["revision"]) is int and data["revision"] > 0, "版次须为正整数")
    print(text(data["package"], "标包"), "R"+str(data["revision"]))
    proof = evidence(data, root)
    with localcontext() as ctx:
        ctx.prec = 64
        screen(data, proof, args.action == "check")
        if args.action == "match":
            print("候选仅供人工对照原件，未核整包商务。")
            return
        text(data["evidence_scope"], "资格和业绩核对范围")
        for row in rows(data["qualifications"], "资格条款", optional=True):
            text(row["basis"], "资格依据")
            require(proof(row["proof"])["kind"] == text(row["kind"], "资格材料类型"), "资格证明类型不符")
        total = quote(data, proof)
        score(data["score"], total, proof)
    print("本次商务清单核对完成。未核原件实质内容，不代表已批准报价、满足全部资格或已获分。")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, AttributeError, RuntimeError, DecimalException) as exc:
        sys.exit("商务核对受阻，请复核字段或原件。"+str(exc))
