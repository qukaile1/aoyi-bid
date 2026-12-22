import contextlib
import importlib.util
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import review_bid as review


def installed(module):
    return importlib.util.find_spec(module) is not None


def check(pages, figures=()):
    seen, shells, kept = {}, set(), set()
    for i, page in enumerate(pages, 1):
        reason = review.inspect_page(*page, seen, shells, str(i), i in figures, False)
        if reason is None:
            kept.add(i)
    return review.compact(kept)


TEXT = "".join(chr(0x4e00 + i) for i in range(130))


class ChinesePages(unittest.TestCase):
    def test_mirrored_folios(self):
        versions = ["页眉\n内部材料 — 13 —\n", "页眉\n— 14 — 内部材料\n",
                    "页眉\n内部材料第１５页／共３８页\n",
                    "页眉\n内部材料 — 十六 —\n"]
        self.assertEqual(len({review.normalize(s + TEXT) for s in versions}), 1)
        self.assertEqual(review.normalize("第1章\n2027年1月15日\n— 88 —"), "第1章2027年1月15日")
        self.assertEqual(check([(s + TEXT, str(i), False) for i, s in enumerate(versions)]), "1")

    def test_navigation_and_forms(self):
        items = ["目  录（续）", "封面", "编审用 / 核对任务", "附件留位", "空白表格",
                 "姓名________ 日期________", "仅作格式预览", "未签署表式", "第一项……·3\n第二项……·6"]
        for item in items:
            with self.subTest(item=item):
                self.assertEqual(check([("页眉\n内部试写 — 6 —\n" + item + "\n" + TEXT, "a", False)]), "")
        self.assertEqual(check([("资料移交时核对目录和签章\n" + TEXT, "v", False)]), "1")

    def test_marginal_content_is_not_hard_excluded(self):
        seen, shells = {}, set()
        paper = review.PageView("a", "same", TEXT)
        other = review.PageView("b", "same", TEXT)
        self.assertIsNone(review.inspect_page("甲" + TEXT, paper, False, seen, shells, "1", False, False))
        self.assertIn("版心", review.inspect_page("乙" + TEXT, other, False, seen, shells, "2", False, False))
        self.assertIsNone(review.inspect_page("乙" + TEXT, other, False, seen, shells, "2", False, True))
        self.assertIn("重复", review.inspect_page("乙" + TEXT, other, False, seen, shells, "3", True, True))
        self.assertIn("空白", review.inspect_page("", other, True, seen, shells, "4", True, True))

    def test_figure_override(self):
        rec = dict(package="甲", sha256=review.digest(b"test"), figures={"1-3": "场地平面图"})
        data = dict(package="甲", documents={"a.pdf": rec})
        pages = [("", review.PageView(v, "same", ""), False) for v in "abb"]
        with patch.object(Path, "open", side_effect=lambda *_: io.BytesIO(b"test")), \
                patch.object(review, "pdf_pages", return_value=pages), contextlib.redirect_stdout(io.StringIO()):
            def kept():
                return review.review_documents(data, [Path("a.pdf")])[1]["a.pdf"]
            self.assertEqual(kept(), {1})
            rec["confirm"] = {"2": "场地平面图"}
            with self.assertRaises(ValueError):
                kept()
            rec["confirm"] = {"2-3": "图例和标注区域不同，已核实"}
            self.assertEqual(kept(), {1, 2})
            rec["exclude"] = {"1": "取消"}
            with self.assertRaises(ValueError):
                kept()

    def test_a4_coordinates(self):
        bottom, top = review.limits(297 * 72 / 25.4)
        self.assertAlmostEqual(bottom * 25.4 / 72, 35)
        self.assertAlmostEqual(top * 25.4 / 72, 37)

    @unittest.skipUnless(installed("reportlab"), "Optional in-memory PDF generator")
    def test_real_a4_mirrored_footers(self):
        from reportlab.pdfgen import canvas
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from reportlab.lib.units import mm
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(210 * mm, 297 * mm))
        for n in range(1, 7):
            c.setFont("STSong-Light", 11)
            c.drawString(30 * mm, 277 * mm, "重复的公文页眉")
            c.drawString((30 if n % 2 == 0 else 156) * mm, 27 * mm, f"— {n} —")
            if n in (1, 2):
                for j in range(4):
                    c.drawString(30 * mm, (250 - j * 8) * mm, TEXT[j * 32:(j + 1) * 32])
            if n in (3, 4):
                c.circle(105 * mm, 140 * mm, 30 * mm)
            if n == 5:
                c.drawString(30 * mm, 230 * mm, "第二章 服务方案")
            c.showPage()
        c.save()
        if installed("pypdfium2"):
            self.assertEqual(check(review.pdf_pages(buf.getvalue()), {3, 4}), "1,3")
        if installed("pypdf"):
            from pypdf import PdfReader
            self.assertEqual(check(map(review.fallback_page, PdfReader(buf).pages), {3, 4}), "1,3")
