#!/usr/bin/env python3
"""Check or explicitly install a standalone copy. No network access or plugin changes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

VERSION = '6.1.0'
V52_FILES = {'references/schedule.md', 'scripts/changeover.py', 'references/creative.md'}
V51_FILES = {'scripts/pages.py', 'references/select.md', 'references/workbench.md'}
V501_FILES = {'scripts/svg_review.py','scripts/visuals.py','references/visuals.md'}
V5_FILES = {
    'scripts/investment.py',
    'scripts/proposal.py',
    'scripts/rehearsal.py',
    'scripts/reading.py',
    'references/investment.md',
    'references/art-direction.md',
    'references/campaign.md',
    'references/rehearsal.md',
    'references/reading.md',
}
V43_FILES = {'scripts/interfaces.py', 'references/interaction.md', 'references/editing.md'}
V42_FILES = {'scripts/propagation.py', 'scripts/communication.py', 'scripts/ima_reader.py', 'references/propagation.md'}
NAME = 'aoyi-media-bid'
SOURCE = Path(__file__).resolve().parents[1]
MANIFEST = 'scripts/files.json'
# Original standalone package predates the public repository.
LEGACY = '3faa8b7f90cd70046fd5307b1dab297da2b95263b0e5e5abf9abb40e663dff42'
REQUIRED = {'SKILL.md', 'agents/openai.yaml', 'references/select.md',
            'references/modeling.md', 'references/volume.md', 'references/scoring.md',
            'references/official.md', 'scripts/route.py', 'scripts/setup_skill.py',
            'scripts/check_glb.py', 'scripts/review_bid.py', 'scripts/official_word.py',
            'scripts/check_layout.py'}
RENDERER = 'scripts/render_views.mjs'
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

SCENE_FILES = {RENDERER, 'scripts/review_scene.py', 'references/scene-review.md',
               'references/spatial-art.md'}


def version_number(value):
    if not isinstance(value, str) or not re.fullmatch(r'(?:0|[1-9][0-9]{0,7})(?:\.(?:0|[1-9][0-9]{0,7})){2}', value):
        raise ValueError('版本号无效')
    return tuple(map(int, value.split('.')))


def linked(path):
    # resolve also detects directory junctions on Windows.
    return path.is_symlink() or path.resolve() != path.absolute()


def read_file(folder, name):
    path = folder / name
    if not path.is_file() or linked(path):
        raise ValueError('文件缺失或为链接 ' + name)
    return path.read_bytes()


def manifest(folder, current=True):
    raw = read_file(folder, MANIFEST)
    data = json.loads(raw.decode('utf-8'))
    version = data['version']
    number = version_number(version)
    if data.get('name') != NAME or (current and version != VERSION):
        raise ValueError('技能名称或版本不符')
    digest = hashlib.sha256(raw).hexdigest()
    if not current:
        if number < (3, 1, 0) or number >= version_number(VERSION):
            raise ValueError('版本过旧、同版有修改或已安装更高版本')
        if number == (3, 1, 0) and digest != LEGACY:
            raise ValueError('旧版清单与已知 V3.1.0 发行版不符')
    files = data['sha256']
    required = REQUIRED | ({'scripts/check_update.py'} if number >= (3, 2, 0) else set())
    if number >= (3, 3, 0):
        required.update(SCENE_FILES)
    if number >= (4, 0, 0):
        required.update(V4_FILES)
    if number >= (4, 1, 0):
        required.update(V41_FILES)
    if number >= (4, 2, 0):
        required.update(V42_FILES)
    if number >= (4, 3, 0):
        required.update(V43_FILES)
    if number >= (5, 0, 0):
        required.update(V5_FILES)
    if number >= (5, 0, 1):
        required.update(V501_FILES)
    if number >= (5, 1, 0):
        required.update(V51_FILES)
    if number >= (5, 2, 0):
        required.update(V52_FILES)
    if number >= (5, 2, 2):
        required.update({'scripts/deliverables.py', 'references/deliverables.md'})
    if number >= (6, 0, 0):
        required.update({'scripts/capabilities.py', 'scripts/registry.py', 'references/capabilities.md'})
    if number >= (6, 1, 0):
        required.update({'scripts/director.py', 'scripts/film_check.py', 'references/director.md'})
    if not isinstance(files, dict) or not required.issubset(files):
        raise ValueError('文件清单不完整')
    if len({name.lower() for name in files}) != len(files):
        raise ValueError('清单有重名文件')
    for name, value in files.items():
        if not (number >= (3, 3, 0) and name == RENDERER) and not re.fullmatch(
                r'[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*\.(?:md|yaml|py)', name):
            raise ValueError('无法识别的文件名')
        if not isinstance(value, str) or not re.fullmatch('[a-f0-9]{64}', value):
            raise ValueError('校验信息不全')
    files[MANIFEST] = digest
    return version, files


def verify(folder, files, version):
    if linked(folder) or not folder.is_dir():
        raise ValueError('技能路径异常')
    for name, expected in files.items():
        if hashlib.sha256(read_file(folder, name)).hexdigest() != expected:
            raise ValueError('文件版本不符或被修改 ' + name)
    header = (folder / 'SKILL.md').read_text(encoding='utf-8-sig').split('---', 2)
    if (len(header) != 3 or not re.search(r'^name:[ \t]*' + NAME + r'[ \t]*$', header[1], re.M)
            or not re.search(r"""^[ \t]*version:[ \t]*["']?""" + re.escape(version) + r"""["']?[ \t]*$""", header[1], re.M)):
        raise ValueError('SKILL.md 名称或版本与清单不符')


