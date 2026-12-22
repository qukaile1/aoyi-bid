"""仅用合成正文测试按节复读，不用真实标书或企业资料。"""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import manuscript as m


def draft(groups):
    lines = []
    for i, counts in enumerate(groups):
        lines.append("（" + "一二三四五六"[i] + "）演练岗位")
        for j, length in enumerate(counts):
            first = 0x4e00 + i*500 + j*250
            lines.append("".join(chr(first+k) for k in range(length)))
    return "\n".join(lines)


class Rhythm(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()

    def check(self, file):
        buf = io.StringIO()
        before = file.read_bytes()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(m.main(["rhythm", str(file)]), 0)
        self.assertEqual(file.read_bytes(), before)
        return buf.getvalue()

    def test_advice_is_not_a_gate(self):
        path = self.base/"正文.txt"
        text = draft([[92, 92], [90, 95], [91, 93]])
        path.write_text(text, encoding="utf-8")
        report = self.check(path)
        self.assertIn("同级三节", report)
        self.assertIn("行4（185字符）", report)
        self.assertNotIn(text.splitlines()[1], report)
        data = m.template("synthetic", 1)
        data.update(documents={path.name: {}}, no_facts="无数量",
                    anchors=[dict(file=path.name, quote=text.splitlines()[1][:8], because="演练")])
        paths = m.bind(data, self.base, True)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.screen(data, paths), 0)
        self.assertIn("同级三节", out.getvalue())
        self.assertEqual(data["reviews"], {})

    def test_varied_short_and_nested(self):
        path = self.base/"正文.md"
        for groups in ([[95], [91], [94]], [[95, 90], [164, 21], [94, 96]],
                       [[92, 92], [190, 100], [98, 95]]):
            path.write_text(draft(groups), encoding="utf-8")
            self.assertNotIn("同级三节", self.check(path))
        text = draft([[93, 92]]*3)
        path.write_text(text.replace("（二）演练岗位", "# 上级标题"), encoding="utf-8")
        self.assertNotIn("同级三节", self.check(path))
        path.write_text(("## 测试标题\n| 表格 |" + "甲"*250 + "|\n")*3, encoding="utf-8")
        self.assertNotIn("同级三节", self.check(path))

    def test_docx_ignores_headers_and_tables(self):
        path = self.base/"正文.docx"
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        title = '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>题目</w:t></w:r></w:p>'
        para = '<w:p><w:r><w:t>' + "字"*160 + '</w:t></w:r></w:p>'
        table = '<w:tbl><w:tr><w:tc>' + para + '</w:tc></w:tr></w:tbl>'
        for body in (table, table + para):
            with ZipFile(path, "w") as z:
                z.writestr("word/document.xml", f'<w:document {ns}><w:body>{(title+body)*3}</w:body></w:document>')
                z.writestr("word/header1.xml", f'<w:hdr {ns}>{(title+para)*3}</w:hdr>')
            self.assertEqual("同级三节" in self.check(path), body != table)
        # 原有正文核量、暗标检查仍须看到表格和页眉。
        text, extra = m.extract(path)
        self.assertEqual((len(text), len(extra)), (9, 6))

    def test_pdf_not_section_source(self):
        with self.assertRaisesRegex(ValueError, "分页"):
            m.main(["rhythm", "blank.pdf"])
