"""场景记录测试用最小文件夹，与正式出图质量判定分开。"""
import contextlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import review_scene as scene


def png(value):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(bytes([0, value]))) + chunk(b"IEND", b""))


class Scene(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "记录"
        self.record = self.root / "review.json"
        self.run_cli("init")
        self.data = json.loads(self.record.read_text(encoding="utf-8"))
        self.data.update(version="R1", basis="工作样例，场地边界为假设", required=["hero", "front"])
        self.data["source"].update(file="scene.obj", reopen="临时测试对象，重开见三顶点面")
        self.model = self.root / "scene.obj"
        self.model.write_text("v 0 0 0\nv 0 0 1\nv 1 0 1\nf 1 2 3\n", encoding="utf-8")
        self.views = self.data["views"]
        for i, (k, row) in enumerate(self.views.items()):
            row.update(camera=f"机位{i}", focus=f"对照物{k}")
            (self.root / row["file"]).write_bytes(png(i))

    def run_cli(self, action):
        with contextlib.redirect_stdout(io.StringIO()) as f:
            scene.main([action, str(self.record)])
        return f.getvalue()

    def save(self):
        self.record.write_text(json.dumps(self.data), encoding="utf-8")

    def seal(self):
        self.save()
        self.run_cli("seal")
        self.data = json.loads(self.record.read_text(encoding="utf-8"))
        self.views = self.data["views"]
        keys = [k for k, v in self.views.items() if not v.get("waiver")]
        for i, (k, row) in enumerate(self.data["reviews"].items()):
            row.update(by="AI" if i else "人工", status="通过", note=f"核对{k}的具体意见",
                       views=keys[i::6] or keys[:1])
        self.save()

    def test_success(self):
        self.views["plan"].update(file="plan.svg")
        (self.root / "plan.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><rect/></svg>', encoding="utf-8")
        self.views["back"] = dict(file="背面.png", camera="背面机位", focus="背面开口")
        (self.root / "背面.png").write_bytes(png(50))
        self.seal()
        old = self.record.read_bytes()
        result = self.run_cli("check")
        self.assertIn("AI 评审 5 项，人工 1 项", result)
        self.assertIn("9 图", result)
        self.assertEqual(self.record.read_bytes(), old)
        with self.assertRaises(FileExistsError):
            self.run_cli("init")
        with self.assertRaisesRegex(ValueError, "只可绑定"):
            self.run_cli("seal")
        self.assertEqual(self.record.read_bytes(), old)

    def test_failed_asset(self):
        (self.root.parent / "out.png").write_bytes(png(25))
        (self.root / "fake.png").write_bytes(b"fake")
        (self.root / "empty.png").write_bytes(b"")
        (self.root / "copy.png").write_bytes((self.root / "hero.png").read_bytes())
        for name in ["copy.png", "fake.png", "empty.png", "missing.png", "../out.png", "hero.png"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.views["night"]["file"] = name
                self.save()
                self.run_cli("seal")

    def test_model_required(self):
        for name in ["hero.png", "scene.glb", "missing.obj"]:
            with self.subTest(name=name), self.assertRaises((ValueError, struct.error)):
                (self.root / "scene.glb").write_bytes(b"glTF")
                self.data["source"]["file"] = name
                self.save()
                self.run_cli("seal")

    def test_render_evidence(self):
        self.data["source"]["render"] = "render.json"
        self.views["front"]["render_camera"] = "entrance"
        report = dict(source=scene.digest(self.model), cameras=[
            dict(name=v.get("render_camera", k), sha256=scene.digest(self.root / v["file"]))
            for k, v in self.views.items() if k != "plan"
        ])
        render = self.root / "render.json"
        render.write_text(json.dumps(report), encoding="utf-8")
        self.seal()
        self.assertIn("评审记录齐备", self.run_cli("check"))
        report["cameras"][0]["sha256"] = "invalid"
        render.write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "机位渲染"):
            self.run_cli("check")
        report["source"] = "invalid"
        render.write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "送审模型"):
            self.run_cli("check")

    def test_waiver(self):
        self.views["night"] = dict(waiver="采购时段限白天，现场无夜间展示")
        self.data["required"].append("night")
        self.save()
        with self.assertRaisesRegex(ValueError, "必交视图"):
            self.run_cli("seal")
        self.data["required"].pop()
        self.seal()
        self.assertIn("豁免 1 图", self.run_cli("check"))
        self.data["reviews"]["pitch"]["views"] = ["night"]
        self.save()
        with self.assertRaisesRegex(ValueError, "未豁免"):
            self.run_cli("check")

    def test_invalid_waiver(self):
        self.views["night"] = dict(waiver="不适用")
        self.save()
        with self.assertRaisesRegex(ValueError, "豁免须写依据"):
            self.run_cli("seal")
        self.data["required"] = []
        for k in list(self.views)[1:]:
            self.views[k] = dict(waiver="缩小审查范围至单图")
        self.save()
        with self.assertRaisesRegex(ValueError, "至少"):
            self.run_cli("seal")

    def test_change_requires_new_review(self):
        self.seal()
        for field, alt in (("version", "R2"), ("required", []), ("sealed", None)):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "重新评审"):
                old = self.data[field]
                self.data[field] = alt
                self.save()
                self.data[field] = old
                self.run_cli("check")
        self.save()
        for path, value in [(self.model, b"v 0 1 2\n"), (self.root / "hero.png", png(77))]:
            before = path.read_bytes()
            path.write_bytes(value)
            with self.assertRaisesRegex(ValueError, "重新评审"):
                self.run_cli("check")
            path.write_bytes(before)

    def test_missing_opinions(self):
        self.seal()
        review = self.data["reviews"]["delivery"]
        for field, value in [("by", "未知"), ("views", []), ("status", "待评"), ("status", "返工"),
                             ("note", "通过"), ("note", self.data["reviews"]["culture"]["note"]),
                             ("views", ["hero"])]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                old = review[field]
                review[field] = value
                self.save()
                review[field] = old
                self.run_cli("check")

    def test_no_retroactive_seal(self):
        self.data["reviews"]["space"].update(status="通过")
        self.save()
        with self.assertRaisesRegex(ValueError, "只可绑定"):
            self.run_cli("seal")


if __name__ == "__main__":
    unittest.main()