def check_old(folder, files, version):
    verify(folder, files, version)
    dirs = {str(p) for name in files for p in Path(name).parents}
    for root, subdirs, names in os.walk(folder, onerror=raise_io):
        for part in subdirs + names:
            path = Path(root) / part
            rel = path.relative_to(folder)
            if linked(path):
                raise ValueError('旧目录内含链接 ' + str(rel))
            # Finder metadata and Python bytecode remain in the backup.
            if part in subdirs:
                allowed = str(rel) in dirs or part == '__pycache__'
            else:
                allowed = (rel.as_posix() in files or part in ('.DS_Store', 'Thumbs.db') or
                           (rel.parent.name == '__pycache__' and rel.suffix == '.pyc'))
            if not allowed:
                raise ValueError('旧目录有清单以外的内容 ' + str(rel))


def raise_io(error):
    raise error


def put_new(staged, dest, files, backup=None):
    if dest.exists() or linked(dest):
        raise ValueError('安装位置发生变化，未覆盖')
    staged.rename(dest)
    try:
        verify(dest, files, VERSION)
    except BaseException:
        # Preserve a failed upgrade away from the active skill directory.
        dest.rename(backup.parent / 'failed-install' if backup else staged)
        raise


def install(files, upgrade=False):
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex').expanduser()
    if not home.is_absolute():
        raise ValueError('CODEX_HOME 应为绝对路径')
    home = home.resolve()
    parent = home / 'skills'
    dest = parent / NAME
    backups = home / 'skill-backups'
    if (linked(parent) or linked(dest) or linked(backups)
            or '/plugins/cache/' in (home.as_posix().lower() + '/')):
        raise ValueError('不写入插件缓存、符号链接或重定向目录')
    old = None
    if dest.exists():
        try:
            verify(dest, files, VERSION)
        except (ValueError, OSError) as exc:
            if not upgrade:
                raise ValueError('已有不同版本或本地改动，未覆盖。升级独立安装版可用 --upgrade。') from exc
            old = manifest(dest, current=False)
            check_old(dest, old[1], old[0])
        else:
            print('已安装相同版本，无需重复安装。', dest)
            return
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.aoyi-', dir=str(home)) as work:
        staged = Path(work).resolve() / NAME
        for rel in files:
            target = staged / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / rel, target)
        verify(staged, files, VERSION)
        if old:
            backups.mkdir(exist_ok=True)
            backup = Path(tempfile.mkdtemp(prefix=NAME + '-' + old[0] + '-', dir=str(backups))) / NAME
            print('旧版备份位置', backup, flush=True)
            print('手动恢复时先把当前技能移到技能目录外，再把备份放回', dest, flush=True)
            dest.rename(backup)
            try:
                check_old(backup, old[1], old[0])
                put_new(staged, dest, files, backup)
            except BaseException as exc:
                if dest.exists() or linked(dest):
                    raise ValueError('安装位置已改变，旧版仍在备份目录，请人工核对。') from exc
                backup.rename(dest)
                print('升级失败，已恢复旧版。', file=sys.stderr)
                raise
        else:
            put_new(staged, dest, files)
    print('安装并复核通过。', dest)
    print('请在 Codex 新会话中附采购文件，输入「$aoyi-media-bid 帮我看看」。')


def main():
    parser = argparse.ArgumentParser(description='默认只检查本地包。升级时从新版解压目录运行，不联网。')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--install', action='store_true', help='全新安装独立版，不覆盖旧版。')
    group.add_argument('--upgrade', action='store_true', help='备份并升级完整的旧独立版，未安装则新装。')
    args = parser.parse_args()
    version, files = manifest(SOURCE)
    verify(SOURCE, files, version)
    print('奥意传媒标书助手 v' + VERSION, '完整性检查通过，共', len(files), '个文件。')
    if args.install or args.upgrade:
        install(files, args.upgrade)


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as exc:
        sys.exit('检查或安装未完成。' + str(exc))
