"""影视导演内部工作稿。只生成审阅稿和确认选项，不代替人确认或调用制作服务。"""
import argparse
from fractions import Fraction
import os
from pathlib import Path
import re
import sys

import capabilities as cap
from decisions import Log, read
from workbench import ERROR, digest, inside, require, revision, write

FILE = "director.json"
MODES = ("指定参考", "自主原创", "混合创作")
LEVELS = ("文稿", "关键帧", "样片", "成片")
MOVIES = LEVELS[2:]
FIELDS = {"idea": "核心创意", "look": "视觉风格", "continuity": "主体连续性",
          "shots": "分镜设计", "sound": "声音设计", "spec": "制作规格"}


def template(plan):
    positions = plan["capabilities"]["director"]["sections"]
    film = dict(id="F01", version="V1", title="", audience="", sections=positions,
                mode="", reference=[], idea="", look="", continuity="", sound="",
                shots=[dict(start_ms=0, end_ms=None, frame="", action="", transition="",
                            voice="", caption="", audio="")],
                spec=dict(duration_ms=None, language="", size="", fps=None, audio=None,
                          delivery=""), level="", segment_ms=[], output="")
    return dict(**cap.identity(plan), films=[film])


def present(obj, fields, context):
    for key in fields.split():
        require(cap.meaningful(obj.get(key), 1) and obj[key].strip().lower() not in
                {"待定", "待补", "待制作", "tbd", "...", "待授权"}, context+" 缺 "+key)


def interval(pair, limit=None):
    return (isinstance(pair, list) and len(pair) == 2 and all(type(x) is int for x in pair)
            and 0 <= pair[0] < pair[1] and (limit is None or pair[1] <= limit))


def assigned(plan, pos):
    task=plan["tasks"][pos]
    return set(task.get("visuals",{})) | set(task.get("outputs",{}))


def verify_film(f, plan):
    present(f, "id title version audience idea look continuity sound", "本片导演稿")
    key = f["id"]
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,40}", key) and re.fullmatch(r"V[1-9]\d*", f["version"]),
            "片号用字母、数字或横线，稿号从 V1 起")
    pos = f["sections"]
    require(isinstance(pos, list) and pos and len(pos)==len(set(pos)) and set(pos)<=plan["tasks"].keys(),
            key+" 主答章节无效")
    require(f["mode"] in MODES and f["level"] in LEVELS, key+" 先确定创作方向和本次制作范围")
    refs = f["reference"]
    require(isinstance(refs, list) and bool(refs)==(f["mode"] != "自主原创"),
            key+" 指定参考或混合创作须先拉片，自主原创不混入参考片")
    for r in refs:
        present(r, "source observed effect adapt", key+" 拉片记录")
        require(interval(r["range_ms"]), key+" 缺可核对的参考片时间段")
    spec = f["spec"]
    present(spec, "language delivery size", key+" 交付要求")
    length = spec["duration_ms"]
    require(type(length) is int and length>0 and type(spec["audio"]) is bool, key+" 缺时长或声音要求")
    require(re.fullmatch(r"[1-9]\d*x[1-9]\d*",spec["size"]), key+" 画幅须写宽x高")
    fps = spec.get("fps")
    if fps is not None:
        try:
            require(Fraction(str(fps))>0, key+" 帧率无效")
        except (ZeroDivisionError, ValueError) as exc:
            raise ValueError(key+" 帧率应为正数或分数") from exc
    start = 0
    for i, shot in enumerate(f["shots"],1):
        label = f"{key} 第{i}镜"
        present(shot, "frame action transition voice caption audio", label)
        require(interval([shot["start_ms"],shot["end_ms"]], length) and shot["start_ms"]==start,
                label+" 时间线有缺口、重叠或越界")
        start = shot["end_ms"]
    require(start==length, key+" 分镜须覆盖所述全片时长")
    level = f["level"]
    if level in MOVIES:
        name=f["output"]
        require(isinstance(name,str) and Path(name).name==name and name.lower().endswith(".mp4")
                and not re.search(r'[:\\\x00-\x1f]', name), key+" 样片或成片须指定本版根目录下的 MP4 文件名")
        require(interval(f["segment_ms"], length), key+" 先明确本次视频制作区间")
        if level=="成片":
            require(f["segment_ms"]==[0,length], key+" 成片必须覆盖全片")
    else:
        require(not f.get("output") and not f["segment_ms"], key+" 文稿或关键帧不能附带制片授权")


