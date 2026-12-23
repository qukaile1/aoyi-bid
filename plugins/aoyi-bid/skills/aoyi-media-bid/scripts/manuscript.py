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
from collections import defaultdict, deque
from decimal import Decimal
from xml.etree import ElementTree as ET
from zipfile import ZipFile, BadZipFile

sys.dont_write_bytecode = True
import check_glb
from pages import compact, extract_pdf, locate


def require(test, msg):
    if not test:
        raise ValueError(msg)


def filled(s):
    return isinstance(s, str) and s.strip().lower() not in {"", "-", "todo", "tbd", "待核", "待填", "待补", "通过"}


def template(package, revision):
    return dict(package=package, revision=revision, documents={}, supporting={}, facts=[], no_facts="",
                old_names=[], blind={}, anchors=[], unlinked_basis="", reviews={})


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


def read_docx(path, paragraphs=None):
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    body, extra = [], []
    with ZipFile(path) as z:
        for filename in z.namelist():
            if filename.startswith("docProps/") and filename.endswith(".xml"):
                extra.append((filename, " ".join(ET.fromstring(z.read(filename)).itertext())))
            if not re.fullmatch(r"word/(document|header\d*|footer\d*|comments|footnotes|endnotes)\.xml", filename):
                continue
            main = filename == "word/document.xml"
            root = ET.fromstring(z.read(filename))
            # 图题和屏幕阅读器的替代文字也属于交付文案。只读，不改图或原件。
            for i, item in enumerate(root.iter(), 1):
                if item.tag.rsplit("}", 1)[-1] in ("docPr", "cNvPr"):
                    for attr in ("title", "descr"):
                        if item.get(attr):
                            extra.append((f"{filename} 图文{i} {attr}", item.get(attr)))
            direct = set(root.findall(w+"body/"+w+"p")) if main and paragraphs is not None else set()
            for i, p in enumerate(root.iter(w+"p"), 1):
                text = "".join(t.text or "" for t in p.iter(w+"t"))
                label = ("" if main else filename+" ") + f"段{i}"
                (body if main else extra).append((label, text))
                if p in direct:
                    style = p.find(w+"pPr/"+w+"pStyle")
                    style = compact(style.get(w+"val", "")) if style is not None else ""
                    if re.match(r"Header|Footer|Caption|TOC|Title|目录|插图|页眉|页脚|题注", style, re.I):
                        continue
                    match = re.fullmatch(r"(?:Heading|标题)([1-9])", style, re.I)
                    level = p.find(w+"pPr/"+w+"outlineLvl")
                    order = level.get(w+"val") if level is not None else None
                    rank = int(match[1]) if match else 0
                    if order and len(order) == 1 and order in "012345678":
                        rank = int(order)+1
                    paragraphs.append((label, text, rank))
    return body, extra


def extract(path, expected=None, paragraphs=None):
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return read_docx(path, paragraphs)
    if suffix == ".pdf":
        lines, meta = extract_pdf(path, expected)
        return [(f"页{i}", row) for i, row in enumerate(lines, 1)], [tuple(pair) for pair in meta]
    body = [(f"行{i}", s) for i, s in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1)]
    if paragraphs is not None and suffix in (".md", ".txt"):
        paragraphs.extend((loc, s, 0) for loc, s in body if s.count("|") < 2 and "\t" not in s)
    return body, []


