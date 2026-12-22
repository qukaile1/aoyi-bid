#!/usr/bin/env python3
"""Internal, local-only review records. See references/panel.md for the review protocol."""
import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROLES = ("采购人", "传媒", "技术", "执行", "商务", "质疑")
HARD = {"资格": "商务", "实质": "技术", "暗标": "传媒",
        "签章": "商务", "报价": "商务", "递交": "执行"}
BASE = ("package", "revision", "authors", "sources", "drafts", "evidence",
        "technical_total", "criteria", "hard", "carry", "previous")


def need(condition, message):
    if not condition:
        raise ValueError(message)


def text(s):
    return isinstance(s, str) and s.strip().lower() not in {
        "", "-", "通过", "无", "待审", "待核", "待补", "待定", "未核", "不适用", "ok", "todo", "tbd"}


def points(value):
    need(type(value) in (int, float), "分值须为数字")
    n = Decimal(str(value))
    need(n.is_finite() and n >= 0, "分值须为有限非负数")
    return n


def unique(obj):
    result = {}
    for k, v in obj:
        need(k not in result, f"重复字段 {k}")
        result[k] = v
    return result


def load(path):
    need(path.suffix.lower() == ".json" and not path.is_symlink(), "评审清单须为独立 JSON 文件")
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def write(path, data, fresh=True):
    need(path.suffix.lower() == ".json" and not path.is_symlink(), "请指定独立 JSON 文件")
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if fresh:
        with path.open("x", encoding="utf-8") as f:
            f.write(payload)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as f:
        f.write(payload)
    try:
        Path(f.name).replace(path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def template(package, revision):
    need(text(package) and revision > 0, "需填写标包和正整数版次")
    return dict(package=package, revision=revision, authors=[], sources=[], drafts=[], evidence=[],
                technical_total=None, criteria=[dict(id="T1", name="", source="", where="", standard="",
                                                      kind="主观", max=None, peer="传媒")],
                hard=[dict(id=f"H{i}", category=k, source="", where="", standard="", exempt="")
                      for i, k in enumerate(HARD, 1)], carry={}, previous="", resolution={}, reflection="")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def snapshot(path, data):
    need(text(data["package"]) and type(data["revision"]) is int and data["revision"] > 0, "标包或版次无效")
    authors = data["authors"]
    need(isinstance(authors, list) and authors and all(text(x) for x in authors), "缺起草人代号")
    folder = path.parent.resolve()
    files = {}
    for group in ("sources", "drafts", "evidence"):
        names = data[group]
        need(isinstance(names, list) and (names or group == "evidence"), group + " 文件清单缺失")
        for n in names:
            need(text(n) and not Path(n).is_absolute() and ".." not in Path(n).parts, "须用标包内相对路径")
            entry = (folder / n).resolve()
            need(folder in entry.parents and entry.is_file() and entry.stat().st_size and
                 entry != path.resolve() and n not in files, f"文件不存在、空、重复或越界 {n}")
            files[n] = digest(entry)
    need(len(set(files.values())) == len(files), "原件、稿件和凭证中有内容完全相同的文件，请只登记一次")
    items = set()
    total = Decimal(0)
    categories = set()
    for group in ("criteria", "hard"):
        need(isinstance(data[group], list), group + " 须为数组")
        for row in data[group]:
            key = row["id"]
            need(text(key) and ":" not in key and key not in items and key != "总评", "条款代号无效或重复")
            items.add(key)
            need(row["source"] in data["sources"] and text(row["where"]) and text(row["standard"]),
                 key + " 缺原文、位置或要求")
            if group == "criteria":
                maximum = points(row["max"])
                need(text(row["name"]) and row["kind"] in ("主观", "客观") and maximum > 0, key + " 评分项无效")
                need(row["peer"] in ROLES and row["peer"] != "技术", key + " 缺另一评分岗")
                if "levels" in row:
                    levels = row["levels"]
                    need(isinstance(levels, list) and levels and max(map(points, levels)) == maximum, key + " 档分有误")
                total += maximum
            else:
                need(row["category"] in HARD, key + " 未知核查类别")
                categories.add(row["category"])
                need(row["exempt"] == "" or text(row["exempt"]), key + " 没有不适用依据")
    need(categories == set(HARD), "缺硬条件类别 " + "、".join(sorted(set(HARD)-categories)))
    need(points(data["technical_total"]) == total, "技术总分与评分项不一致")
    need(isinstance(data["carry"], dict) and (not data["carry"] or text(data["previous"])), "返工记录缺上一版")
    base = json.dumps({k: data[k] for k in BASE}, sort_keys=True, allow_nan=False).encode()
    related = {}
    for name in ("commercial.json","portfolio.json","manuscript.json"):
        record = folder / name
        if record.exists() or record.is_symlink():
            need(record.is_file() and not record.is_symlink(), "关联清单路径异常 "+name)
            related[name] = digest(record)
    return dict(files=files, basis=hashlib.sha256(base).hexdigest(), related=related)


def forms(data):
    token = hashlib.sha256(json.dumps(data["sealed"], sort_keys=True).encode()).hexdigest()
    result = {role: dict(batch=token, by="", reviewer="", blind=False, status="待评",
                         file="", where="", note="", owner="", items={}) for role in ROLES}
    for group in ("hard", "criteria"):
        for row in data[group]:
            score = group == "criteria"
            roles = ("技术", row["peer"]) if score else (HARD[row["category"]], "质疑")
            for role in roles:
                vote = dict(status="待评", file="", where="", note="", owner="")
                if score:
                    vote["points"] = None
                result[role]["items"][row["id"]] = vote
    return result


def entries(data):
    for role, ballot in data["reviews"].items():
        yield role + ":总评", ballot
        for key, vote in ballot["items"].items():
            yield role + ":" + key, vote


def audit(data):
    forms_by_role = forms(data)
    reviews = data["reviews"]
    need(set(reviews) == set(ROLES), "须六岗审查")
    peers = {a.strip().casefold() for a in data["authors"]}
    problems = []
    for role, expected in forms_by_role.items():
        ballot = reviews[role]
        reviewer = ballot["reviewer"]
        need(ballot["batch"] == expected["batch"] and set(ballot["items"]) == set(expected["items"]),
             role + " 票据版次或条款不符")
        need(text(reviewer) and ballot["by"] in ("AI", "人工") and ballot["blind"] is True,
             role + " 尚未独立盲评，保留自检状态")
        actor = reviewer.strip().casefold()
        need(actor not in peers, role + " 与起草人或另一评审同名，未形成独立评审")
        peers.add(actor)
    hard = {h["id"]: h for h in data["hard"]}
    notes = set()
    votes = dict(entries(data))
    for ref, vote in votes.items():
        key = ref.split(":")[1]
        exempt = hard.get(key, {}).get("exempt")
        if vote["status"] != ("不适用" if exempt else "通过"):
            problems.append(f"{ref} {vote['status']}，责任岗 {vote.get('owner') or '未分派'}，{vote['note'] or '缺返工说明'}")
            continue
        files = [hard[key]["source"]] if exempt else data["drafts"] + data["evidence"]
        need(vote["file"] in files and text(vote["where"]) and text(vote["note"]), ref + " 缺定位和依据")
        note = vote["note"].strip()
        need(note not in notes, ref + " 请写独立评语")
        notes.add(note)
    need(not problems, "\n".join(problems))
    need(set(data["rechecks"]) == set(data["carry"]), "上轮问题未逐项复查")
    for ref in data["carry"]:
        item = data["rechecks"][ref]
        need(ref in votes and text(item["change"]) and text(item["retest"]), ref + " 原岗原项缺处理和复测依据")
    lower = upper = sub_low = sub_high = sub_max = Decimal(0)
    differences = []
    for row in data["criteria"]:
        key = row["id"]
        a, b = [points(reviews[role]["items"][key]["points"]) for role in ("技术", row["peer"])]
        lo, hi = sorted([a, b])
        need(hi <= points(row["max"]), key + " 超出满分")
        if "levels" in row:
            need({a, b} <= set(map(points, row["levels"])), key + " 超出原档")
        if a != b:
            print(f"{key} 存在分歧。技术岗 {a}，{row['peer']}岗 {b}。")
            if row["kind"] == "客观" or not text(data["resolution"].get(key)):
                differences.append(key)
        lower += lo
        upper += hi
        if row["kind"] == "主观":
            sub_low += lo
            sub_high += hi
            sub_max += points(row["max"])
    need(not differences, "请复算客观项或说明主观分歧 " + "、".join(differences))
    if data["criteria"]:
        print(f"逐项取两票低高值求和，内部模拟技术区间 {lower} 至 {upper} / {data['technical_total']}。")
    if sub_max:
        print(f"主观技术区间 {sub_low} 至 {sub_high} / {sub_max}，95% 内部参考线 {sub_max * Decimal('.95')}。")
        need(sub_low >= sub_max * Decimal('.95') or text(data["reflection"]), "低端未达内部参考，请返修或说明保留风险")
    else:
        print("无主观技术分，不套用 95% 参考。")
    ai = sum(v["by"] == "AI" for v in reviews.values())
    print(f"六岗模拟记录通过，AI {ai} 岗，人工 {6-ai} 岗。记录检查不能证明独立性、实质合规、得分、签章或送达。")


def carried(data):
    issues = dict(data["carry"])
    for ref, item in entries(data):
        if item["status"] in ("返工", "待核"):
            need(text(item["owner"]) and text(item["note"]), ref + " 请先登记责任岗和返工原因")
            issues[ref] = dict(owner=item["owner"], note=item["note"])
        elif (ref in issues and item["status"] in ("通过", "不适用")
              and text(data["rechecks"][ref]["change"]) and text(data["rechecks"][ref]["retest"])):
            del issues[ref]
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "seal", "ballot", "check", "revise"))
    parser.add_argument("path", type=Path)
    parser.add_argument("extra", nargs="?", help="ballot 的角色名，或 revise 的新版 JSON 路径")
    parser.add_argument("--package")
    parser.add_argument("--revision", type=int, default=1)
    args = parser.parse_args()
    path = args.path
    if args.action == "init":
        write(path, template(args.package, args.revision))
        print("按原件填写依据、文件、硬条件与评分项，再执行 seal。")
        return
    data = load(path)
    if args.action == "seal":
        need(not {"sealed", "reviews", "rechecks"} & data.keys(), "请另起版次，不覆盖既有评审")
        data["sealed"] = snapshot(path, data)
        data["reviews"] = forms(data)
        data["rechecks"] = {k: dict(change="", retest="") for k in data["carry"]}
        write(path, data, False)
        print("已绑定文件，生成六岗空票。请隔离起草意见和其他票据，逐一盲评。")
        return
    need(data["sealed"] == snapshot(path, data), "清单或文件变化，须重开评审")
    if args.action == "ballot":
        need(args.extra in ROLES, "可选角色 " + "、".join(ROLES))
        print(json.dumps(forms(data)[args.extra], ensure_ascii=False, indent=2))
    elif args.action == "revise":
        need(args.extra, "请指定另一版清单的路径")
        new = {k: data[k] for k in BASE}
        issues = carried(data)
        if data.get("simulation"):
            new["simulation"] = True
        new.update(revision=data["revision"] + 1, previous=digest(path), carry=issues, resolution={}, reflection="")
        write(Path(args.extra), new)
        print(f"已新建第 {new['revision']} 版，需复查 {len(issues)} 项。保留旧清单与旧文件。")
    else:
        if data.get("simulation"):
            print("合成票据演练，以下结果仅验证记录格式。")
        audit(data)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, OSError, AttributeError, KeyError, IndexError, RuntimeError, ArithmeticError) as exc:
        sys.exit("模拟评审记录未通过。"+str(exc))
