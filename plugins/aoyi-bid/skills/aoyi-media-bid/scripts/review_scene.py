#!/usr/bin/env python3
"""核查一套重点空间方案的多视图和评审记录。见 references/scene-review.md。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import tempfile

sys.dont_write_bytecode = True
import check_glb

VIEWS = ("hero", "overview", "front", "side", "walk", "detail", "night", "plan")
CRITERIA = dict(idea="创意独特性", culture="文化表达", space="空间层次",
                material="材质灯光", pitch="商业提案表现力", delivery="工程与成本")


def template():
    return dict(version="", basis="", required=[], source=dict(file="scene.glb", reopen=""),
                views={k: dict(file=k+".png", camera="", focus="", waiver="") for k in VIEWS},
                reviews={k: dict(by="", status="待评", views=[], note="") for k in CRITERIA})


def require(ok, message):
    if not ok:
        raise ValueError(message)


def filled(value):
    return (isinstance(value, str) and
            value.strip().lower() not in {"", "-", "无", "待定", "待补", "通过", "不适用", "ok", "todo", "tbd"})


def keys_in(names, available):
    return (isinstance(names, list) and all(isinstance(k, str) and k in available for k in names)
            and len(names) == len(set(names)))


def local_file(folder, name):
    require(filled(name) and not Path(name).is_absolute(), "请用记录目录内的相对路径")
    path = (folder/name).resolve()
    require(folder in path.parents and path.is_file() and path.stat().st_size > 0, f"文件缺失、空或越界 {name}")
    return path


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()


def check_model(path):
    suffix = path.suffix.lower()
    if suffix == ".glb":
        check_glb.audit(check_glb.read_scene(path), [], 0)
    else:
        require(suffix in {".blend", ".skp", ".max", ".c4d", ".3dm", ".fbx", ".obj", ".gltf",
                           ".usd", ".usdc", ".usda", ".usdz", ".ma", ".mb", ".rvt", ".3ds", ".dwg"},
                "请提供可编辑场景或另导可重开的模型副本")


def check_picture(path, key):
    # 仅核常见文件标记。图像可读性和呈现质量仍须逐幅打开复核。
    suffix = path.suffix.lower()
    with path.open("rb") as f:
        head = f.read(32)
        if suffix == ".png":
            ok = (head.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR") and len(head) >= 24
                  and all(struct.unpack(">II", head[16:24])))
            if ok:
                f.seek(-12, 2)
                ok = f.read() == b"\x00\x00\x00\x00IEND\xaeB\x60\x82"
        elif suffix in {".jpg", ".jpeg"}:
            ok = head.startswith(b"\xff\xd8\xff")
            if ok:
                f.seek(-2, 2)
                ok = f.read() == b"\xff\xd9"
        elif key == "plan" and suffix == ".svg":
            ok = re.search(rb"<svg[\s>]", head + f.read(4064))
        else:
            ok = False
    require(ok, f"{key} 请核对 PNG、JPEG 或平面 SVG 文件 {path.name}")


def check_render(path, model_hash, views, hashes):
    """对照 render_views.mjs 导出的同版源模型和机位文件记录。"""
    payload = path.read_bytes()
    report = json.loads(payload)
    require(isinstance(report, dict) and report.get("source") == model_hash, "渲染记录与送审模型不一致")
    cameras = {}
    require(isinstance(report.get("cameras"), list) and report["cameras"], "缺渲染机位记录")
    for row in report["cameras"]:
        require(isinstance(row, dict) and filled(row.get("name")) and row["name"] not in cameras,
                "渲染机位记录有误或重名")
        cameras[row["name"]] = row.get("sha256")
    for key, value in hashes.items():
        if key == "plan" and "render_camera" not in views[key]:
            continue  # 平面图常由同源坐标另绘，需对照鸟瞰核验
        name = views[key].get("render_camera", key)
        require(filled(name) and cameras.get(name) == value, f"{key} 与指定机位渲染文件不一致")
    return hashlib.sha256(payload).hexdigest()


def snapshot(data, folder):
    """绑定同一批文件与送审说明，阻止换图后沿用旧意见。"""
    require(isinstance(data, dict) and filled(data.get("version")) and filled(data.get("basis")),
            "缺场景版次或评审范围及依据")
    source, views, required = data.get("source"), data.get("views"), data.get("required")
    require(isinstance(source, dict) and filled(source.get("reopen")), "缺重开模型后的核对记录")
    require(isinstance(views, dict) and set(VIEWS) <= views.keys() and all(filled(k) for k in views),
            "须保留八个基础视图字段，可另加机位")
    require(keys_in(required, views), "required 须为不重复的已登记视图名数组")
    model = local_file(folder, source.get("file"))
    check_model(model)
    hashes, observations = {}, set()
    for key, view in views.items():
        require(isinstance(view, dict), f"{key} 视图记录格式错误")
        waiver = view.get("waiver", "")
        if waiver != "":
            require(key not in required, f"{key} 为必交视图，不能豁免")
            require(filled(waiver) and not any(view.get(k) for k in ("file", "camera", "focus")),
                    f"{key} 豁免须写依据，并清空文件、机位和结论")
            continue
        require(filled(view.get("camera")) and filled(view.get("focus")), f"{key} 缺机位或独立观察结论")
        focus = view["focus"].strip()
        require(focus not in observations, f"{key} 重复观察结论")
        observations.add(focus)
        path = local_file(folder, view.get("file"))
        check_picture(path, key)
        value = digest(path)
        require(value not in hashes.values(), f"{key} 与其他视图文件内容完全相同")
        hashes[key] = value
    require(len(hashes) >= 2, "多视图检查至少需两张不同的图")
    metadata = {key: data[key] for key in ("version", "basis", "required", "source", "views")}
    canonical = json.dumps(metadata, sort_keys=True, allow_nan=False).encode()
    bound = dict(source=digest(model), views=hashes, metadata=hashlib.sha256(canonical).hexdigest())
    if "render" in source:
        path = local_file(folder, source["render"])
        bound["render"] = check_render(path, bound["source"], views, hashes)
    return bound


def audit(reviews, active):
    require(isinstance(reviews, dict) and set(reviews) == set(CRITERIA), "需五项艺术评审和工程成本复核")
    covered, notes, pending = set(), set(), []
    for key, label in CRITERIA.items():
        row = reviews[key]
        require(isinstance(row, dict), label+" 评审记录格式错误")
        if row.get("status") != "通过":
            pending.append(label)
            continue
        require(row.get("by") in ("AI", "人工"), label+" 须如实标明 AI 或人工")
        require(row.get("views") and keys_in(row["views"], active), label+" 须关联有效、未豁免的视图")
        require(filled(row.get("note")) and row["note"].strip() not in notes, label+" 缺独立评语和证据")
        notes.add(row["note"].strip())
        covered.update(row["views"])
    require(not pending, "尚未通过 " + "、".join(pending))
    missing = set(active) - covered
    require(not missing, "仍有未被评审引用的图 " + "、".join(sorted(missing)))


def write_record(path, data, create=False):
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if create:
        with path.open("x", encoding="utf-8") as f:
            f.write(text)
        return
    tmp = tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False)
    try:
        with tmp:
            tmp.write(text)
        Path(tmp.name).replace(path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "seal", "check"), help="新建模板、绑定送审文件、核查评审记录")
    parser.add_argument("record", type=Path, help="场景目录下的 JSON 记录路径")
    args = parser.parse_args(argv)
    path = args.record
    require(path.suffix.lower() == ".json" and not path.is_symlink(), "请使用独立 JSON 文件")
    if args.action == "init":
        path.parent.mkdir(parents=True, exist_ok=True)
        write_record(path, template(), create=True)
        print("已创建模板。填写场景、模型与视图后运行 seal，再逐项评审。")
        return
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    bound = snapshot(data, path.parent.resolve())
    active = bound["views"]
    if args.action == "seal":
        require("sealed" not in data and data.get("reviews") == template()["reviews"],
                "只可绑定未评审的新记录。改图请另建版次，保留旧评语")
        data["sealed"] = bound
        write_record(path, data)
        print(f"已绑定源模型与 {len(active)} 张图，等待逐项评审。")
        return
    require(data.get("sealed") == bound, "未绑定或送审文件与说明已变化，须按当前版次重新评审")
    audit(data.get("reviews"), active)
    ai = sum(r["by"] == "AI" for r in data["reviews"].values())
    print(f"场景评审记录齐备。实交 {len(active)} 图，豁免 {len(data['views'])-len(active)} 图。"
          f"AI 评审 {ai} 项，人工 {len(CRITERIA)-ai} 项。")
    print("仅核文件与记录。美术质量、实际同源、工程安全、造价及投标合规须分别复核。")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, AttributeError, struct.error) as exc:
        sys.exit("场景评审记录未通过。"+str(exc))