def rhythm(key, paragraphs):
    """同级相邻节的字量与段落形状。仅给编辑定位，不能推断作者或设定篇幅。"""
    sections = []
    for loc, text, rank in paragraphs:
        text = text.strip()
        if not text:
            continue
        mark = re.match(r"^(#{1,6})\s+", text)
        text = compact(text)
        if mark:
            rank = len(mark[1])
        elif not rank and len(text) < 64 and not re.search(r"[。!?;]", text):
            mark = re.match(r"^([一二三四五六七八九十百]+、)|(\([一二三四五六七八九十百]+\))|(\d+[.、](?!\d))|(\(\d+\))", text)
            if mark:
                rank = mark.lastindex
        if rank:
            sections.append((rank, loc, []))
        elif sections and len(text) >= 20:
            sections[-1][2].append(len(text))

    # 仅比较真实正文。相同段数且总量、对应段均接近才标记，短标题、简表和孤立条款不参与。
    window = deque(maxlen=3)
    hits = 0
    for rank, loc, counts in sections:
        if sum(counts) < 120:
            window.clear()
            continue
        if window and rank != window[-1][0]:
            window.clear()
        window.append((rank, loc, counts))
        if len(window) < 3 or len({len(row[2]) for row in window}) != 1:
            continue
        totals = [sum(row[2]) for row in window]
        if min(totals) < .93 * max(totals):
            continue
        if any(min(col) < .80 * max(col) for col in zip(*(row[2] for row in window))):
            continue
        where = "、".join(f"{row[1]}（{n}字符）" for row, n in zip(window, totals))
        print(f"编辑提示 {key} {where} 同级三节篇幅接近、均为{len(counts)}个主要段落。"
              "对照原方案和评分点复读，保留必要详略，不为拉开字数增删。")
        hits += 1
        window.clear()
    return len(sections), hits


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


# 限定短语或显式注记。单独的否定词、应急条件、合同依据、图名不触发。
# 只定位制作旁注，避免拦截项目本身的智能交互、功能说明和验收要求。
_TOOL = (r"(?:人工智能|生成式人工智能|AIGC|AI|Imagen(?:[0-9.]+)?|Midjourney|DALL[-·]?E(?:[0-9]+)?|ChatGPT"
         r"|(?:内置|内建)(?:AI|图像生成|图片生成|生图|绘图)(?:工具|功能|模型)?|image[_-]?gen|gpt-image-\d+(?:\.\d+)?)")
_ART = r"(?:插画|插图|图像|图片|配图|手绘|绘图|绘画|画面|图示|效果图|示意图|概念图|主视觉|渲染图|海报|分镜|图稿|创作|制图|设计稿|制作|绘制|渲染|生成图)"
_NOTE = re.compile(
    rf"[(【\[](?!(?:AI|人工智能)[)】\]])(?:(?:本图|此图|图像|插图|图片|画面|配图|插画|图源|来源)[:为]?)?(?:由|使用|采用|借助)?{_TOOL}"
    rf"(?:(?:工具|技术|模型)?(?:辅助|生成|合成|参与|智能|自动|协助|制作|绘制|绘画|创作|出图|制图|绘图|绘|作图|渲染|完成|内容|的|[-‐]?(?:generated|assisted)){{0,4}}(?:{_ART})?)"
    r"(?:完成|生成|制作|绘制)?[)】\]]"
    rf"|(?:本图|此图|插画|插图|配图|图像|图片|画面|图源|绘制方式|插画来源|制作工具|生成工具)(?:系|为|是|[:]|由|采用|使用|来自){{1,3}}{_TOOL}"
    rf"(?:(?:工具|技术|模型)?(?:辅助|生成|合成|绘制|设计|制作|渲染|绘画|创作|完成)|(?=$|[。!?;,)]))"
    rf"|(?:^|[:]){_TOOL}(?:辅助|生成|合成|智能|自动|协助|参与){{1,3}}(?:的)?(?:{_ART})?(?:完成|制作)?(?=$|[。;!?)】])"
    rf"|{_TOOL}(?:辅助|生成|合成|协助){_ART}(?=$|[。;!?】)])"
    r"|(?:^|[(【\[])(?:AI[-‐]?(?:generated|assisted)(?:artwork|illustration|image|art|graphic)?)(?=$|[)】\]])",
    re.I,
)
_NOTE_LABEL = "图文制作旁注"

