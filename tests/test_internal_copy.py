"""合成成稿。只读初筛与按版人工复核的边界。"""
import contextlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import manuscript as m


class InternalCopy(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.root = Path(base.name)

    def cmd(self, *args, expected=0):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = m.main(list(map(str, args)))
        self.assertEqual(expected, result, output.getvalue())
        return output.getvalue()

    def test_internal_only(self):
        for label, samples in (
            ("业绩核验旁注", (
                "合同原件尚待核验。", "合同签订日期待核。", "该业绩材料待补齐。", "待确认：本合同金额", "待核验内容：签署时间",
                "| 附件三 | 待核实 |", "CONTRACT COPY: pending verification", "Unverified past performance",
            )),
            ("编标过程旁注", (
                "我已经逐页检查了本稿。", "我已对全文进行了检查。", "编标自检结果", "经 AI 校对，全文无误。", "内部选稿记录", "AI 已完成自检。",
                "I have checked this draft.", "Proposal self-check", "As an AI assistant, I suggest",
            )),
            ("内部创意评审引用", (
                "依据戛纳国际创意节的评审理念选稿。", "参考文献：D＆AD 评选标准。",
                "The One Show judging criteria", "Sources: Cannes Lions", "D&AD jury notes",
            )),
        ):
            for sample in samples:
                with self.subTest(sample=sample):
                    issues = list(m.copy_issues("稿", [("段4", m.compact(sample))], []))
                    self.assertTrue(any(label in issue and "段4" in issue for issue in issues), issues)
                    self.assertTrue(all(sample not in issue for issue in issues))

    def test_contract_service_and_procurement_requirements(self):
        doc = self.root / "正文.md"
        doc.write_text(
            "该合同约定的录音、混音服务对应本项目音频后期制作。\n"
            "按采购文件要求附合同复印件及验收证明。\n"
            "质检员逐段检查字幕，交付前完成内部复核和验收。\n"
            "我方将核验设备序列号，按合同约定留存自检记录。\n"
            "项目组自我检查后报验。\n"
            "本项目组织创意评审，提供评委打分表。\n"
            "参考资料按采购文件第七章列明，另附 D&AD 获奖证书。\n"
            "Provide proof of previous contracts and The One Show awards.\n"
            "The contractor will inspect the video and verify sound levels.",
            encoding="utf-8")
        self.cmd("copy", doc)

    def test_docx_cells_header_and_alt_text(self):
        doc = self.root / "合册.docx"
        namespace = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        with ZipFile(doc, "w") as z:
            z.writestr("word/document.xml",
                       f'<w:document {namespace}><w:body><w:tbl><w:tr><w:tc><w:p>'
                       '<w:r><w:t>合同编号尚待</w:t></w:r><w:r><w:t>核验</w:t></w:r>'
                       '</w:p></w:tc></w:tr></w:tbl></w:body></w:document>')
            z.writestr("word/header1.xml", f'<w:hdr {namespace}><w:p><w:r><w:t>编标自查</w:t>'
                       '</w:r></w:p></w:hdr>')
            z.writestr("word/footer2.xml", f'<w:ftr {namespace}><w:p><w:r>'
                       '<docPr descr="D&amp;AD judging criteria"/></w:r></w:p></w:ftr>')
        before = doc.read_bytes()
        output = self.cmd("copy", doc, expected=1)
        self.assertRegex(output, "段1.*业绩核验旁注")
        self.assertRegex(output, "word/header1.xml.*编标过程旁注")
        self.assertRegex(output, "word/footer2.xml.*descr.*内部创意评审引用")
        self.assertNotIn("合同编号", output)
        self.assertEqual(before, doc.read_bytes())

    def test_review_ids_and_scope(self):
        doc = self.root / "技术.txt"
        doc.write_text("先绘制滨河步道地图。业绩合同待核实。", encoding="utf-8")
        supporting = self.root / "底稿.txt"
        supporting.write_text("内部试读记录。", encoding="utf-8")
        record = self.root / "manuscript.json"
        data = m.template("demo", 1)
        data.update(documents={doc.name: {}}, supporting={supporting.name: {}},
                    anchors=[dict(file=doc.name, quote="滨河步道", because="项目地点")],
                    no_facts="合成样文无共享参数")
        record.write_text(json.dumps(data), encoding="utf-8")
        self.cmd("seal", record)
        out = self.cmd("check", record, expected=1)
        self.assertIn("业绩核验旁注", out)
        self.assertNotIn("编标过程旁注", out)
        codes = re.findall(r"复核 ([0-9a-f]{16}) ", out)
        self.assertEqual(1, len(codes))
        data = json.loads(record.read_text(encoding="utf-8"))
        data["reviews"][codes[0]] = "合成测试，按采购方指定文字逐项保留。"
        record.write_text(json.dumps(data), encoding="utf-8")
        self.cmd("check", record)

    def test_business_risk_in_combined_copy(self):
        for text in ("无法验证。", "目前仍无法独立核验相关信息。", "人员履历暂未核实。",
                     "资质证书真实性未能确认。", "社保证明暂缺。", "报价说明中的税率有待确认。",
                     "授权委托书尚需补齐。", "金额请以盖章件为准。", "纳税材料不完整。",
                     "尚未取得相应原件。", "This cannot be verified."):
            with self.subTest(text=text):
                hits = list(m.copy_issues("合册.docx", [("段1", m.compact(text))], []))
                self.assertTrue(any("商务防御性措辞" in h for h in hits), hits)
                self.assertNotIn(text, "\n".join(hits))

    def test_commercial_mode_cells_notes_and_figure_metadata(self):
        doc = self.root / "合册.docx"
        namespace = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        with ZipFile(doc, "w") as z:
            z.writestr("word/document.xml",
                       f'<w:document {namespace}><w:body><w:tbl><w:tr><w:tc><w:p>'
                       '<w:r><w:t>尚需</w:t></w:r><w:r><w:t>补充</w:t></w:r>'
                       '</w:p></w:tc></w:tr></w:tbl></w:body></w:document>')
            z.writestr("word/footnotes.xml", f'<w:footnotes {namespace}><w:p><w:r>'
                       '<w:t>暂无原件，暂未核对。</w:t></w:r></w:p></w:footnotes>')
            z.writestr("word/endnotes.xml", f'<w:endnotes {namespace}><w:p><w:r>'
                       '<w:t>无法查证。</w:t></w:r></w:p></w:endnotes>')
            z.writestr("word/header1.xml", f'<w:hdr {namespace}><w:p><w:r>'
                       '<docPr descr="本图由内置生图工具生成"/></w:r></w:p></w:hdr>')
        before = doc.read_bytes()
        output = self.cmd("copy", doc, "--commercial", expected=1)
        self.assertRegex(output, "合册.docx 段1.*商务防御性措辞")
        self.assertRegex(output, "word/footnotes.xml.*商务防御性措辞")
        self.assertRegex(output, "word/endnotes.xml.*商务防御性措辞")
        self.assertRegex(output, "word/header1.xml.*图文制作旁注")
        self.assertNotIn("暂无原件", output)
        self.assertEqual(before, doc.read_bytes())

    def test_commercial_scope_exceptions(self):
        doc = self.root / "合册.txt"
        doc.write_text("待确认", encoding="utf-8")
        self.cmd("copy", doc)
        self.assertIn("商务防御性措辞", self.cmd("copy", "--commercial", doc, expected=1))
        doc.write_text(
            "验证码无法验证时，使用备用验证通道。\n"
            "如验证码无法验证，转人工服务。\n"
            "资格材料无法核验时，按规定启动原件查验。\n"
            "采购文件原文：供应商未提供社保证明的，不予计分。\n"
            "招标文件原文：证书无法验证。\n"
            "未经授权不得发布。\n"
            "未取得授权前不得使用个人肖像。\n"
            "正式报价以报价一览表为准。\n"
            "本报价不含清单外新增服务费用。\n"
            "提交前由项目负责人核对交付范围和授权日期。", encoding="utf-8")
        self.cmd("copy", doc, "--commercial")

    def test_joint_check_business_docs_and_fixed_forms(self):
        doc = self.root / "商务部分.txt"
        doc.write_text("电台录音制作按分钟计费。\n待确认", encoding="utf-8")
        record = self.root / "manuscript.json"
        for fixed in (True, False):
            data = m.template("demo", 1)
            data.update(documents={doc.name: {}}, no_facts="无共享数值")
            if fixed:
                data["fixed_basis"] = "仅有采购人指定表单"
            else:
                data["anchors"] = [dict(file=doc.name, quote="电台录音制作", because="项目服务")]
            record.write_text(json.dumps(data), encoding="utf-8")
            self.cmd("seal", record)
            output = self.cmd("check", record, expected=0 if fixed else 1)
            self.assertEqual("商务防御性措辞" in output, not fixed)
            self.assertNotIn("待确认", output)

    def test_pdf_and_scan_boundaries(self):
        with patch.object(m, "extract_pdf", return_value=(["AI 自查", ""], [])):
            out = self.cmd("copy", self.root/"稿.pdf", expected=1)
            self.assertRegex(out, "页1.*编标过程旁注")
            self.assertRegex(out, "页2.*核图")
        with patch.object(m, "extract_pdf", return_value=([""], [])):
            with self.assertRaisesRegex(ValueError, "无可提取正文"):
                self.cmd("copy", self.root/"图.pdf")
        with self.assertRaisesRegex(ValueError, "成稿"):
            self.cmd("copy", self.root/"记录.json")


if __name__ == "__main__":
    unittest.main()
