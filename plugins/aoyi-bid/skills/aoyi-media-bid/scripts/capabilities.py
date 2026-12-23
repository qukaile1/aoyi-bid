"""项目级适用性、阶段凭证与逐条答复。记录留在项目内，不写回技能，也不向外发送。"""
import argparse
import os
import sys
from collections import Counter
from pathlib import Path

from workbench import ERROR, digest, inside, require, same, write
from decisions import Log, STEPS, read
from registry import CATALOG, profile
from pages import compact

VERSION = "6.1.0"
SCOPE, LOCK, ANSWERS = "capabilities.json", "capabilities.lock.json", "answers.json"
PLAN = "signal.json"
STAGES = tuple(STEPS)
STATES = ("必须执行", "建议执行", "不适用", "需人工确认")


def meaningful(value, count=4):
    return (isinstance(value, str) and len(compact(value)) >= count and
            compact(value).lower() not in {"待填写", "无需执行", "不适用", "无此要求", "均已完成", "符合要求",
                                          "待核实", "暂不适用", "完全响应", "不涉及", "全部完成", "待确认", "todo"})


def load_plan(root):
    from propagation import open_map
    path = inside(root, PLAN)
    plan = open_map(path, check_local=True)
    require(plan.get("skill_version") == VERSION and plan.get("capabilities") is not None,
            "派工版本较早，按新版重建本包派工与追溯，保留原件和已确认决定")
    require(not plan.get("early") and not plan.get("fragment"), "局部试写与研究清单不参与整包验收")
    require(plan["capabilities"] == profile(plan), "能力目录或规则有变，请重建派工")
    if (root / "job.json").exists():
        same(read(inside(root, "job.json")), plan["package"], plan["revision"])
    return plan


def identity(plan):
    return dict(package=plan["package"], revision=plan["revision"], map_seal=plan["seal"])


def at(root, name, plan):
    obj = read(inside(root, name))
    same(obj, plan["package"], plan["revision"])
    require(obj.get("map_seal") == plan["seal"], name+" 与当前派工不一致")
    return obj


def source_map(plan):
    locations = {r: [] for r in plan["requirements"]}
    for pos, t in plan["tasks"].items():
        for r in t["req"]:
            locations[r].append(pos)
    return locations


def templates(plan):
    locations = source_map(plan)
    scope = dict(**identity(plan), reviewed_by="", sources=[], facts={}, visual_rules="",
                 capabilities={key: dict(status=v["status"], reason=v["reason"], take=None, decision="")
                               for key, v in plan["capabilities"].items()},
                 originals={k: dict(source="", location="", section=v[0] if len(v)==1 else "")
                            for k,v in locations.items()})
    answers = dict(**identity(plan), items={r: dict(status="", file="", page=None, quote="", review="")
                                           for r in locations})
    return scope, answers


def create(root, plan):
    for name, template in zip((SCOPE, ANSWERS), templates(plan)):
        if (root/name).exists():
            at(root, name, plan)
        else:
            write(inside(root, name, False), template)


def active(row):
    return row["status"] == STATES[0] or row["status"] == STATES[1] and row["take"] is True


def proof_path(key):
    return "proofs/"+key+".json"