COPY_FLAGS = (
    (_NOTE_LABEL, _NOTE),
    ("防御性措辞", re.compile(
        r"仅供(?:参考|示意|展示|内部讨论)|不构成(?:任何|最终|实际|正式|履约|实质性){0,2}承诺"
        r"|(?:最终|实际|具体)(?:效果|呈现|方案|内容)?以(?:实际(?:情况|效果|交付|落地|执行|呈现)?|实物|现场实际情况)为准"
        r"|(?:^|[。!?;])(?:我方|我公司|本公司)(?:概不负责|不承担任何责任)|如有(?:不妥|疏漏|不足),?敬请")),
    ("空泛套话", re.compile(
        r"众所周知|毋庸置疑|不言而喻|值得(?:一提|强调)的是|在此不再赘述"
        r"|(?:我方|我们|本公司)(?:将|将会)?(?:一如既往地?|本着高度的责任感|秉承.{0,12}服务理念)"
        r"|(?:全方位|全链路|多维度)[、,]?(?:多角度|多层次|立体化|全覆盖|全周期)(?:地)?(?:赋能|助力|保障|推进)"
        r"|(?:圆满完成各项任务|为项目(?:的)?顺利实施保驾护航)")),
    ("图下注脚或辅助小字", re.compile(
        r"(?:^|[。!?;])[*_#※(【]*(?:图注|图下注|脚注|小字(?:说明)?|辅助(?:小字|说明)|注)[:：]"
        r"|<small(?:>|/)|\[\^[^\]]{1,24}\]:", re.I)),
)


# 只识别底稿痕迹。采购强制的说明、资审凭证和项目履约质检均由人工按原文裁定。
_EVIDENCE = (
    r"(?:业绩(?:合同|材料|证明)?|合同(?:原件|编号|金额|(?:签订|签署)?日期|服务期限|附件|复印件|扫描件|签章页)?"
    r"|签章页|验收证明|中标通知书|pastperformance|contract(?:number|value|copy)?|referenceproject)"
)
_PENDING = (
    r"(?:(?:尚|仍|有)?(?:待|未|需进一步)(?:补充|人工|内部|再次|进一步|完成)?(?:核验|核查|核实|复核|确认|查证)"
    r"|待核(?=$|[|】):。])|待补(?:证|件|齐|充)?|pendingverification|verificationpending|unverified|tobeverified|tbc)"
    r"(?!后|完成后|通过后)"
)
_AWARD = r"(?:戛纳(?:国际)?(?:广告节|创意节|创意奖)|canneslions?|d&ad|(?:the)?oneshow|国际(?:广告)?创意奖)"
_INTERNAL_FLAGS = (
    ("业绩核验旁注，待办留在底稿，举例仅写有依据的合同服务与本项目需求的对应关系", re.compile(
        rf"{_EVIDENCE}(?:的|信息|材料|状态|真实性|原件|复印件|扫描件|及附件|[:(,|、-]){{0,4}}{_PENDING}"
        rf"|{_PENDING}(?:的|本|该|相关|同类|[:(,|、-]){{0,4}}{_EVIDENCE}"
        # 常见表格独立状态格，避免把项目排期中的普通“待确认”当成业绩核验。
        r"|(?:^|[|【(。;])(?:核验状态:|备注:)?(?:待核验|待核实|待补证|pendingverification|tobeverified)"
        r"(?:事项|内容|信息|项)?(?=$|[|】):。])", re.I)),
    ("编标过程旁注，区分撰稿自查与采购要求的履约质检", re.compile(
        r"(?:编标|标书编制|投标文件编制|本稿|本标书|本投标文件|我的)(?:内部|的|过程)?"
        r"(?:自检|自查|自审|复核记录|检查过程|核查记录|审稿记录)"
        r"|作为(?:一名|一个)?(?:AI|人工智能)(?:助手|语言模型)"
        r"|(?:AI|Codex|ChatGPT)(?:助手)?(?:已经?|正在)?(?:完成)?(?:自查|自检|自审|审稿|检查过程|复核过程)"
        r"|(?:经(?:AI|Codex|ChatGPT)(?:检查|核查|复核|校对)|(?:AI|Codex|ChatGPT|编标)(?:检查|复核)(?:记录|结果|全文|本稿))"
        r"|(?:(?<!自)我(?:已经?|刚刚?|将|会)?|经我)(?:对(?:本稿|全文|全稿|标书|投标文件)(?:进行了?)?)?"
        r"(?:逐[条项段页句]|再次|仔细)?(?:检查|核对|复核|核查|校对|审阅|排查|验证)"
        r"|(?:内部(?:试读|审稿|选稿|试稿)|编标(?:备注|提示|说明|记录)|模拟评审记录)"
        r"|asanai(?:assistant|languagemodel)|(?:i(?:have|'ve|’ve)?|chatgpt|codex)(?:already)?"
        r"(?:checked|reviewed|verified|proofread)(?:this|the)?(?:draft|bid|proposal|document|text)"
        r"|(?:bid|proposal|draft|ai)self[-‐]?check", re.I)),
    ("内部创意评审引用，选稿依据留在底稿，核对采购指定引用和必要获奖证明", re.compile(
        rf"(?:参考(?:资料|文献|来源)?|来源|借鉴|参照|引自|评审视角|references?|sources?)[:《【(]{{0,3}}{_AWARD}"
        rf"|{_AWARD}[^。!?;]{{0,24}}(?:评审|评委|评奖|评判|评选|评比|选稿|筛选|参赛指南|参赛手册"
        r"|创意理念|创意方法|entry(?:kit|guide)|judging|jury|criteria)"
        r"|(?:国际(?:广告)?创意奖|奖项)(?:评审视角|评审理念|选稿依据|筛选方法)", re.I)),
)


