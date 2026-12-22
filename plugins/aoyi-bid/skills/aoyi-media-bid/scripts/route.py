#!/usr/bin/env python3
"""Resolve one package's project references from the same table read by humans.
No tender text, network, credentials, model calls or file mutations.
"""

import argparse
from functools import lru_cache
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "references" / "select.md"


@lru_cache(maxsize=1)
def index():
    buckets = {"delivery": {}, "context": {}, "ideas": {}}
    for line in TABLE.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cols = [x.strip() for x in line.strip("|").split("|")]
        if not re.fullmatch("[a-z]+", cols[0]):
            continue
        hit = re.fullmatch(r"\[([^\]]+)\]\(((delivery|context|ideas)/[a-z0-9-]+\.md)\)", cols[2])
        if not hit:
            raise ValueError("无法识别的参考行 " + cols[0])
        name, path, bucket = hit.groups()
        if len(cols) != (5 if bucket == "ideas" else 3) or cols[0] in buckets[bucket]:
            raise ValueError("参考表列数或标识错误 " + cols[0])
        p = (TABLE.parent / path).resolve()
        if ROOT not in p.parents or not p.is_file():
            raise ValueError("缺失参考文件 " + path)
        buckets[bucket][cols[0]] = (name, "references/" + path, cols[1], *cols[3:])
    if not all(buckets.values()):
        raise ValueError("参考表不完整")
    return buckets


def validate_choice(mode, problem, support):
    ideas = index()["ideas"]
    if problem not in ideas or (support is not None and support not in ideas):
        raise ValueError("请按 select.md 核实问题代号")
    if support and (problem == "unknown" or support in {problem, "unknown"}):
        raise ValueError("辅助方法需对应另一项有依据的障碍，请先确定主问题。")
    if mode in ("execute", "unknown") and (problem != "unknown" or support):
        raise ValueError("执行或未定范围不应强选创意方法。有局部设计时拆为独立 sample 任务。")


def guides(plan, data):
    """从已核简报和小节派工直接展开路径。相同路径只存一份，按节号分发。"""
    idx = index()
    b = plan["brief"]
    result = {}
    problem = b.get("problem", "unknown")
    support = b.get("support")
    validate_choice(b["mode"], problem, support)

    def add(group, key, pos):
        row = idx[group][key]
        result.setdefault(row[1], []).append(pos)

    for pos, t in plan["tasks"].items():
        if t["task"] == "proof":
            continue
        add("delivery", t["delivery"], pos)
        for k in dict.fromkeys(b["scene"]):
            add("context", k, pos)
        i, j = [int(k) - 1 for k in pos.split(".")]
        sub = data["chapters"][i]["subs"][j]
        if "problem" in sub or "support" in sub:
            primary = sub.get("problem", problem)
            extra = sub.get("support")
            validate_choice(t["mode"], primary, extra)
        else:
            primary, extra = problem, support
        if (
            t["mode"] == "execute"
            or t.get("footage_scope")
            or t["task"] not in {"sense", "story", "film", "space", "social", "network"}
        ):
            continue
        for k in (primary, extra):
            if k:
                add("ideas", k, pos)
    return result


def main():
    idx = index()
    p = argparse.ArgumentParser(description="选择一项交付的奥意参考资料。仅展开选法，不读标、不预测评分。")
    p.add_argument("--delivery", choices=idx["delivery"], nargs="+", required=True, help="第一项是主交付")
    p.add_argument("--scene", choices=idx["context"], nargs="+", default=[])
    p.add_argument("--mode", choices=["strategy", "sample", "execute", "unknown"], required=True)
    p.add_argument("--problem", choices=idx["ideas"], default="unknown")
    p.add_argument("--support", choices=[k for k in idx["ideas"] if k != "unknown"])
    p.add_argument("--schedule", action="store_true", help="包含履约排期、路线图或换场复核")
    p.add_argument("--spatial", action="store_true", help="包含空间设计或展陈复核")
    p.add_argument("--interactive", action="store_true", help="涉及用户实际操作的交互页面")
    a = p.parse_args()
    try:
        validate_choice(a.mode, a.problem, a.support)
    except ValueError as exc:
        p.error(str(exc))
    print("本次参考计划（内部）")
    for group, fields in (("delivery", a.delivery), ("context", a.scene)):
        for key in dict.fromkeys(fields):
            name, path, scope = idx[group][key]
            print(f"- {name}　{path}　{scope}")
    print("采购人研究与实物交付按范围读 references/portfolio.md。")
    if a.interactive:
        print(
            "交互任务读 references/interaction.md。核操作路径、界面状态、图片及成册可读性，按创作权限执行。"
        )
    if a.schedule:
        print("排期任务读 references/schedule.md。核里程碑、交接、可编辑底表与时间缺口。")
    if a.spatial:
        print(
            "空间任务读 references/modeling.md。按授权范围使用 references/spatial-art.md 和 references/scene-review.md。"
        )
    if a.mode == "execute":
        print("照单执行，免比稿。核交付、供给、样品、工艺与成本。发现创意必交项则另拆任务。")
        return
    if a.mode == "unknown":
        print("范围待核。先核任务清单、评审表和附件，暂不决定比稿数量和主方法。")
        return
    print(
        "读 references/creative.md。"
        + ("围绕同一简报比较不同解法。" if a.mode == "strategy" else "只在获准环节局部打样。")
    )
    for label, key in [("主参考", a.problem), ("辅助", a.support)]:
        if key is None:
            continue
        name, path, why, change, switch = idx["ideas"][key]
        print(f"{label}　{name}　{path}\n核对依据　{why}\n作品变化　{change}\n换法条件　{switch}")
    print("把判断对应到真实条款或标明假设。最终交付数量和规格以采购文件为准。")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    main()
