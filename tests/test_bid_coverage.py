"""Exercise full-package ID coverage and final reading anchors without project files."""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import propagation
import reading
import review_bid


def plan():
    sub = dict(name="短片", req=["A"], why="明确交接", write="录制", proof="交付单", pages=1,
               evidence=dict(file="demo.pdf", pages="2", status="verified", note="有交接单"))
    ch = dict(name="拍摄", max=5, source="演练第3页", best="时长明确", subs=[sub])
    return dict(package="demo", revision=1, requirements=["A"], requirement_text={"A": "制作短片"},
                chapters=[ch], technical_total=5, locked_outline=[dict(name="拍摄", max=5, subs=["短片"])],
                documents={"demo.pdf": dict(package="demo", sha256="mock")})


class Coverage(unittest.TestCase):
    def test_originals_and_catalog_must_agree(self):
        d = plan()
        d["requirement_text"] = {"B": "另交样片"}
        with self.assertRaisesRegex(ValueError, "未列入需求清单 B.*缺原文编号 A"):
            review_bid.check_plan(d)
        d["requirement_text"] = {"A": "待核"}
        with self.assertRaisesRegex(ValueError, "需求原文为空 A"):
            review_bid.check_plan(d)
        d["requirement_text"] = None
        with self.assertRaisesRegex(ValueError, "requirement_text"):
            review_bid.check_plan(d)

    def test_legacy_and_fragment(self):
        d = plan()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(review_bid.check_plan(d)[0], 1)
            del d["requirement_text"]
            self.assertEqual(review_bid.check_plan(d)[0], 1)
        d.update(requirement_text={"A": "制作短片", "B": "另一节的交接单"},
                 proposal_start=dict(mode="fresh", reply="从头策划"),
                 communication=dict(mode="sample", delivery="film", scene=[], blind=False, ningxia=False,
                                    audience="观众", goal="入场", barrier="时段", measure="场次"))
        self.assertTrue(propagation.build(d, "none", None, fragment=True)["fragment"])
        with self.assertRaisesRegex(ValueError, "未列入需求清单 B"):
            propagation.build(d, "none", None)

    def index(self, lines, valid):
        d = plan()
        m = dict(package="demo", revision=1, seal="test", early=False,
                 outline=propagation.fingerprint(propagation.outline(d)),
                 tasks={"1.1": dict(heading="短片", chapter="拍摄", source="演练第3页")})
        item = dict(heading="短片", file="demo.pdf", quote="现场录制采访画面", evidence="按清单逐项签收")
        trace = dict(package="demo", revision=1, sample=False, map_seal="test", sections={"1.1": item})
        with patch.object(reading, "inside", return_value=Path("demo.pdf")), patch.object(
                reading, "pages", return_value=lines):
            return reading.make(Path.cwd(), m, trace, d, checked=({"demo.pdf": len(lines)}, {"demo.pdf": valid}))

    def test_excluded_page_is_not_a_valid_anchor(self):
        text, gaps = self.index(["现场录制采访画面，按清单逐项签收", "交接单"], {2})
        self.assertEqual(len(gaps), 2)
        self.assertIn("动作原句未完整落到已核有效页 demo.pdf 第1页", gaps[0])
        self.assertIn("验收原句未完整落到已核有效页 demo.pdf 第1页", gaps[1])
        self.assertIn("待复核 [demo.pdf 第1页]", text)

    def test_cross_page_requires_both_pages(self):
        lines = ["现场录制", "采访画面，交接单，按清单", "逐项签收"]
        self.assertEqual(self.index(lines, {1, 2, 3})[1], [])
        self.assertIn("验收原句未完整落到已核有效页 demo.pdf 第3页", self.index(lines, {1, 2})[1][0])
        self.assertIn("动作原句未完整落到已核有效页 demo.pdf 第1页", self.index(lines, {2, 3})[1][0])