# 合册也查明确的核验免责。商务分册另查无字段名的独立单元格。
_BUSINESS = re.compile(
    r"商务|资信|资质|资格|执照|证书|许可证|业绩|合同|人员|社保|职称|学历|履历|简历|任职|"
    r"授权|委托书|法定代表人|报价|单价|总价|税率|税费|金额|财务|审计|纳税|信用|承诺函|"
    r"保证金|有效期|证明|附件|公章|签章|原件|复印件|投标人|投标单位|供应商|商务偏离|投标函")
_BUSINESS_NOTE = re.compile(
    r"(?P<direct>(?:无法|不能|未能|没法|难以|尚未能)(?:自行|独立|直接|在线|完全|进一步|予以|进行|有效|逐项){0,3}"
    r"(?:核验|验证|核实|确认|证实|核查|查证|判断真伪|保证(?:其)?真实性)"
    r"|(?:未能|暂未|尚未|没有)(?:获取|取得|收到|查到|找到|提供|见到)(?:相应|相关|有效|完整|任何|该项|该|上述|支持性){0,3}"
    r"(?:材料|资料|原件|证明|凭证|文件|扫描件|复印件|授权书)"
    r"|(?:仅据|仅根据|仅依照|仅凭)(?:用户|现有|已提供|目前|所附|所给){1,3}(?:材料|资料|附件|信息)"
    r"|(?:请以|最终以)(?:实际提供的?|最终提交的?|正式提交的?|实际签署的?)?(?:原件|证明材料|盖章件|实际报价)为准"
    r"|(?:cannotbeverified|unabletoverify|couldnotbeverified))"
    r"|(?P<conditional>(?:尚未|暂未|仍未|未曾|未经|未|有待|仍需|尚需|待|需进一步|请自行|请另行)"
    r"(?:进一步|单独|另行|人工|内部|补充|最终)?(?:确认|核对|核实|核验|验证|核查|查证|补充|补交|复核|补齐|完善)"
    r"|待定|待补|待核|暂缺|待填写|未提供|未取得|未见(?:相关)?(?:证明|证据|材料|原件)|无从查证|"
    r"(?:资料|材料|依据|证明|信息)(?:暂缺|不足|不全|不完整|缺失)|"
    r"(?:以|请以)(?:后续|最终|实际)(?:提供|提交|补充|确认)(?:的材料|的资料|的文件)?为准)", re.I)