def films(root, plan, *, planning=False):
    data=cap.at(root, FILE, plan)
    items=data["films"]
    require(isinstance(items,list) and items, "没有导演稿")
    covered, ids, output, playable = set(), set(), set(), set()
    for f in items:
        verify_film(f,plan)
        require(f["id"] not in ids, "同一片号不能混用多个版本")
        ids.add(f["id"])
        covered.update(f["sections"])
        if f["level"] in MOVIES:
            name=f["output"].casefold()
            require(name not in output, "各片交付文件重名")
            output.add(name)
            playable.update(f["sections"])
    expected=set(plan["capabilities"]["director"]["sections"])
    require(expected<=covered,"有影视小节未关联导演稿 "+",".join(sorted(expected-covered)))
    if planning:
        return items
    images={pos for f in items if f["level"]!="文稿" for pos in f["sections"]}
    require(not {pos for pos in expected if assigned(plan,pos) & {"board","grid"}}-images,
            "分镜画面已派工，先确认范围或校正派工")
    missing={pos for pos in expected if "clip" in assigned(plan,pos)}-playable
    require(not missing, "要求可播放文件的章节仍未安排样片或成片 "+",".join(sorted(missing)))
    return items


def label(f):
    span = f["segment_ms"]
    cut = f" {span[0]}–{span[1]} 毫秒" if span else ""
    return f"{f['id']}《{f['title']}》{f['version']} {f['level']}{cut}"


def render(items):
    out=["# 导演稿 · 内部审阅", ""]
    for f in items:
        spec=f["spec"]
        out.extend(["## "+label(f), f"{f['audience']} · {f['mode']} · 第 {', '.join(f['sections'])} 节", ""])
        for n,(key,title) in enumerate(FIELDS.items(),1):
            out.append(f"### {n}　{title}")
            if key=="shots":
                for i,s in enumerate(f[key],1):
                    out.extend([f"**镜 {i}　{s['start_ms']}–{s['end_ms']} 毫秒**",
                                f"{s['frame']}　{s['action']}　{s['transition']}",
                                f"旁白　{s['voice']}　屏幕字　{s['caption']}　声音　{s['audio']}", ""])
            elif key=="spec":
                out.extend([f"{spec['duration_ms']} 毫秒 · {spec['language']} · {spec['size']} · "
                            + (str(spec['fps'])+" fps" if spec.get('fps') else "帧率未限定")
                            + (" · 有声" if spec["audio"] else " · 不要求音轨"),
                            spec["delivery"], f.get("output","")])
            else:
                out.append(f[key])
            out.append("")
    return "\n".join(out).rstrip()+"\n"


def review_files(root, items):
    stamp=digest(inside(root,FILE))[:16]
    return "director-"+stamp+".md", "director-"+stamp+"-ask.json"


def question(plan, items, preview):
    names="、".join(label(f) for f in items if f["level"]!="文稿")
    return dict(package=plan["package"],revision=plan["revision"],stage="draft",kind="major",
                role="项目负责人",files=[FILE,preview,cap.LOCK], purpose="film_production",
                question="是否按当前导演稿和所列范围制作？", basis=names,
                reason="先锁定版本和本次交付，避免扩大拍摄、生成或渲染范围。",recommend="A",
                options={"A":dict(action="approve",label="按列明的版本和范围制作",impact=names),
                         "B":dict(action="revise",label="修改导演稿或范围",impact="重出审阅稿再确认"),
                         "C":dict(action="hold",label="仅审文稿，暂停制作",impact="不启动出图和视频制作")})


def approved_files(root, plan, items, log=None):
    """Check the exact document, option, scope and revision that the person saw."""
    preview,_=review_files(root,items)
    require(inside(root,preview).read_text(encoding="utf8")==render(items),"审阅稿与导演记录不一致")
    if any(f["level"]!="文稿" for f in items):
        log=log or Log(root)
        expected=question(plan,items,preview)
        valid=any(c["state"]=="approve" and c.get("answer",{}).get("choice")=="A"
                  and all(c.get(k)==v for k,v in expected.items())
                  and all(c["hashes"].get(path)==digest(inside(root,path)) for path in expected["files"])
                  for c in log.items.values())
        require(valid,"未确认当前导演稿或制作范围已变，请展示本版导演稿和选项后等待明确答复")
        log.require_prior("draft")
    return [FILE,preview]


def proof_files(root,plan):
    return approved_files(root,plan,films(root,plan))


