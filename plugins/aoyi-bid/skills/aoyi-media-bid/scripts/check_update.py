#!/usr/bin/env python3
"""Check only the latest stable release on the official public GitHub repository.
Standard library only. No project arguments, git, credentials, writes or downloads of code.
"""
import argparse
import json
import os
from pathlib import Path
import queue
import re
import sys
import threading
from urllib import request, error

REPO = "qukaile1/aoyi-bid"
BASE = "https://github.com/" + REPO + "/releases/"
API = "https://api.github.com/repos/" + REPO + "/releases/latest"
MANIFEST = Path(__file__).resolve().parent / "files.json"
SEMVER = r"(?:0|[1-9][0-9]{0,7})(?:\.(?:0|[1-9][0-9]{0,7})){2}"


def numbers(text):
    if not isinstance(text, str) or not re.fullmatch(SEMVER, text):
        raise ValueError("invalid version")
    return tuple(int(i) for i in text.split("."))


def installed():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if data.get("name") != "aoyi-media-bid":
        raise ValueError("unexpected manifest")
    numbers(data["version"])
    return data["version"]


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def latest():
    client = request.build_opener(NoRedirect())
    # No authorization, local path, user identity, project info or installed version in the request.
    headers = {"User-Agent": "aoyi-bid-check", "Accept": "application/vnd.github+json"}
    try:
        with client.open(request.Request(API, headers=headers), timeout=3) as response:
            raw = response.read(131073)
            if len(raw) > 131072:
                raise ValueError()
            obj = json.loads(raw)
            if (not isinstance(obj, dict) or obj.get("draft") is not False or
                    obj.get("prerelease") is not False):
                raise ValueError()
            tag = obj.get("tag_name")
            if not isinstance(tag, str) or not tag.startswith("v"):
                raise ValueError()
            numbers(tag[1:])
            return tag[1:]
    except (OSError, ValueError):
        # GitHub sometimes rate-limits the unauthenticated API. Read a HEAD redirect
        # without following it or accepting any other URL/host.
        try:
            target = request.Request(BASE + "latest", method="HEAD",
                                     headers={"User-Agent": "aoyi-bid-check"})
            with client.open(target, timeout=3):
                raise ValueError()
        except error.HTTPError as exc:
            location = exc.headers.get("Location", "")
            exc.close()
            if exc.code not in (301,302,303,307,308) or not location.startswith(BASE + "tag/v"):
                raise ValueError() from None
            version = location[len(BASE + "tag/v"):]
            numbers(version)
            return version


def probe(offline=False, timeout=7):
    try:
        local = installed()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"status": "invalid_local", "message": "版本清单异常，请核对安装。未联网。"}
    base = {"installed": local}
    if offline:
        return dict(base, status="offline", message=f"已按离线设置跳过检查，沿用 v{local}。")
    result = queue.Queue(maxsize=1)

    def read():
        try:
            value = latest()
            numbers(value)
        except Exception:
            value = None
        result.put(value)

    # Bound total wall time even on slow DNS and proxies.
    threading.Thread(target=read, daemon=True).start()
    try:
        remote = result.get(timeout=timeout)
    except queue.Empty:
        remote = None
    if not remote:
        return dict(base, status="unavailable", message=f"未能核实最新版本，继续使用 v{local}。")
    base["latest"] = remote
    if numbers(remote) > numbers(local):
        return dict(base, status="update_available", url=BASE+"tag/v"+remote,
                    message=f"当前 v{local}，发现 v{remote}。本次沿用当前版本。可在下一次任务前升级。")
    if numbers(remote) < numbers(local):
        return dict(base, status="ahead", message=f"本机 v{local} 高于公开版 v{remote}，不降级。")
    return dict(base, status="current", message=f"v{local} 与最新公开版一致。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="本次禁止联网")
    parser.add_argument("--json", action="store_true", help="输出供 Codex 使用的状态")
    args = parser.parse_args()
    offline = args.offline or os.getenv("AOYI_BID_OFFLINE", "").lower() in {"1","true","yes"}
    data = probe(offline)
    if args.json:
        print(json.dumps(data, ensure_ascii=True))
    else:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(data["message"])
        if "url" in data:
            print(data["url"])
    return int(data["status"] == "invalid_local")


if __name__ == "__main__":
    sys.exit(main())