_QUOTED_OR_OPERATIONAL = re.compile(
    r"(?:采购|招标|磋商|谈判|询价|响应)(?:方|人|文件|条款|文件要求)?(?:原文|原句|规定原文|明确规定|规定[:“]|要求[:“])"
    r"|规定原文|指定原文|原文[:“]|验证码|短信码|校验码|票码|扫码|人脸识别|登录失败|网络故障|接口异常|"
    r"应急处置|账号异常|校验失败|验签失败|不予计分|不得分|无效投标|视为无效|不予受理|"
    r"未(?:取得|获得|经)(?:[^,。;!?]{0,12})?(?:授权|许可|同意|批准)(?:前|时|不得|严禁|不予)|"
    r"(?:无法|未能|不能|未|未经)(?:核验|验证|核实|确认|提供|取得|复核)(?:通过)?(?:时|后|前|的[,，]|则|不[得予])")


def business_issues(key, loc, text, commercial):
    for sentence in re.finditer(r"[^。!?;]+", text):
        part = sentence[0]
        match = _BUSINESS_NOTE.search(part)
        if not match or _QUOTED_OR_OPERATIONAL.search(part):
            continue
        if not (match["direct"] or commercial or _BUSINESS.search(part)):
            continue
        # 已命中的业绩旁注沿用一个复核编号。
        if not match["direct"] and _INTERNAL_FLAGS[0][1].search(part):
            continue
        offset = sentence.start() + match.start() + 1
        yield (f"{key} {loc} 字符{offset} 商务防御性措辞，核对自拟文字与证据，"
               "保留指定原文、真实偏离及必要披露")


def internal_issues(key, loc, text, commercial=False):
    yield from business_issues(key, loc, text, commercial)
    for label, pattern in _INTERNAL_FLAGS:
        for match in pattern.finditer(text):
            yield f"{key} {loc} 字符{match.start()+1} {label}"


def copy_issues(key, lines, extra, *, commercial=False):
    """按文件检查可提取正文。只给定位和改写方向，避免在记录中复述敏感句子。"""
    commercial = commercial or bool(_BUSINESS.search(compact(Path(key).stem)))
    recent = deque(maxlen=3)
    for loc, text in lines:
        yield from internal_issues(key, loc, text, commercial)
        for label, pattern in COPY_FLAGS:
            for match in pattern.finditer(text):
                yield f"{key} {loc} 字符{match.start()+1} {label}，改写自拟文字或核对采购原文"
        for i, sentence in enumerate(re.split(r"[。!?;]+", text), 1):
            clean = re.sub(r"[\W_]+", "", sentence)
            if not clean:
                continue
            where = f"{loc} 第{i}句"
            if len(clean) >= 12:
                for old, previous in reversed(recent):
                    if clean == old:
                        yield f"{key} {where} 与{previous} 近距离重复句，合并自拟内容或核对采购原文"
                        break
            recent.append((clean, where))
    for loc, text in list(extra) + [("文件名", Path(key).stem)]:
        text = compact(text)
        yield from internal_issues(key, loc, text, commercial)
        for match in _NOTE.finditer(text):
            yield f"{key} {loc} 字符{match.start()+1} {_NOTE_LABEL}，复查图名与交付文字"
        if loc.startswith(("word/footnotes.xml ", "word/endnotes.xml ")) and text.strip():
            yield f"{key} {loc} 脚注或尾注，必要信息并入正文或核对采购原文"


# 只找具体可返工的句型。全册按交稿顺序单遍扫描，保留有限窗口和命中位置。
# 不据此判断作者身份，也不改写采购原文、技术名词或金额。
VOICE_LEAD = re.compile(
    r"^(?:在[^,。!?;]{1,20}(?:方面|层面|维度|环节|领域),|(?:围绕|针对)[^,。!?;]{1,18},)"
    r"(?:我们|我方|本项目|本方案)(?:将|将会)")