def verify_clips(root,plan,paths):
    from film_check import verify
    items=films(root,plan)
    approved_files(root,plan,items)
    checks={}
    for f in items:
        if f["level"] not in MOVIES:
            continue
        name=f["output"]
        require(name in paths, "未交已列明的视频 "+name)
        spec=f["spec"]
        a,b=f["segment_ms"]
        checks[name]=verify(inside(root,name), seconds=(b-a)/1000, size=spec["size"],
                            fps=spec.get("fps"),audio=spec["audio"])
        shots=[(n,x) for n,x in enumerate(f["shots"],1) if x["end_ms"]>a and x["start_ms"]<b]
        first,last=shots[0],shots[-1]
        checks[name]["review"] = dict(range_ms=[a,b], first_shot=first[0],last_shot=last[0],
                                       first_action=first[1]["action"],last_action=last[1]["action"])
        print(name,"技术规格已核。另看实片核首尾动作",first[1]["action"],"至",last[1]["action"])
    for name in paths:
        if name.lower().endswith(".mp4") and name not in checks:
            require(any("clip" in assigned(plan,pos) for pos in
                        set(plan["tasks"])-set(plan["capabilities"]["director"]["sections"])),
                    "存在未关联本版导演稿的影片 "+name)
            checks[name]=verify(inside(root,name))
    return checks


def save_text(path, text):
    if path.exists():
        require(path.read_text(encoding="utf8")==text,"保留已有版本，先核稿件差异")
    else:
        with path.open("x",encoding="utf8") as f:
            f.write(text)


def run(args):
    root=args.folder.resolve()
    plan=cap.load_plan(root)
    scope=cap.locked(root,plan)
    require(cap.active(scope["capabilities"]["director"]), "本包未启用影视导演")
    require(revision(root.parent)[0]==root, "旧版保留只读")
    if args.action=="init":
        write(inside(root,FILE,False),template(plan))
        print("请按本包逐片填写内部工作稿",FILE)
        return
    items=films(root,plan,planning=True)
    preview,ask=review_files(root,items)
    if args.action=="preview":
        if any(f["level"] in MOVIES for f in items):
            require(cap.active(scope["capabilities"]["clip"]), "视频制作未列入本版范围，先确认并校正计划")
        save_text(inside(root,preview,False),render(items))
        print("请先展示导演稿",preview)
        if any(f["level"]!="文稿" for f in items):
            card=question(plan,items,preview)
            log=Log(root)
            prior=[c for c in log.items.values() if c.get("purpose")=="film_production" and c["stage"]=="draft"]
            if prior:
                require(len(prior)==1, "先核对现有制片决定")
                last=prior[0]
                if last["state"]=="approve":
                    approved_files(root,plan,items,log)
                    print("本稿已定，勿重复请示。")
                    return
                if last["state"] in {"ask","hold"}:
                    print("已有未决制片问题",last["id"],"请等待答复。")
                    return
                require(last["state"] in {"changed","reopen","revise"}, "请先核当前决定")
                card["replace"]=last["id"]
                ask=ask.replace("-ask.json", "-%s-ask.json" % last["id"].split("/")[-1])
            target=inside(root,ask,False)
            if not target.exists():
                write(target,card)
            else:
                require(read(target)==card,"原问题卡有变，先复核")
            print("制作前用 decisions.py ask 登记",ask,"并等待人的明确选择。")
        else:
            print("只交文稿，不允许制作。")
        return
    log=Log(root)
    approved_files(root,plan,items,log)
    log.guard("draft" if not log.approved("draft") else "bulk")
    if args.level=="关键帧":
        require(args.start_ms is None and args.end_ms is None, "关键帧许可不含视频区间")
    if args.level in MOVIES:
        require(cap.active(scope["capabilities"]["clip"]), "本版未安排制片")
    f=next((v for v in items if v["id"]==args.film),None)
    require(f and args.level==f["level"],"片号或申请动作超出批准范围")
    if args.level in MOVIES:
        require([args.start_ms,args.end_ms]==f["segment_ms"], "申请区间超出批准范围或未指定")
    print("仅按已确认稿执行",label(f),"。不含付费、对外发布或额外取材。")


def main():
    os.umask(0o077)
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="action",required=True)
    for action in ("init","preview","permit"):
        cmd=sub.add_parser(action)
        cmd.add_argument("folder",type=Path)
        if action=="permit":
            cmd.add_argument("film")
            cmd.add_argument("level",choices=LEVELS[1:])
            cmd.add_argument("--start-ms",type=int)
            cmd.add_argument("--end-ms",type=int)
    run(cli.parse_args())


if __name__=="__main__":
    try:
        main()
    except ERROR as e:
        sys.exit("影视制作暂停。"+str(e))