def check_scope(root, plan, scope, log=None):
    problems = []
    items = scope["capabilities"]
    require(set(items) == set(CATALOG), "未遍历全量目录，缺失或未知能力 "+",".join(sorted(set(items)^set(CATALOG))))
    for k, spec in CATALOG.items():
        row, initial = items[k], plan["capabilities"][k]
        name = spec["label"]
        state = row.get("status")
        if state not in STATES or state == STATES[3]:
            problems.append(name+" 需人工确认，列选项后再定范围")
            continue
        if state == STATES[2] and row.get("reason") == initial["reason"]:
            problems.append(name+" 仍是自动排除建议，须对照原件补具体原因")
        if state == STATES[2] and initial["status"] == STATES[3] and any(
                k in t.get("outputs", {}) for t in plan["tasks"].values()):
            problems.append(name+" 已安排入稿，先依人工决定校正派工")
        if not meaningful(row.get("reason")):
            problems.append(name+" 缺适用依据或排除理由")
        if initial["status"] == STATES[0] and state != STATES[0]:
            problems.append(name+" 已列为必做，请回到原件改正派工")
        if state == STATES[1] and type(row.get("take")) is not bool:
            problems.append(name+" 建议项须明确是否采纳")
        if ((state != initial["status"] or state == STATES[1] and not row.get("take"))
                and row.get("reason") == initial["reason"]):
            problems.append(name+" 调整或不采纳须说明本包理由")
        if initial["status"] == STATES[3] or row.get("decision"):
            if log is None and (root/"job.json").exists():
                log = Log(root)
            card = log.items.get(row.get("decision")) if log else None
            if not card or card["state"] != "approve" or card["kind"] not in ("doubt", "major"):
                problems.append(name+" 缺本包已同意的疑问决定")
    require(meaningful(scope.get("reviewed_by"), 2), "缺全量评估责任人或岗位")
    require(isinstance(scope["facts"], dict) and scope["facts"] and
            all(meaningful(k,1) and meaningful(v,1) for k,v in scope["facts"].items()),
            "缺全包共用的核定事实与口径")
    require(meaningful(scope.get("visual_rules")), "缺共用视觉规范或本包不涉及的原因")
    require(isinstance(scope["sources"], list) and scope["sources"] and
            len(set(scope["sources"])) == len(scope["sources"]), "须逐份登记有效原件、附件与更正")
    for name in scope["sources"]:
        require(Path(name).as_posix()==name, "请规范原件路径，避免重复登记")
        require(inside(root, name).suffix.lower() not in (".json",".py"), "请登记真实原件，不以内部记录代替")
    targets = source_map(plan)
    require(targets and targets.keys() == scope["originals"].keys(), "原件编号与派工不一致")
    for key, choices in targets.items():
        loc = scope["originals"][key]
        if (loc.get("source") not in scope["sources"] or not meaningful(loc.get("location"),2)
                or loc.get("section") not in choices):
            problems.append(key+" 缺原件、位置或正确的主答小节")
    return problems


def seal(root, plan):
    scope = at(root, SCOPE, plan)
    problems = check_scope(root, plan, scope)
    require(not problems, "；".join(problems))
    lock = dict(**identity(plan), files={name:digest(inside(root,name)) for name in [SCOPE]+scope["sources"]})
    write(inside(root, LOCK, False), lock)
    print("已锁定适用范围。原件、确认及工作事实变更须重新核对。")


def locked(root, plan, log=None):
    scope = at(root, SCOPE, plan)
    lock = at(root, LOCK, plan)
    require(set(lock["files"]) == {SCOPE, *scope["sources"]}, "范围登记或原件集合已变化")
    for name, h in lock["files"].items():
        require(digest(inside(root,name)) == h, "依据有变，停止沿用 "+name)
    issues = check_scope(root, plan, scope, log)
    require(not issues, "；".join(issues))
    return scope


ARTIFACT_TYPES = {
    "official": {".docx"}, "volume": {".pdf"},
    "staff": {".docx",".xlsx"}, "script": {".docx",".xlsx"}, "shots": {".docx",".xlsx"},
    "schedule": {".docx",".xlsx",".pptx"}, "gantt": {".docx",".xlsx",".pptx"},
    "clip": {".mp4"}, "model": {".glb",".blend",".skp",".3dm",".max",".fbx",".obj",".c4d"},
    "grid": {".docx",".png",".jpg",".jpeg"}, "board": {".png",".jpeg",".jpg",".webp"},
    "art": {".png",".jpg",".jpeg",".webp",".psd",".pdf",".docx",".pptx"},
    "mockup": {".png",".jpg",".jpeg",".webp",".psd",".pdf",".docx",".pptx"},
    "flow": {".svg"}, "map": {".svg"}, "architecture": {".svg"},
}


