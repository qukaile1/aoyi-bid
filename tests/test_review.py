import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import review_bid as review


class Review(unittest.TestCase):
    def setUp(self):
        self.sub = dict(name="展演", req=["F01"], why="需核时间", write="逐场排期", proof="联排单", pages=580)
        self.chapter = dict(name="策划", source="P5", max=8, best="逐项", subs=[self.sub])
        self.data = dict(package="一包", requirements=["F01"], technical_total=8,
                         chapters=[self.chapter], other_pages=20,
                         locked_outline=[dict(name="策划", max=8, subs=["展演"])])

    def run_cli(self, *args):
        with patch.object(sys, "argv", ["review", *args]), patch.object(
                Path, "read_text", return_value=json.dumps(self.data)), contextlib.redirect_stdout(io.StringIO()) as out:
            code = review.main()
        return code, out.getvalue()

    def test_plan(self):
        self.assertEqual(self.run_cli("plan", "p.json")[0], 0)
        self.data["other_pages"] = 19
        self.assertIn("还差 1 页", self.run_cli("plan", "p.json")[1])
        self.data["external_limit"] = 500
        self.assertEqual(self.run_cli("plan", "p.json")[0], 1)
        self.chapter["max"] = self.data["locked_outline"][0]["max"] = None
        self.data["technical_total"] = 0
        self.assertIn("技术分值合计 0", self.run_cli("plan", "p.json")[1])

    def test_lock(self):
        rule = self.data["locked_outline"][0]
        for field,value in (("name","测试"),("max",9),("subs",["活动"]),("subs",["展演","策划"]),("per_item",4)):
            with patch.dict(rule, {field:value}), self.assertRaises(ValueError):
                self.run_cli("plan","p.json")
        rule["per_item"] = 8
        self.assertEqual(self.run_cli("plan","p.json")[0],0)

    def test_threshold(self):
        rec = dict(package="一包", sha256=review.digest(b"pdf"), reviewed="1-600")
        self.data["documents"] = {"one.pdf": rec}
        self.sub["evidence"] = dict(status="verified",file="one.pdf",pages="1",note="人工核查")
        cases = [("".join(chr(0x4e00+i+j) for j in range(120)),str(i),False) for i in range(600)]
        with patch.object(Path, "open", side_effect=lambda *a:io.BytesIO(b"pdf")), patch.object(review,"pdf_pages",return_value=cases):
            self.assertEqual(self.run_cli("final","p.json","one.pdf")[0],0)
            rec["exclude"] = {"600":"排除"}
            status, report = self.run_cli("final","p.json","one.pdf")
            self.assertEqual(status,1)
            self.assertIn("还差 1 页",report)

    def test_invalid(self):
        for obj, field, value in [(self.sub, "why", ""), (self.data, "technical_total", 9),
                                  (self.data, "requirements", ["F01", "F02"]), (self.sub, "pages", True)]:
            with patch.dict(obj, {field: value}), self.assertRaises(ValueError):
                self.run_cli("plan", "p.json")
        with self.assertRaises(ValueError):
            review.ranges("5-8", 6)

    def test_final(self):
        rec = dict(package="一包", sha256=review.digest(b"pdf"), reviewed="1-5",
                   figures={"2": "平面图"}, exclude={"5": "卷首"})
        self.data["documents"] = {"one.pdf": rec}
        text = "".join(chr(0x4e00 + i) for i in range(120))
        pages = [(text, "x", False), ("", "img", False), ("", "white", True),
                 ("4\n" + text, "y", False), ("目录", "z", False), ("图", "u", False)]
        with patch.object(Path, "open", side_effect=lambda *a: io.BytesIO(b"pdf")), \
                patch.object(review, "pdf_pages", return_value=pages):
            args = ("final", "p.json", "one.pdf")
            code, result = self.run_cli(*args)
            self.assertEqual(code, 1)
            for expected in ("实核有效 2 页", "空白", "重复", "排除", "未判明", "证据缺失", "还差 598 页"):
                self.assertIn(expected, result)
            self.sub["evidence"] = dict(status="verified", file="one.pdf", pages="1-2", note="核图")
            self.assertIn("证据记录 1/1", self.run_cli(*args)[1])
            rec["package"] = "二包"
            with self.assertRaisesRegex(ValueError, "禁止跨包"):
                self.run_cli(*args)


if __name__ == "__main__":
    unittest.main()