VOICE_FRAME = re.compile(
    r"(?:以[^,。!?;]{1,14}为(?:核心|引领|抓手|导向|依托|支撑|驱动|牵引),?){2}")
VOICE_SIGNPOST = re.compile(
    r"^(?:值得注意的是|需要指出的是|需要强调的是|更为重要的是|从某种意义上说|不难看出|显而易见)[,:]")
VOICE_TURN = re.compile(
    r"(?:不仅仅是|不只是|不仅是|不止是|绝非|并非|不是)一(?:次|场|种|项)[^,。!?;]{1,20},"
    r"(?:更是|而是|更在于)一(?:次|场|种|项)")
VOICE_BUZZ = re.compile(
    r"深度赋能|全域赋能|精准赋能|多维赋能|全域联动|多维联动|协同增效|提质增效|"
    r"全链路打通|打通全链路|全域触达|价值跃升|价值共振|强势破圈|持续破圈|打破圈层壁垒")
VOICE_END = re.compile(
    r"(?:(?:谱写|书写|续写|擘画|共绘|奏响)[^,。!?;]{0,18}(?:新篇章|新蓝图|新乐章|新画卷)"
    r"|为[^,。!?;]{1,20}(?:高质量发展|跨越式发展)注入(?:强劲|澎湃|不竭|全新|源源不断的)?(?:新动能|新动力|新活力)"
    r"|让[^,。!?;]{1,16}焕发(?:出)?(?:前所未有的|新的|全新的)?生机与活力)$")
VOICE_CLAIM = re.compile(
    r"^(?:从而|进而|由此|以此|同时|并|也)?(?:我们将|本项目将|这将|实现)?"
    r"(?:进一步|不断|持续|全面|有效|显著|大幅|切实|充分|稳步|不断地|更好地){0,2}"
    r"(?:提高|提升|增强|扩大|加强|强化|增加|改善)(?:了)?"
    r"((?:品牌|活动|项目|城市|区域|产品)(?:的)?(?:影响力|知名度|美誉度|曝光度|辨识度)|"
    r"(?:受众|用户|公众|游客)(?:的)?(?:参与度|体验感|满意度|获得感)|传播(?:效果|成效|效能))$")


def voice_issues(passages):
    """有界的文风线索。短句按原词序定位，相同模式集中提示，正文留在原稿中。"""
    repeats = defaultdict(lambda: deque(maxlen=3))
    last_claim = {}
    flagged = defaultdict(list)

    def remember(label, positions):
        flagged[label].append(positions)

    sequence = 0
    for location, text in passages:
        for idx, sentence in enumerate(re.split(r"[。!?;]+", text), 1):
            if not sentence:
                continue
            sequence += 1
            # 跳过明显的引号内文案、片中对白和受保护的表式语句。其余由总编复读。
            if re.search(r'[“”「」『』"《》]|^(?:旁白|对白|台词|口播|标语|宣传语|标题|原文|采购要求|承诺书)[:：]', sentence):
                continue
            where = f"{location} 第{idx}句"
            if VOICE_END.search(sentence):
                remember("空泛升华，检查是否该在成果或动作处收笔", where)
            if len(set(VOICE_BUZZ.findall(sentence))) >= 3:
                remember("抽象词连用，说明执行者、对象和具体变化", where)

            for kind, pattern in (("重复套用段首", VOICE_LEAD), ("排比框架反复套用", VOICE_FRAME),
                                  ("高频过渡语", VOICE_SIGNPOST), ("反复用转折抬高立意", VOICE_TURN)):
                if not pattern.search(sentence):
                    continue
                window = repeats[kind]
                window.append((sequence, where))
                if len(window) == 3 and sequence - window[0][0] <= 9:
                    remember(kind + "，并读三处，留下不同的判断或操作",
                             "、".join(x[1] for x in window))
                    window.clear()

            # 仅比较独立的短结论，保留不同对象、时间、数字、动作和条件。
            m = VOICE_CLAIM.fullmatch(sentence)
            if m:
                claim = m[1].replace("的", "")
                if claim in ("传播成效", "传播效能"):
                    claim = "传播效果"
                if claim in last_claim:
                    before, previous, old = last_claim[claim]
                    if sequence - before <= 5 and old != sentence:
                        remember("疑似同义复述，核对后一处新增了哪项证据", previous+"、"+where)
                last_claim[claim] = (sequence, where, sentence)

    for label, locations in flagged.items():
        for start in range(0, len(locations), 4):
            yield f"{label}。请逐组复读 " + " / ".join(locations[start:start+4])