def types(key, files):
    from zipfile import ZipFile, BadZipFile
    from portfolio import filetype
    needed = ARTIFACT_TYPES.get(key)
    if not needed:
        return
    suitable = [p for p in files if p.suffix.lower() in needed]
    require(suitable, "该项须有实际成果文件 "+"/".join(sorted(needed)))
    for p in suitable:
        ext=p.suffix.lower()
        if ext in {".docx",".pptx",".xlsx"}:
            part={".docx":"word/document.xml",".xlsx":"xl/workbook.xml",".pptx":"ppt/presentation.xml"}[ext]
            try:
                with ZipFile(p) as z:
                    require(part in z.namelist() and "[Content_Types].xml" in z.namelist(), "原生文件结构缺失")
            except BadZipFile as exc:
                raise ValueError("原生文件格式错误 "+p.name) from exc
        elif ext in {".pdf",".png",".jpg",".jpeg",".webp",".mp4",".svg",".psd",".glb"}:
            filetype(p)


def proof(root, plan, key, files, note):
    scope = locked(root, plan)
    require(key in CATALOG and active(scope["capabilities"][key]), "本包未启用此项")
    require(meaningful(note,6), "说明实际成果和验收位置")
    require(files and len(files) == len(set(files)), "须登记本版成果")
    if key=="director":
        from director import proof_files
        require(files==["director.json"],"用 director.json 登记，自动关联本版审阅稿")
        files=proof_files(root,plan)
    contents = {}
    for name in files:
        p = artifact(root,name,scope)
        contents[name] = digest(p)
    types(key,[root/name for name in contents])
    reports={}
    if key in ("board","grid") and active(scope["capabilities"]["director"]):
        from director import films, approved_files
        items=films(root,plan,planning=True)
        approved_files(root,plan,items)
        require(any(f["level"]!="文稿" for f in items), "文稿未获出图许可")
    if key=="clip" and active(scope["capabilities"]["director"]):
        from director import verify_clips
        reports=verify_clips(root,plan,contents)
        require(all(digest(inside(root,n))==contents[n] for n in reports),"核片期间文件变化，须重核")
    reports={}
    if key=="clip" and active(scope["capabilities"]["director"]):
        from director import verify_clips
        reports=verify_clips(root,plan,contents)
        require(all(digest(inside(root,n))==contents[n] for n in reports),"核片期间文件变化，须重核")
    dest = inside(root, proof_path(key), False)
    dest.parent.mkdir(exist_ok=True)
    write(dest, dict(**identity(plan), key=key, lock=digest(root/LOCK), files=contents, note=note, film_checks=reports))
    print("已记录", CATALOG[key]["label"], "。仍须核实际质量和采购原件。")


def evidence(root, plan, scope, stage, cache=None):
    issues, found, total = [], {}, 0
    if cache is None:
        cache = {}
    for key, row in scope["capabilities"].items():
        spec = CATALOG[key]
        if not active(row) or STAGES.index(spec["stage"]) > STAGES.index(stage):
            continue
        total += 1
        try:
            name = proof_path(key)
            rec = at(root, name, plan)
            require(rec["key"] == key and rec["lock"] == digest(root/LOCK) and
                    meaningful(rec["note"],6) and rec["files"], "凭证与适用范围不一致")
            for file, h in rec["files"].items():
                if file not in cache:
                    cache[file] = digest(artifact(root,file,scope))
                require(cache[file] == h, "成果已改变 "+file)
            types(key,[root/n for n in rec["files"]])
            if key=="director":
                from director import proof_files
                require(set(proof_files(root,plan))==set(rec["files"]), "须核对本版导演稿和批准范围")
            if key=="clip" and active(scope["capabilities"]["director"]):
                from director import films, MOVIES
                for f in films(root,plan):
                    if f["level"] in MOVIES:
                        output=f["output"]
                        require(output in rec["files"] and rec.get("film_checks",{}).get(output,{}).get("decoded"),
                                "缺对应的影片技术检查 "+output)
            found[name] = digest(root/name)
        except ERROR as e:
            issues.append(spec["label"]+" 缺成果或成果已换版 "+str(e))
    return issues, found, total


