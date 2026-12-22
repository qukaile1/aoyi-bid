#!/usr/bin/env python3
"""单包同版正文、共享参数、残留信息和近似段落的本地初筛。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import unicodedata
from collections import defaultdict
from decimal import Decimal
from xml.etree import ElementTree as ET
from zipfile import ZipFile, BadZipFile

sys.dont_write_bytecode = True
import check_glb


def require(test, msg):
    if not test:
        raise ValueError(msg)


def filled(s):
    return isinstance(s, str) and s.strip().lower() not in {"", "-", "todo", "tbd", "待核", "待填", "待补", "通过"}


def template(package, revision):
    return dict(package=package, revision=revision, documents={}, supporting={}, facts=[], no_facts="",
                old_names=[], blind={}, anchors=[], unlinked_basis="", reviews={})


def compact(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def number(value):
    s = str(value)
    require(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", s), "基准值使用非负十进制数")
    return Decimal(s)


def local(folder, name):
    require(filled(name) and not Path(name).is_absolute() and ".." not in Path(name).parts, "文件须用包内相对路径")
    path = (folder / name).resolve()
    require(folder in path.parents and path.is_file() and path.stat().st_size, "缺件、空文件或越界 "+name)
    return path


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def bind(data, folder, new):
    docs, aux = data["documents"], data["supporting"]
    require(isinstance(docs, dict) and docs and isinstance(aux, dict) and not docs.keys() & aux.keys(),
            "需填写正文文件，辅助件不得与正文重名")
    paths, seen = {}, set()
    for name, row in list(docs.items()) + list(aux.items()):
        path = local(folder, name)
        suffixes = {".txt", ".md", ".pdf", ".docx"}
        if name in aux:
            suffixes.update({".csv", ".glb"})
        require(path.suffix.lower() in suffixes and isinstance(row, dict), "不支持的文件或清单格式 "+name)
        sha = digest(path)
        require(not (name in docs and sha in seen), "同一正文重复登记 "+name)
        if new and "sha256" not in row:
            row["sha256"] = sha
        require(row.get("sha256") == sha, "文件已变动或摘要不符 "+name)
        seen.add(sha)
        paths[name] = path
    body = {k: v for k, v in data.items() if k not in ("reviews", "sealed")}
    seal = hashlib.sha256(json.dumps(body, sort_keys=True, allow_nan=False).encode()).hexdigest()
    if new:
        data["sealed"] = seal
    require(data.get("sealed") == seal, "清单未绑定或已修改，改版后须重新绑定")
    return paths


def read_docx(path):
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    body, extra = [], []
    with ZipFile(path) as z:
        for filename in z.namelist():
            if filename.startswith("docProps/") and filename.endswith(".xml"):
                extra.append((filename, " ".join(ET.fromstring(z.read(filename)).itertext())))
            if not re.fullmatch(r"word/(document|header\d*|footer\d*|comments|footnotes|endnotes)\.xml", filename):
                continue
            main = filename == "word/document.xml"
            for i, p in enumerate(ET.fromstring(z.read(filename)).iter(w+"p"), 1):
                text = "".join(t.text or "" for t in p.iter(w+"t"))
                label = ("" if main else filename+" ") + f"段{i}"
                (body if main else extra).append((label, text))
    return body, extra


def extract(path):
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return read_docx(path)
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ValueError("读取 PDF 需 pypdf，可另用经核对的 Word 稿初筛") from exc
        try:
            reader = PdfReader(path)
            body = [(f"页{i}", page.extract_text() or "") for i, page in enumerate(reader.pages, 1)]
            meta = [(f"属性{k}", str(v)) for k, v in (reader.metadata or {}).items()]
            return body, meta
        except Exception as exc:
            raise ValueError("PDF 读取失败，先检查文件和访问权限 "+path.name) from exc
    return [(f"行{i}", s) for i, s in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1)], []


def similar(passages):
    """四字片段集合的 Jaccard 初筛。只查相交前缀索引，保留最相似的前文位置。"""
    index, basis, exact = defaultdict(list), [], {}
    for loc, text in passages:
        text = re.sub(r"[\W_]+", "", compact(text).lower())
        if len(text) < 60:
            continue
        text = re.sub(r"[0-9]+", "#", text)
        if text in exact:
            yield f"{loc} 与 {exact[text]} 标点、数字归一后相同"
            continue
        exact[text] = loc
        grams = {text[i:i+4] for i in range(len(text)-3)}
        # 相似度至少 3/4 时，公共片段最少占各自的 3/4。
        prefix = sorted(grams)[:len(grams)//4+1]
        candidates = {k for gram in prefix for k in index[gram]}
        best, closest = 0, ""
        for k in sorted(candidates):
            prev, old = basis[k]
            if 4*min(len(grams), len(old)) < 3*max(len(grams), len(old)):
                continue
            common = len(grams & old)
            score = common / (len(grams)+len(old)-common)
            if score >= .75 and score > best:
                best, closest = score, prev
        if closest:
            yield f"{loc} 与 {closest} 四字片段相似度 {best:.1%}"
        for gram in prefix:
            index[gram].append(len(basis))
        basis.append((loc, grams))


def parse_pattern(s):
    require(filled(s), "数量检查须给出匹配模板")
    parts = compact(s).split("{n}")
    require(len(parts) == 2 and any(parts), "用一个 {n} 及前后文字定位口径，不能仅填数字")
    left, right = map(re.escape, parts)
    # 模板用字面量，禁止运行输入中的任意正则。不得把更长的数字截为合意值。
    return re.compile((left or r"(?<![0-9.+,\-−])") + r"([0-9]+(?:\.[0-9]+)?)" +
                      (right or r"(?![0-9]|[.,][0-9])"))


def shared(data, paths, texts):
    facts = data["facts"]
    require(isinstance(facts, list) and (facts or filled(data.get("no_facts"))),
            "请建立共用数据，确无核量项时在 no_facts 写明依据")
    models = defaultdict(list)
    errors = []
    used = set()
    for row in facts:
        name, unit = row["name"], row["unit"]
        require(filled(name) and name not in used and filled(unit) and filled(row["source"]),
                "核量项须标明唯一口径、单位与依据")
        used.add(name)
        value = number(row["value"])
        checks = row["checks"]
        require(isinstance(checks, list) and checks and any(x["file"] in data["documents"] for x in checks),
                name+" 缺正文位置")
        for rule in checks:
            key = rule["file"]
            require(key in paths, name+" 引用了清单外的文件")
            if paths[key].suffix.lower() == ".glb":
                require(filled(rule.get("prefix")) and value == int(value), "模型组须有前缀且为整数")
                models[key].append(f"{rule['prefix']}={int(value)}")
                continue
            regex = parse_pattern(rule.get("pattern"))
            hits = [(loc, Decimal(m.group(1))) for loc, text in texts[key] for m in regex.finditer(text)]
            if not hits:
                errors.append(f"{name} {key} 未找到指定数字口径")
            for loc, got in hits:
                if got != value:
                    errors.append(f"{name} {key} {loc} 提取 {got}，应为 {value}{unit}")
    for key, expected in models.items():
        print("复核模型", key)
        check_glb.audit(check_glb.read_scene(paths[key]), expected, 0)
    for key, path in paths.items():
        require(path.suffix.lower() != ".glb" or key in models, "模型未指定计数前缀 "+key)
    return errors


def screen(data, paths):
    texts, passages, issues, failures = {}, [], [], []
    stale, blind = data["old_names"], data["blind"]
    require(isinstance(stale, list) and all(map(filled, stale)) and isinstance(blind, dict) and
            blind.keys() <= data["documents"].keys(), "旧稿词或暗标文件清单有误")
    for key, path in paths.items():
        if path.suffix.lower() == ".glb":
            continue
        body, extra = extract(path)
        lines = texts[key] = [(loc, compact(txt)) for loc, txt in body]
        require(any(txt for _, txt in lines), key+" 无可提取正文，须另核原图")
        private = blind.get(key, [])
        require(isinstance(private, list) and all(map(filled, private)) and (private or key not in blind),
                "暗标词清单须非空 "+key)
        rows = lines + [(loc, compact(txt)) for loc, txt in extra] + [("文件名", compact(path.name))]
        for loc, text in rows:
            for kind, words in (("旧稿", stale), ("暗标", private)):
                for i, word in enumerate(words, 1):
                    if compact(word).casefold() in text.casefold():
                        issues.append(f"{key} {loc} {kind}词第{i}项")
        if key in data["documents"]:
            for loc, text in lines:
                if not text and path.suffix.lower() == ".pdf":
                    issues.append(f"{key} {loc} 无可提取文字，核图")
                passages.append((f"{key} {loc}", text))
    anchors = data["anchors"]
    require(isinstance(anchors, list) and (anchors or filled(data.get("fixed_basis"))),
            "请登记本包特定决策和正文原句，无自编内容的固定表式说明依据")
    for mark in anchors:
        key, quote = mark["file"], mark["quote"]
        require(key in data["documents"] and filled(quote) and filled(mark["because"]), "须填写正文、原句和项目依据")
        hits = [loc for loc, text in texts[key] if compact(quote) in text]
        if not hits:
            failures.append(key+" 未找到项目专属原句，核实是否改稿")
        else:
            print("专属原句位置", key, "、".join(hits[:8]))
    failures.extend(shared(data, paths, texts))
    issues.extend(similar(passages))
    reviews = data["reviews"]
    require(isinstance(reviews, dict), "reviews 须为逐条复核记录")
    ids = set()
    for item in issues:
        code = hashlib.sha256((data["sealed"]+item).encode()).hexdigest()[:16]
        ids.add(code)
        if not filled(reviews.get(code)):
            failures.append(f"复核 {code} {item}")
    require(reviews.keys() <= ids, "存在不属于本批问题的复核记录")
    for msg in failures:
        print(msg)
    print(f"核过 {len(data['documents'])} 份正文、{len(data['facts'])} 项参数，初筛提示 {len(ids)} 项，"
          f"仍需处理 {len(failures)} 项。初筛无法判断语义、真实履约能力、暗标合规或有效页数。")
    return int(bool(failures))


def write(path, data, first):
    text = json.dumps(data, ensure_ascii=False, indent=2)+"\n"
    if first:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as f:
            f.write(text)
        return
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        f.write(text)
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "seal", "check"))
    parser.add_argument("record", type=Path)
    parser.add_argument("--package")
    parser.add_argument("--revision", type=int)
    args = parser.parse_args(argv)
    path = args.record
    require(path.suffix.lower() == ".json" and not path.is_symlink(), "请使用独立的 JSON 清单")
    if args.action == "init":
        data = template(args.package, args.revision if args.revision is not None else 1)
    else:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        require(args.package is None or args.package == data["package"], "标包与清单不同")
        require(args.revision is None or args.revision == data["revision"], "版次与清单不同")
    require(filled(data["package"]) and type(data["revision"]) is int and data["revision"] >= 1, "需标包名与正整数版次")
    if args.action == "init":
        write(path, data, True)
        print("已创建正文核对清单。按本包原件填好，再绑定与检查。")
        return 0
    if args.action == "seal":
        require("sealed" not in data and data["reviews"] == {}, "改稿另开版次绑定，勿沿用旧意见")
        bind(data, path.parent.resolve(), True)
        write(path, data, False)
        print("已绑定文件，继续 check，尚未审稿。")
        return 0
    return screen(data, bind(data, path.parent.resolve(), False))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, TypeError, AttributeError, struct.error, BadZipFile, ET.ParseError) as exc:
        sys.exit("正文核对未通过。"+str(exc))
