"""Read selected AI-zone text topics. No project strings, originals or writes on the wire."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import urllib.request as http
from urllib.parse import urlsplit

KB = os.environ.get("AOYI_BID_KB", "").strip()
ZONE = os.environ.get("AOYI_BID_ZONE", "").strip()
METHOD = os.environ.get("AOYI_BID_METHOD", "").strip()
MD = frozenset("06A 06D 06C 04A 05D 07A 08A".split())
TXT = frozenset("04 05B 06B 08 12".split())
MAX_BYTES = 4 * 1024 * 1024


class Stop(Exception):
    """Operator-safe message without request details."""


class _Ambiguous(Stop):
    """Multiple exact matches prevent safe routing."""


def _cli(ima_dir):
    home = Path.home()
    roots = [home / ".codex", home / ".agents"]
    if os.getenv("CODEX_HOME"):
        roots.insert(0, Path(os.environ["CODEX_HOME"]))
    dirs = [root / "skills" / "ima-skill" for root in roots]
    if os.getenv("IMA_SKILL_DIR"):
        dirs.insert(0, Path(os.environ["IMA_SKILL_DIR"]).expanduser())
    for folder in dirs:
        if not folder.is_absolute() or (
            ima_dir and folder.resolve() != Path(ima_dir).expanduser().resolve()
        ):
            continue
        script = folder / "ima_api.cjs"
        if script.is_file() and not script.is_symlink():
            return script.resolve()
    raise Stop("未找到已安装的 ima-skill，请核对技能目录。")


def _api(cli, method, **params):
    if method not in ("search_knowledge_base", "get_knowledge_list", "get_media_info"):
        raise Stop("只支持查询。")
    node = shutil.which("node")
    if not node or not Path(node).is_absolute():
        raise Stop("未找到 Node.js，请核对运行环境。")
    env = dict(os.environ, IMA_BASE_URL="https://ima.qq.com")
    r = subprocess.run(
        [node, str(cli), "openapi/wiki/v1/" + method, json.dumps(params)],
        env=env,
        cwd=cli.parent,
        capture_output=True,
        timeout=50,
    )
    resp = json.loads(r.stderr if r.returncode else r.stdout)
    if r.returncode or resp.get("code") != 0:
        msg = str(resp.get("msg") or "请求未成功。")
        for key in ("knowledge_base_id", "folder_id", "media_id", "cursor"):
            if params.get(key):
                msg = msg.replace(params[key], "[隐藏]")
        if re.search(r"(?i)://|[/\\]|token|authorization|apikey|[a-z0-9_-]{18,}", msg):
            msg = "请核对 IMA 权限、凭证配置或版本。"
        code = resp.get("code")
        raise Stop("IMA %s %s" % (code if isinstance(code, int) else "", msg[:160]))
    return resp["data"]


def _rows(cli, method, field, **params):
    cursor, seen = "", set()
    while True:
        data = _api(cli, method, cursor=cursor, **params)
        yield from data[field]
        if data.get("is_end") is True:
            return
        cursor = data.get("next_cursor")
        if not cursor or cursor in seen:
            raise Stop("IMA 分页不完整，未作唯一性判断。")
        seen.add(cursor)


def _one(matches, label):
    if len(matches) > 1:
        raise _Ambiguous(label + "有重名，须核对。")
    if not matches:
        raise Stop(label + "不可见，请核对名称与权限。")
    return matches[0]


def _catalog(cli, methods):
    values = _rows(cli, "search_knowledge_base", "info_list", query=KB, limit=20)
    kb = _one(
        [x.get("kb_id") or x.get("id") for x in values if (x.get("kb_name") or x.get("name")) == KB],
        "知识库",
    )
    if not kb:
        raise Stop("IMA 知识库定位缺失。")

    def listing(folder=None):
        args = {"knowledge_base_id": kb, "limit": 50}
        if folder:
            args["folder_id"] = folder
        rows = list(_rows(cli, "get_knowledge_list", "knowledge_list", **args))
        if any(x.get("parent_folder_id") != (folder or kb) or not x.get("media_id") for x in rows):
            raise Stop("IMA 列表与目标目录不一致。")
        return rows

    def children(rows, title):
        return listing(
            _one(
                [x["media_id"] for x in rows if x["title"] == title and x["media_type"] == 99],
                "目录" + title,
            )
        )

    root = children(listing(), ZONE)
    groups = [([ZONE], root)]
    if methods:
        groups.append(([ZONE, METHOD], children(root, METHOD)))
    for path, rows in groups:
        for x in rows:
            key = hashlib.sha256((kb + "\0" + x["media_id"]).encode()).hexdigest()[:24]
            yield dict(x, key=key, folders=path)


def _json(path):
    path = Path(path)
    if not path.is_absolute() or path.is_symlink():
        raise Stop("请指定治理批次的绝对路径。")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _mirror(path):
    data = _json(Path(path).expanduser())
    if "current" in data:
        data = _json(data["current"])
    inventory = _json(data["current_inventory"])
    if data["kb"] != KB or inventory["kb"] != KB:
        raise Stop("副本知识库不匹配。")
    data["_topics"] = None
    return data, inventory["items"]


def _choose(rows, code):
    path = [ZONE, METHOD] if code in MD else [ZONE]
    candidates = [x for x in rows if x["folders"] == path and x["title"].split(maxsplit=1)[:1] == [code]]
    if not candidates:
        return None, "missing"
    if len(candidates) != 1:
        return None, "ambiguous"
    row = candidates[0]
    kind, suffix = (7, ".md") if code in MD else (13, ".txt")
    name = row["title"]
    if (
        row["media_type"] != kind
        or not name.lower().endswith(suffix)
        or re.search(r"[\x00-\x1f/\\:]", name)
        or not re.fullmatch("[0-9a-f]{24}", row["key"])
    ):
        return None, "unavailable"
    return row, ""


def _local(data, code, row):
    md = code in MD
    name = row["title"]
    root = Path(data["method_texts" if md else "线上文本本地版"])
    receipts = Path(data["method_receipts" if md else "receipts"])
    source = root / name
    receipt = _json(receipts / name)
    if (
        not root.is_absolute()
        or source.is_symlink()
        or not source.is_file()
        or receipt["title"] != name
        or receipt["key"] != row["key"]
        or not 0 < source.stat().st_size == receipt["size"] <= MAX_BYTES
    ):
        raise Stop("副本与发布记录不一致。")
    if md:
        if data["_topics"] is None:
            data["_topics"] = _json(data["method_index"])["topics"]
        info = data["_topics"][code]
        if (
            any(info[k] != row[k] for k in ("title", "key", "media_type", "folders"))
            or info["sha256"] != receipt["sha256"]
            or Path(info["path"]) != source
        ):
            raise Stop("副本与专题索引不一致。")
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt["sha256"]:
        raise Stop("副本摘要已变化。")
    return raw


class _NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _download(cli, row):
    data = _api(cli, "get_media_info", media_id=row["media_id"])
    info = data.get("url_info") or {}
    url, headers = info.get("url", ""), info.get("headers") or {}
    loc = urlsplit(url)
    if (
        data.get("media_type", row["media_type"]) != row["media_type"]
        or loc.scheme != "https"
        or loc.username is not None
        or loc.port not in (None, 443)
        or not re.fullmatch(
            r"(?:(?:[a-z0-9-]+\.)+myqcloud|(?:[a-z0-9-]+\.)*ima\.qq)\.com", loc.hostname or ""
        )
        or any(k.lower().startswith(("ima-openapi-", "host", "proxy-", "cookie")) for k in headers)
    ):
        raise Stop("IMA 原文地址、类型或访问方式待核，请使用 IMA 客户端查看原文。")
    req = http.Request(url, headers=headers)
    with http.build_opener(_NoRedirect).open(req, timeout=45) as src:
        raw = src.read(MAX_BYTES + 1)
        if (
            src.status != 200
            or not 0 < len(raw) <= MAX_BYTES
            or int(src.headers.get("Content-Length", len(raw))) != len(raw)
            or "html" in src.headers.get("Content-Type", "").lower()
        ):
            raise Stop("IMA 原文响应异常，请使用 IMA 客户端查看原文。")
        return raw


def _result(status, detail, row=None, raw=None):
    body = raw.decode("utf-8-sig") if raw else ""
    if raw is not None and (
        not body.strip() or "\0" in body or re.match(r"(?i)\s*<(?:html|!doctype)", body)
    ):
        raise Stop("未读到有效文本，请使用 IMA 客户端查看原文。")
    return dict(
        status=status,
        title=row["title"] if row else "",
        detail=detail,
        text=body,
        sha256=hashlib.sha256(raw).hexdigest() if raw else "",
    )


def read_topics(codes, *, ima_dir=None, mirror=None, offline=False):
    """Explicit offline mode never calls IMA. A live denial never falls back to local copies."""
    codes = list(dict.fromkeys([codes] if isinstance(codes, str) else codes))
    active = [c for c in codes if c in MD or c in TXT]
    results = {c: _result("missing", "非已登记专题。") for c in codes if c not in active}
    if not active:
        return results
    try:
        if not KB or not ZONE or (MD.intersection(active) and not METHOD):
            raise Stop("未指定完整的授权知识库及目录，未查库或读取副本。")
        if offline and not mirror:
            raise Stop("离线时未指定获准副本。")
        cli = None if offline else _cli(ima_dir)
        listing = [] if offline else list(_catalog(cli, MD.intersection(active)))
        data, local = _mirror(mirror) if mirror else ({}, [])
        for code in active:
            row, reason = _choose(local if offline else listing, code)
            if reason:
                results[code] = _result(reason, "专题缺失、重名或类型不符，请核对。")
                continue
            saved, _ = _choose(local, code)
            if saved and saved["key"] == row["key"] and saved["title"] == row["title"]:
                raw = _local(data, code, saved)
                results[code] = _result(
                    "mirror_offline" if offline else "mirror_verified",
                    "离线发布副本，未查线上。"
                    if offline
                    else "已核线上目录、标识和本地发布摘要，未重下原文。",
                    row,
                    raw,
                )
            else:
                results[code] = _result("ima", "已从 IMA 读取原文。", row, _download(cli, row))
    except Exception as exc:
        message = (
            str(exc)
            if isinstance(exc, Stop)
            else "读取未完成，请核对连接、权限和批次，或在 IMA 客户端查原文。"
        )
        for code in active:
            if code not in results:
                status = "ambiguous" if isinstance(exc, _Ambiguous) else "unavailable"
                results[code] = _result(status, message)
    return results