def screen(data, paths):
    texts, passages, issues, failures = {}, [], [], []
    stale, blind = data["old_names"], data["blind"]
    require(isinstance(stale, list) and all(map(filled, stale)) and isinstance(blind, dict) and
            blind.keys() <= data["documents"].keys(), "旧稿词或暗标文件清单有误")
    for key, path in paths.items():
        if path.suffix.lower() == ".glb":
            continue
        rec = data["documents"][key] if key in data["documents"] else data["supporting"][key]
        paragraphs = [] if key in data["documents"] and data["anchors"] else None
        body, extra = extract(path, rec["sha256"], paragraphs)
        if paragraphs:
            rhythm(key, paragraphs)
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
            if data["anchors"] or not filled(data.get("fixed_basis")):
                issues.extend(copy_issues(key, lines, extra))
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
        if paths[key].suffix.lower() == ".pdf":
            spans = locate([text for _, text in texts[key]], quote)
            hits = [f"页{a}" if a == b else f"页{a}-{b}" for a, b in spans]
            if len(hits) > 1:
                failures.append(key+" 专属原句有多个页位，须复核 "+ "、".join(hits[:8]))
                continue
        else:
            hits = [loc for loc, text in texts[key] if compact(quote) in text]
        if not hits:
            failures.append(key+" 未找到项目专属原句，核实是否改稿")
        else:
            print("专属原句位置", key, "、".join(hits[:8]))
    failures.extend(shared(data, paths, texts))
    issues.extend(similar(passages))
    if anchors:
        issues.extend(voice_issues(passages))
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
    parser.add_argument("action", choices=("init", "seal", "check", "rhythm", "copy"))
    parser.add_argument("record", type=Path)
    parser.add_argument("--package")
    parser.add_argument("--revision", type=int)
    parser.add_argument("--commercial", action="store_true", help="copy 时加强商务自拟文案、表格和附注筛查")
    args = parser.parse_args(argv)
    if args.commercial and args.action != "copy":
        parser.error("--commercial 仅用于 copy，联合检查按文案和分册名识别")
    path = args.record
    if args.action == "copy":
        require(path.suffix.lower() in (".docx", ".md", ".txt", ".pdf") and not path.is_symlink(),
                "请提供 DOCX、MD、TXT 或 PDF 成稿")
        body, extra = extract(path)
        lines = [(loc, compact(txt)) for loc, txt in body]
        require(any(txt for _, txt in lines), path.name+" 无可提取正文，须另核原图")
        issues = list(copy_issues(path.name, lines, extra, commercial=args.commercial))
        if path.suffix.lower() == ".pdf":
            issues.extend(f"{path.name} {loc} 无可提取文字，核图" for loc, txt in lines if not txt)
        for issue in issues:
            print(issue)
        print(f"文案初筛提示 {len(issues)} 项。仅核可提取文字，须人工对照原文，不代替清单检查。")
        return int(bool(issues))
    if args.action == "rhythm":
        require(path.suffix.lower() in (".docx", ".md", ".txt") and not path.is_symlink(),
                "请提供可识别标题和段落的 DOCX、MD 或 TXT，不能用分页行数代替章节长度")
        paragraphs = []
        extract(path, paragraphs=paragraphs)
        count, hits = rhythm(path.name, paragraphs)
        print(f"识别 {count} 个标题，编辑提示 {hits} 组。仅作内部复读线索，标题缺失时请人工核对。")
        return 0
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