def answers(root, plan, scope, pages, valid):
    rows = at(root, ANSWERS, plan)["items"]
    require(rows.keys() == scope["originals"].keys(), "应答清单与原件编号不一致")
    gaps, differences, located = [], [], 0
    for key, row in rows.items():
        try:
            state = row["status"]
            require(state in ("已应答","明确偏离"), "未给出实际应答或明确偏离")
            require(meaningful(row.get("review"),6), "缺与本条原文及最高档的对照意见")
            file, n, quote = row["file"], row["page"], row["quote"]
            require(meaningful(quote,6) and compact(quote).strip("。！.") not in ("完全响应招标要求","完全响应招标文件要求","完全满足招标要求","完全符合本项要求"),
                    "缺可定位的具体原句")
            require(file in valid and type(n) is int and n in valid[file], "未落到已核有效页")
            require(compact(quote) in pages(file)[n-1], "原句不在所报页")
            located += 1
            if state == "明确偏离":
                differences.append(key)
        except ERROR as e:
            gaps.append(key+" "+str(e))
    return gaps, differences, located


def gate(root, stage, log=None, *, check_evidence=True):
    plan = load_plan(root)
    scope = locked(root, plan, log)
    hashes = {n:digest(inside(root,n)) for n in [PLAN,SCOPE,LOCK]+scope["sources"]}
    if check_evidence:
        issues, done, _ = evidence(root,plan,scope,stage)
        require(not issues, "；".join(issues))
        hashes.update(done)
        for rel in done:
            hashes.update(at(root, rel, plan)["files"])
    if stage == "assembly":
        hashes[ANSWERS] = digest(inside(root, ANSWERS))
    return hashes


def summary(root, plan):
    scope = at(root,SCOPE,plan)
    rows = scope["capabilities"]
    require(rows.keys() == CATALOG.keys(), "能力目录不全")
    counts = Counter(r["status"] for r in rows.values())
    print("内部能力清单",plan["package"],"R%04d"%plan["revision"]," · ",VERSION)
    print("、".join(s+" "+str(counts[s]) for s in STATES))
    for k,spec in CATALOG.items():
        row=rows[k]
        print(k,spec["label"],row["status"],spec["owner"],spec["stage"],row["reason"],
              "节号",",".join(plan["capabilities"][k]["sections"]) or "共用")
    print("事实口径", scope["facts"], "视觉规范",scope["visual_rules"])
    if (root/LOCK).exists():
        scope = locked(root,plan)
        issues, done, total = evidence(root,plan,scope,"assembly")
        print("已关联且未变的适用成果",len(done),"/",total)
    else:
        try:
            issues=check_scope(root,plan,scope)
        except ERROR as exc:
            issues=[str(exc)]
        print("适用范围尚未锁定。")
    for msg in issues:
        print("需处理",msg)
    return issues


