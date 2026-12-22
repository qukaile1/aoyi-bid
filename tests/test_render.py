"""Local scene routing and renderer preflight. No browser, samples or npm downloads."""
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'plugins/aoyi-bid/skills/aoyi-media-bid/scripts'
NODE = shutil.which('node')


class SpatialRouting(unittest.TestCase):
    def route(self, *args):
        return subprocess.check_output(
            [sys.executable, '-B', str(SCRIPTS / 'route.py'), *args], encoding='utf-8')

    def test_opt_in(self):
        for kind, mode in [('event', 'execute'), ('brand', 'strategy'), ('other', 'sample')]:
            args = ['--delivery', kind, '--mode', mode]
            self.assertNotIn('spatial-art.md', self.route(*args))
            result = self.route(*args, '--spatial')
            for name in ('modeling', 'spatial-art', 'scene-review'):
                self.assertIn('references/'+name+'.md', result)
            if mode == 'execute':
                self.assertNotIn('creative.md', result)


@unittest.skipUnless(NODE, 'Optional Node.js renderer')
class RenderPreflight(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.out = self.base/'proof'
        self.file = self.base/'example.glb'

    def error(self, expected, width='640'):
        result = subprocess.run([NODE, str(SCRIPTS/'render_views.mjs'), str(self.file),
                                 str(self.out), str(self.base/'missing'), width],
                                capture_output=True, encoding='utf-8')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(expected, result.stderr)
        self.assertNotIn('MODULE_NOT_FOUND', result.stderr)

    def header(self, **fields):
        data = dict(buffers=[{}], cameras=[{}])
        data.update(fields)
        buf = json.dumps(data).encode()
        buf += b' '*(-len(buf) % 4)
        self.file.write_bytes(struct.pack('<4sIII4s', b'glTF', 2, len(buf)+20, len(buf), b'JSON')+buf)

    def test_arguments(self):
        self.error('320..4096', '8192')
        self.file.write_bytes(b'test')
        self.error('GLB 2.0')

    def test_requires_cameras_and_embedded_resources(self):
        for fields in [dict(cameras=[]), dict(buffers=[dict(uri='outside.bin')]),
                       dict(images=[dict(uri='outside.png')])]:
            self.header(**fields)
            self.error('内嵌')
            self.assertFalse(self.out.exists())

    def test_no_overwrite(self):
        self.header()
        self.out.mkdir()
        (self.out/'hero.png').write_bytes(b'original')
        self.error('新的输出目录')
        self.assertEqual((self.out/'hero.png').read_bytes(), b'original')
