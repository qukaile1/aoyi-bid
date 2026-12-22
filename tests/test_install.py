"""Exercise the standalone installer in an isolated local profile. Requires only Python."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

NAME = 'aoyi-media-bid'
SRC = Path(__file__).resolve().parents[1] / 'plugins' / 'aoyi-bid' / 'skills' / NAME
SCRIPT = 'scripts/setup_skill.py'
MANIFEST = 'scripts/files.json'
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

SCENE_FILES = ('scripts/render_views.mjs', 'scripts/review_scene.py',
               'references/scene-review.md', 'references/spatial-art.md')


def tree(root):
    return {f.relative_to(root).as_posix(): f.read_bytes() for f in root.rglob('*') if f.is_file()}


class TestInstall(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix='测试 安装 ')
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.src = self.root / '解压文件' / NAME
        self.home = self.root / '自定义 Codex'
        self.dest = self.home / 'skills' / NAME
        self.env = dict(os.environ, CODEX_HOME=str(self.home), PYTHONIOENCODING='ascii')
        index = json.loads((SRC / MANIFEST).read_text(encoding='utf-8'))
        self.version = index['version']
        for rel in list(index['sha256']) + [MANIFEST]:
            (self.src / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SRC / rel, self.src / rel)

    def cli(self, *args, fail=False):
        result = subprocess.run([sys.executable, '-B', '-S', str(self.src / SCRIPT), *args],
                                cwd=self.root, env=self.env, capture_output=True, encoding='utf-8')
        msg = result.stdout + result.stderr
        self.assertEqual(result.returncode != 0, fail, msg)
        return msg

    def old(self, version='3.1.1'):
        shutil.copytree(self.src, self.dest)
        path = self.dest / MANIFEST
        index = json.loads(path.read_text(encoding='utf-8'))
        index['version'] = version
        if version.startswith(('3.', '4.0.')):
            for rel in V41_FILES:
                (self.dest / rel).unlink()
                del index['sha256'][rel]
        if version.startswith('3.'):
            for rel in V4_FILES:
                (self.dest / rel).unlink()
                del index['sha256'][rel]

        if version.startswith(('3.1.', '3.2.')):
            removed = list(SCENE_FILES)
            if version.startswith('3.1.'):
                removed.append('scripts/check_update.py')
            for rel in removed:
                (self.dest / rel).unlink()
                del index['sha256'][rel]
        for rel in ('SKILL.md', SCRIPT):
            p = self.dest / rel
            p.write_bytes(p.read_bytes().replace(self.version.encode(), version.encode()))
            index['sha256'][rel] = hashlib.sha256(p.read_bytes()).hexdigest()
        path.write_bytes(json.dumps(index).encode())

    def test_check_first_install_and_conflicts(self):
        self.cli()
        self.assertFalse(self.home.exists())
        expected = tree(self.src)
        (self.src / 'note.txt').write_bytes(b'do not copy')
        self.cli('--install')
        self.assertEqual(tree(self.dest), expected)
        self.assertIn('无需重复安装', self.cli('--upgrade'))
        (self.dest / 'SKILL.md').write_bytes(b'my changes')
        for flag in ('--install', '--upgrade'):
            self.cli(flag, fail=True)
            self.assertEqual((self.dest / 'SKILL.md').read_bytes(), b'my changes')

    def test_upgrade_and_backup(self):
        self.old()
        original = tree(self.dest)
        self.cli('--install', fail=True)
        self.cli('--upgrade')
        backups = list((self.home / 'skill-backups').glob('*/' + NAME))
        self.assertEqual(len(backups), 1)
        self.assertEqual(tree(backups[0]), original)
        self.assertEqual(tree(self.dest), tree(self.src))

    def test_upgrade_from_330_retains_old_and_installs_v4(self):
        self.old('3.3.0')
        old = tree(self.dest)
        self.assertTrue(set(SCENE_FILES).issubset(old))
        self.assertTrue(V4_FILES.isdisjoint(old))
        self.cli('--upgrade')
        [backup] = (self.home / 'skill-backups').glob('*/' + NAME)
        self.assertEqual(tree(backup), old)
        self.assertTrue(V4_FILES.issubset(tree(self.dest)))

    def test_upgrade_from_400_adds_collaboration_and_preserves_backup(self):
        self.old('4.0.0')
        old = tree(self.dest)
        self.assertTrue(V4_FILES.issubset(old))
        self.assertTrue(V41_FILES.isdisjoint(old))
        self.cli('--upgrade')
        [backup] = (self.home / 'skill-backups').glob('*/' + NAME)
        self.assertEqual(tree(backup), old)
        self.assertEqual(tree(self.dest), tree(self.src))
        self.assertTrue(V41_FILES.issubset(tree(self.dest)))
        self.assertIn('无需重复安装', self.cli('--upgrade'))

    def test_local_400_edits_prevent_upgrade(self):
        self.old('4.0.0')
        (self.dest / 'scripts/workbench.py').write_bytes(b'local changes')
        old = tree(self.dest)
        self.assertIn('文件版本不符', self.cli('--upgrade', fail=True))
        self.assertEqual(tree(self.dest), old)
        self.assertFalse((self.home / 'skill-backups').exists())

    def test_v4_core_required(self):
        p = self.src / MANIFEST
        original = p.read_bytes()
        for name in sorted(V4_FILES | V41_FILES):
            data = json.loads(original)
            del data['sha256'][name]
            p.write_bytes(json.dumps(data).encode())
            self.assertIn('文件清单不完整', self.cli('--install', fail=True))
        self.assertFalse(self.dest.exists())

    def test_upgrade_from_320_without_scene_tools(self):
        self.old('3.2.0')
        original = tree(self.dest)
        self.assertIn('scripts/check_update.py', original)
        self.assertTrue(set(SCENE_FILES).isdisjoint(original))
        self.cli('--upgrade')
        [backup] = (self.home / 'skill-backups').glob('*/' + NAME)
        self.assertEqual(tree(backup), original)
        self.assertEqual(tree(self.dest), tree(self.src))
        self.assertTrue(set(SCENE_FILES).issubset(tree(self.dest)))

    def test_missing_or_modified_required_files_preserve_previous_install(self):
        self.old('4.0.0')
        old = tree(self.dest)
        path = self.src / MANIFEST
        data = path.read_bytes()
        for name in sorted(set(SCENE_FILES) | V41_FILES):
            with self.subTest(name=name):
                target = self.src / name
                original = target.read_bytes()
                target.write_bytes(original + b' ')
                self.assertIn('文件版本不符', self.cli('--upgrade', fail=True))
                target.unlink()
                self.assertIn('文件缺失', self.cli('--upgrade', fail=True))
                index = json.loads(data)
                del index['sha256'][name]
                path.write_bytes(json.dumps(index).encode())
                self.assertIn('文件清单不完整', self.cli('--upgrade', fail=True))
                path.write_bytes(data)
                target.write_bytes(original)
        self.assertEqual(tree(self.dest), old)
        self.assertFalse((self.home / 'skill-backups').exists())

    def test_only_one_javascript_entry(self):
        path = self.src / MANIFEST
        data = path.read_bytes()
        for name in ('scripts/another.mjs', 'references/render_views.mjs', 'scripts/render_views.js'):
            with self.subTest(name=name):
                (self.src / name).write_bytes(b'')
                index = json.loads(data)
                index['sha256'][name] = hashlib.sha256(b'').hexdigest()
                path.write_bytes(json.dumps(index).encode())
                self.assertIn('无法识别的文件名', self.cli('--install', fail=True))
        self.assertFalse(self.dest.exists())

    def test_prevent_downgrade_and_unknown_legacy(self):
        for version in ('9.0.0', '2.0.0', '3.1.0', '3.1-dev'):
            self.old(version)
            original = tree(self.dest)
            self.cli('--upgrade', fail=True)
            self.assertEqual(tree(self.dest), original)
            shutil.rmtree(self.dest)

    def test_extra_files_or_modified_old_version(self):
        self.old()
        note = self.dest / 'my-project.txt'
        note.write_bytes(b'local data')
        self.cli('--upgrade', fail=True)
        self.assertEqual(note.read_bytes(), b'local data')
        note.unlink()
        (self.dest / 'SKILL.md').write_bytes(b'do not overwrite')
        self.cli('--upgrade', fail=True)
        self.assertFalse((self.home / 'skill-backups').exists())

    def test_schedule_resources_required_for_new_version_only(self):
        self.old("5.1.2")
        before = tree(self.dest)
        manifest_path = self.src / MANIFEST
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        del data["sha256"]["scripts/changeover.py"]
        manifest_path.write_text(json.dumps(data), encoding="utf-8")
        self.assertIn("文件清单不完整", self.cli("--upgrade", fail=True))
        self.assertEqual(tree(self.dest), before)

    def test_bad_payload(self):
        self.old()
        original = tree(self.dest)
        card = self.src / 'scripts/check_update.py'
        card.write_bytes(b'modified')
        self.cli('--upgrade', fail=True)
        card.unlink()
        self.cli('--upgrade', fail=True)
        self.assertEqual(tree(self.dest), original)

    def test_linked_destination(self):
        self.home.mkdir()
        try:
            (self.home / 'skills').symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest('symlinks unavailable')
        self.cli('--upgrade', fail=True)
        self.assertFalse((self.root / NAME).exists())

    def test_restore_on_verification_failure(self):
        self.old()
        original = tree(self.dest)
        spec = importlib.util.spec_from_file_location('test_setup', self.src / SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        verify = mod.verify

        def fail_after_rename(folder, files, version):
            if folder == self.dest and tree(folder) == tree(self.src):
                raise OSError('injected failure after replacement')
            verify(folder, files, version)

        with patch.dict(os.environ, self.env), patch.object(mod, 'verify', fail_after_rename):
            with self.assertRaisesRegex(OSError, 'injected failure'):
                mod.install(mod.manifest(self.src)[1], upgrade=True)
        self.assertEqual(tree(self.dest), original)


if __name__ == '__main__':
    unittest.main()