def handover(root, plan, target):
    """给独立写手只发已定的共同口径和本节分工。未确认的内容不冒充决定。"""
    log = Log(root) if (root/"job.json").exists() else None
    scope = locked(root, plan, log)
    positions = {k for k in plan["tasks"] if target in ("core", k, k.split(".")[0])}
    require(positions, "没有该章或节")
    selected = {}
    for k,row in scope["capabilities"].items():
        positions_for_key = plan["capabilities"][k]["sections"]
        if positions_for_key and positions.isdisjoint(positions_for_key):
            continue
        selected[k] = dict(label=CATALOG[k]["label"], status=row["status"], execute=active(row),
                           owner=CATALOG[k]["owner"], guide=CATALOG[k]["guide"], reason=row["reason"])
    decisions = {}
    if log:
        for ident, card in log.items.items():
            if card["state"] == "approve":
                decisions[ident] = card["options"][card["answer"]["choice"]]["label"]
            elif card["state"] not in ("reopen", "revise"):
                decisions[ident] = "尚未放行，不执行依赖内容"
    if "director" in selected and selected["director"]["execute"]:
        from director import FILE, films
        if (root/FILE).exists():
            try:
                items=films(root,plan,planning=True)
                selected["director"]["versions"]=[
                    dict(id=f["id"],version=f["version"],level=f["level"],mode=f["mode"])
                    for f in items if positions.intersection(f["sections"])]
                selected["director"]["next"]="按本版运行 director.py permit 核准范围再制作"
            except ERROR as exc:
                selected["director"]["next"]="暂停制作，核导演稿 "+str(exc)
        else:
            selected["director"]["next"]="先按导演指南写稿，未经确认不启动制作"
    if "director" in selected and selected["director"]["execute"]:
        from director import FILE, films
        if (root/FILE).exists():
            try:
                items=films(root,plan)
                selected["director"]["versions"]=[
                    dict(id=f["id"],version=f["version"],level=f["level"],mode=f["mode"])
                    for f in items if positions.intersection(f["sections"])]
                selected["director"]["next"]="按本版运行 director.py permit 核准范围再制作"
            except ERROR as exc:
                selected["director"]["next"]="暂停制作，核导演稿 "+str(exc)
        else:
            selected["director"]["next"]="先按导演指南写稿，未经确认不启动制作"
    return dict(internal_only=True, locked_scope=selected, facts=scope["facts"],
                visual_rules=scope["visual_rules"], decisions=decisions,
                primary={k:v for k,v in scope["originals"].items() if v["section"] in positions})


def resume(root, plan):
    scope = at(root,SCOPE,plan)
    rows = scope["capabilities"]
    require(rows.keys()==CATALOG.keys(), "能力清单缺项")
    if not (root/LOCK).exists():
        unresolved=[CATALOG[k]["label"] for k,r in rows.items() if r["status"]==STATES[3]
                    or r["status"]==STATES[1] and type(r.get("take")) is not bool]
        print("尚未锁定适用范围。待选择", "、".join(unresolved) or "核全量清单与共同口径")
        return False
    scope = locked(root,plan)
    issues, done, total = evidence(root,plan,scope,"assembly")
    pending = [k for k in CATALOG if active(rows[k]) and proof_path(k) not in done]
    print("已恢复",VERSION,"能力清单",len(CATALOG),"项。已绑定未变化的适用成果",len(done),"/",total)
    print("下一步按确认范围补", "、".join(CATALOG[k]["label"] for k in pending[:8]) or "进行联合审查")
    if any((root/proof_path(k)).exists() for k in pending):
        for msg in issues:
            if "缺失或为空 proofs/" not in msg:
                print("待重新核对", msg)
        return True
    return False


def artifact(root, name, scope):
    p = inside(root, name)
    path = p.relative_to(root)
    require(name == path.as_posix() and path.parts[0] not in
            {PLAN, SCOPE, LOCK, ANSWERS, "job.json", "records", "proofs", "decisions"}
            and all(p != inside(root, src) for src in scope["sources"]),
            "不可用原件或登记表冒充产物")
    return p



def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    cmds=parser.add_subparsers(dest="action",required=True)
    for key in ("init","status","seal","proof","check"):
        p=cmds.add_parser(key)
        p.add_argument("folder",type=Path)
        if key=="proof":
            p.add_argument("key",choices=tuple(CATALOG))
            p.add_argument("files",nargs="+")
            p.add_argument("--note",required=True)
        if key=="check":
            p.add_argument("--stage",choices=STAGES,required=True)
    a=parser.parse_args()
    root=a.folder.resolve()
    plan=load_plan(root)
    if a.action=="status":
        summary(root,plan)
        return
    if (root/"job.json").exists():
        from workbench import revision
        require(revision(root.parent)[0]==root,"旧版保留只读")
    if a.action=="init":
        create(root,plan)
    elif a.action=="seal":
        seal(root,plan)
    elif a.action=="proof":
        proof(root,plan,a.key,a.files,a.note)
    else:
        gate(root,a.stage)
        print("已核对至",a.stage,"的能力凭证，未代替协同、联合审查及内容验收。")


if __name__=="__main__":
    try:
        main()
    except ERROR as exc:
        sys.exit("能力核对暂停。"+str(exc))
