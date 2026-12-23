"""Rebuild the release checklist and the anonymous download from the public tree."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT/"plugins/aoyi-bid"
SKILL = PLUGIN/"skills/aoyi-media-bid"
DIST = ROOT/"dist"
FILES = SKILL/"scripts/files.json"
RENDERER = "scripts/render_views.mjs"
V52_REQUIRED = {"references/schedule.md", "scripts/changeover.py", "references/creative.md"}
V5_REQUIRED = {
    "scripts/" + name + ".py" for name in (
        "propagation", "communication", "ima_reader", "interfaces", "investment",
        "proposal", "rehearsal", "reading", "svg_review", "visuals", "pages",
    )
} | {"references/" + name + ".md" for name in (
    "propagation", "interaction", "editing", "investment", "art-direction",
    "campaign", "rehearsal", "reading", "visuals",
)}
V41_FILES = {'scripts/decisions.py', 'references/collaboration.md'}
V4_FILES = {
    'scripts/workbench.py',
    'scripts/portfolio.py',
    'scripts/manuscript.py',
    'scripts/commercial.py',
    'scripts/panel.py',
    'scripts/outcomes.py',
    'references/workbench.md',
    'references/portfolio.md',
    'references/manuscript.md',
    'references/commercial.md',
    'references/panel.md',
    'references/outcomes.md',
    'references/context/agriculture.md',
    'references/context/education.md',
}

SCENE_FILES = {RENDERER, "scripts/review_scene.py", "references/scene-review.md",
               "references/spatial-art.md"}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh",action="store_true",help="refresh manifest after reviewing edits")
    parser.add_argument("--check",action="store_true",help="check only")
    args=parser.parse_args()
    version=json.loads((PLUGIN/".codex-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",version):
        raise SystemExit("Invalid release number")
    number = tuple(map(int, version.split(".")))
    spatial = number >= (3, 3, 0)
    content={}
    for p in sorted(SKILL.rglob("*")):
        if p.is_symlink():
            raise SystemExit("Links are excluded from packages")
        if not p.is_file() or p==FILES or "__pycache__" in p.parts:
            continue
        key=p.relative_to(SKILL).as_posix()
        if not (spatial and key == RENDERER) and not re.fullmatch(
                r"(SKILL\.md|LICENSE\.md|agents/openai\.yaml|references/(?:[a-z-]+/)?[a-z0-9-]+\.md|scripts/[a-z_]+\.py)",key):
            raise SystemExit("Unexpected path "+key)
        buf=p.read_bytes()
        if b"\r" in buf or b"/Users/" in buf or b"file://" in buf:
            raise SystemExit("Line endings or local paths in "+key)
        content[key]=buf
    if number >= (6, 1, 0) and not {"scripts/director.py", "scripts/film_check.py", "references/director.md"}.issubset(content):
        raise SystemExit("Missing film direction, approval or video verification files")
    if number >= (6, 0, 0) and not {"scripts/capabilities.py", "scripts/registry.py", "references/capabilities.md"}.issubset(content):
        raise SystemExit("Missing capability registry, guidance or acceptance checks")
    if number >= (5, 2, 2) and not {"scripts/deliverables.py", "references/deliverables.md"}.issubset(content):
        raise SystemExit("Missing deliverables checks")
    if number >= (5, 2, 0) and not V52_REQUIRED.issubset(content):
        raise SystemExit("Missing scheduling or creative review files")
    if number >= (5, 1, 0) and not V5_REQUIRED.issubset(content):
        raise SystemExit("Missing v5 files: " + ", ".join(sorted(V5_REQUIRED.difference(content))))
    if number >= (4, 1, 0) and not V41_FILES.issubset(content):
        raise SystemExit('Missing collaboration files: ' + ', '.join(sorted(V41_FILES.difference(content))))
    if number >= (4, 0, 0) and not V4_FILES.issubset(content):
        raise SystemExit('Missing v4 files: ' + ', '.join(sorted(V4_FILES.difference(content))))

    if spatial and not SCENE_FILES.issubset(content):
        raise SystemExit("Missing scene files: " + ", ".join(sorted(SCENE_FILES.difference(content))))
    if ('version: "'+version+'"') not in content["SKILL.md"].decode():
        raise SystemExit("Metadata out of sync")
    if content["LICENSE.md"]!=(ROOT/"LICENSE").read_bytes():
        raise SystemExit("License mismatch")
    manifest=dict(name=SKILL.name,version=version,sha256={k:digest(d) for k,d in content.items()})
    if args.refresh:
        FILES.write_bytes((json.dumps(manifest,indent=2,sort_keys=True)+"\n").encode())
    if json.loads(FILES.read_text(encoding="utf-8"))!=manifest:
        raise SystemExit("Manifest mismatch, review changes first.")
    content["scripts/files.json"]=FILES.read_bytes()
    print("Checked",len(content),"skill files, version",version)
    if args.check:
        return
    package={SKILL.name+"/"+k:b for k,b in content.items()}
    for dst,src in (("LICENSE","LICENSE"),("README.md","docs/install.md"),("quickstart.pdf","docs/quickstart.pdf")):
        package[dst]=(ROOT/src).read_bytes()
    DIST.mkdir(exist_ok=True)
    path=DIST/"aoyi-media-bid.zip"
    with ZipFile(path,"w")as z:
        for name,data in sorted(package.items()):
            info=ZipInfo(name)
            info.external_attr=0o100644<<16
            info.compress_type=ZIP_DEFLATED
            z.writestr(info,data)
    with ZipFile(path)as z:
        if z.testzip() is not None or any(z.read(n)!=v for n,v in package.items()):
            raise SystemExit("Archive verification failed")
    (DIST/"quickstart.pdf").write_bytes(package["quickstart.pdf"])
    sums="".join(digest(p.read_bytes())+"  "+p.name+"\n"for p in (path,DIST/"quickstart.pdf"))
    (DIST/"SHA256SUMS").write_bytes(sums.encode())
    print(sums)
if __name__=="__main__":
    main()
