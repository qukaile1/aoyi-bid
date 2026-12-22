"""仅用合成文件验证长文和参数核对。"""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
from zipfile import ZipFile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import manuscript as m


def model(path, names):
    data = dict(asset=dict(version="2.0"), buffers=[dict(byteLength=12)],
                bufferViews=[dict(buffer=0, byteLength=12)],
                accessors=[dict(type="VEC3", count=1)],
                meshes=[dict(primitives=[dict(attributes={"POSITION": 0})])],
                nodes=[dict(name=name, mesh=0) for name in names],
                scenes=[dict(nodes=list(range(len(names))))])
    raw = json.dumps(data).encode()
    raw += b" "*(-len(raw) % 4)
    path.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, len(raw)+40, len(raw), b"JSON") +
                     raw+struct.pack("<I4s", 12, b"BIN\x00")+bytes(12))


class Manuscript(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.root = Path(base.name)/"演练"
        self.path = self.root/"manuscript.json"
        self.cmd("init", "--package", "demo-01", "--revision", "1")
        self.doc = self.root/"稿.txt"
        self.doc.write_text("限定东门取景，摄制共２场。", encoding="utf-8")
        self.data = self.load()
        self.item = dict(name="摄制", value=2, unit="场", source="测试页", commercial_id="L1",
                         checks=[dict(file="稿.txt", pattern="摄制共{n}场")])
        self.data.update(documents={"稿.txt": {}}, facts=[self.item],
                         anchors=[dict(file="稿.txt", quote="东门取景", because="西侧逆光")])

    def load(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def save(self, data):
        self.path.write_text(json.dumps(data), encoding="utf-8")

    def cmd(self, *args, expected=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = m.main([args[0], str(self.path), *args[1:]])
        self.assertEqual(expected, result, out.getvalue())
        return out.getvalue()

    def seal(self):
        self.save(self.data)
        self.cmd("seal")

    def test_bound(self):
        self.seal()
        with self.assertRaises(FileExistsError):
            self.cmd("init", "--package", "demo-01")
        with self.assertRaisesRegex(ValueError, "改稿"):
            self.cmd("seal")
        with self.assertRaisesRegex(ValueError, "版次"):
            self.cmd("check", "--revision", "2")
        before = self.path.read_bytes()
        self.cmd("check")
        self.assertEqual(before, self.path.read_bytes())
        self.doc.write_text("改动", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "文件已变动"):
            self.cmd("check")

    def test_bound_metadata(self):
        self.seal()
        data = self.load()
        data["facts"][0]["value"] = 1
        self.save(data)
        with self.assertRaisesRegex(ValueError, "已修改"):
            self.cmd("check")

    def test_contradictions(self):
        self.doc.write_text("东门取景，摄制共2场。\n摄制共15场。", encoding="utf-8")
        (self.root/"报价.csv").write_text("摄制,1.5,场", encoding="utf-8")
        self.data["supporting"] = {"报价.csv": {}}
        self.item["checks"].append(dict(file="报价.csv", pattern="摄制,{n},场"))
        self.seal()
        out = self.cmd("check", expected=1)
        for text in ("稿.txt 行2 提取 15", "报价.csv 行1 提取 1.5", "应为 2场"):
            self.assertIn(text, out)

    def test_missing_or_no_facts(self):
        self.doc.write_text("西门", encoding="utf-8")
        self.seal()
        out = self.cmd("check", expected=1)
        self.assertIn("未找到指定数字口径", out)
        self.assertIn("未找到项目专属原句", out)
        with self.assertRaisesRegex(ValueError, "共用数据"):
            m.shared({"facts": []}, {}, {})
        self.assertEqual([], m.shared(dict(facts=[], no_facts="纯口号方案"), {}, {}))

    def test_docx_meta_and_review(self):
        with ZipFile(self.doc.with_suffix(".docx"), "w") as z:
            ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
            z.writestr("word/document.xml", f'<w:p {ns}><w:t>摄制共</w:t><w:t>2场东门取景</w:t></w:p>')
            z.writestr("word/header1.xml", f'<w:p {ns}><w:t>曾 用 地 名</w:t></w:p>')
            z.writestr("docProps/core.xml", "<author>识别词</author>")
        self.data["documents"] = {"稿.docx": {}}
        self.item["checks"][0]["file"] = self.data["anchors"][0]["file"] = "稿.docx"
        self.data.update(blind={"稿.docx": ["识别词"]}, old_names=["曾用地名"])
        self.seal()
        out = self.cmd("check", expected=1)
        self.assertIn("header1.xml 段1 旧稿", out)
        self.assertIn("core.xml 暗标", out)
        data = self.load()
        ids = re.findall(r"复核 ([a-f0-9]{16}) ", out)
        self.assertEqual(len(ids), 2)
        data["reviews"] = {v: "合成词误报演练" for v in ids}
        self.save(data)
        self.cmd("check")

    def test_near(self):
        text = "".join(chr(0x4e00+i) for i in range(130))
        copy = text[:40]+"轻微改写"+text[44:]
        self.doc.write_text("东门取景 摄制共2场\n"+text+"第1轮\n"+copy+"\n"+text+"第2轮", encoding="utf-8")
        self.seal()
        out = self.cmd("check", expected=1)
        self.assertIn("行3 与 稿.txt 行2 四字片段", out)
        self.assertIn("行4 与 稿.txt 行2 标点、数字", out)

    def test_model(self):
        path = self.root/"片场.glb"
        model(path, ["SET_1", "SET_2"])
        self.data["supporting"] = {path.name: {}}
        self.item["checks"].append(dict(file=path.name, prefix="SET_"))
        self.seal()
        self.assertIn("SET_ 2 组", self.cmd("check"))
        model(path, ["SET_1"])
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "组数"):
            m.shared(self.data, {"稿.txt": self.doc, path.name: path}, {"稿.txt": [("行1", "摄制共2场")]})

    def test_escape(self):
        out = self.root.parent/"other.txt"
        out.write_text("外部", encoding="utf-8")
        self.data["supporting"] = {"../other.txt": {}}
        with self.assertRaisesRegex(ValueError, "相对路径"):
            self.seal()

    def test_decimal_and_literal(self):
        p = m.parse_pattern("摄制[甲]{n}")
        self.assertEqual("1.56", p.search("摄制[甲]1.56场")[1])
        self.assertIsNone(p.search("摄制甲2场"))
        with self.assertRaisesRegex(ValueError, "口径"):
            m.parse_pattern("{n}")

    @unittest.skipUnless(all(importlib.util.find_spec(name) for name in ("pypdf", "reportlab")),
                         "可选 PDF 工具")
    def test_pdf(self):
        from reportlab.pdfgen.canvas import Canvas
        path = self.root/"sample.pdf"
        c = Canvas(str(path))
        c.drawString(45, 650, "CAMERA 2 scenes")
        c.showPage()
        c.save()
        self.data["documents"] = {path.name: {}}
        self.data["anchors"] = [dict(file=path.name, quote="CAMERA", because="synthetic scene")]
        self.item["checks"] = [dict(file=path.name, pattern="CAMERA {n} scenes")]
        self.seal()
        self.assertIn("页1", self.cmd("check"))
