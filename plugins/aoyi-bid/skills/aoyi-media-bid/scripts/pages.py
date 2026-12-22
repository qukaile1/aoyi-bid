"""按当前 PDF 内容共享逐页正文和属性。仅联合预审的子进程可用本轮临时目录。"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import unicodedata

_cache = None


def compact(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def locate(lines, words):
    """输入按物理页压去空白的文本。每个页位只报一次，绝不跳过中间页。"""
    needle = compact(words)
    if not needle:
        return []
    edge = len(needle) - 1
    matches = []
    for n, line in enumerate(lines, 1):
        if needle in line:
            matches.append((n, n))
        # 两侧各少取一字，匹配必然跨越这条页界。
        if edge and n < len(lines) and needle in line[-edge:] + lines[n][:edge]:
            matches.append((n, n + 1))
    return matches


def extract_pdf(path, expected=None):
    with path.open("rb") as stream:
        cache = None
        if _cache is not None or expected is not None:
            h = hashlib.sha256()
            for part in iter(lambda: stream.read(1 << 20), b""):
                h.update(part)
            sha = h.hexdigest()
            if expected is not None and expected != sha:
                raise ValueError("成册稿已更换或串包 " + path.name)
            if _cache is not None:
                cache = _cache / (sha + ".json")
            stream.seek(0)
        if cache is not None and cache.exists():
            if cache.is_symlink() or not cache.is_file():
                raise ValueError("联合复核临时文件异常")
            with cache.open(encoding="utf-8") as src:
                rows, meta = json.load(src)
            return rows, meta
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ValueError("读取 PDF 需 pypdf，可另用经核对的 Word 稿初筛") from exc
        try:
            reader = PdfReader(stream)
            rows = [page.extract_text() or "" for page in reader.pages]
            meta = [[f"属性{k}", str(v)] for k, v in (reader.metadata or {}).items()]
        except Exception as exc:
            raise ValueError("无法读取 " + path.name + "，请核对 PDF 和访问权限") from exc
    if cache is not None:
        with cache.open("x", encoding="utf-8") as out:
            json.dump([rows, meta], out, ensure_ascii=False)
    return rows, meta


if __name__ == "__main__":
    # 只由 workbench 在一次 audit 内串行调用。目录经父进程的标准输入传入，
    # 独立脚本不接受环境变量、清单或历史缓存。保留各脚本原有命令行和退出码。
    import runpy

    if len(sys.argv) < 2 or sys.argv[1] not in ("manuscript", "propagation", "review_bid"):
        sys.exit("请从 workbench.py audit 运行联合复核")
    os.umask(0o077)
    try:
        _cache = Path(json.load(sys.stdin))
    except (ValueError, TypeError):
        sys.exit("请从 workbench.py audit 运行联合复核")
    if (not _cache.is_absolute() or not _cache.is_dir() or _cache.is_symlink()
            or (os.name == "posix" and (_cache.stat().st_mode & 0o077 or _cache.stat().st_uid != os.getuid()))):
        sys.exit("联合复核目录无效")
    sys.modules["pages"] = sys.modules[__name__]
    sys.argv.pop(0)
    runpy.run_path(str(Path(__file__).with_name(sys.argv[0] + ".py")), run_name="__main__")
