"""Exercise purely synthetic panel records, with no client documents or reviews."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import panel


class PanelTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)/"demo"
        self.path = self.root/"panel.json"
        self.call("init", self.path, "--package", "demo-01", "--revision", 1)
        for name in ("source", "draft", "attachment"):
            (self.root/name).write_text(name, encoding="utf-8")
        self.data = panel.load(self.path)
        self.data.update(authors=["writer"], sources=["source"], drafts=["draft"],
                         evidence=["attachment"], technical_total=10)
        self.data["criteria"][0].update(name="技术", max=10, levels=[0, 6, 10],
                                        source="source", where="甲章", standard="按三档")
        for item in self.data["hard"]:
            item.update(source="source", where="乙章", standard="模拟要求")
        self.data["hard"][0]["exempt"] = "模拟第 1 条豁免资格记录"
        self.save()

    def call(self, *args):
        out = io.StringIO()
        with patch.object(sys, "argv", ["panel.py"] + list(map(str, args))), contextlib.redirect_stdout(out):
            panel.main()
        return out.getvalue()

    def save(self):
        panel.write(self.path, self.data, fresh=False)

    def prepare(self):
        self.save()
        self.call("seal", self.path)
        self.data = panel.load(self.path)
        for role, row in self.data["reviews"].items():
            row.update(by="AI", reviewer=role, blind=True, status="通过",
                       file="draft", where="甲章", note=role+"模拟测试总评")
            for key, v in row["items"].items():
                exempt = key == "H1"
                v.update(status="不适用" if exempt else "通过", file="source" if exempt else "draft",
                         where="第一条", note=role+"模拟测试"+key)
                if "points" in v:
                    v["points"] = 10
        self.save()
        self.roles = self.data["reviews"]

    def check(self):
        self.save()
        return self.call("check", self.path)

    def test_updated_price_requires_review(self):
        record = self.root/'commercial.json'
        record.write_text('{"declared_gross": 100}',encoding='utf-8')
        self.prepare()
        self.check()
        record.write_text('{"declared_gross": 110}',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'文件变化'):
            self.call('check',self.path)

    def test_inherited_actions(self):
        self.prepare()
        item = self.roles["技术"]["items"]["T1"]
        item.update(status="返工",owner="主创",note="缺时长")
        self.save()
        new = self.root/'new'/'panel.json'
        self.call('revise',self.path,new)
        data=panel.load(new)
        self.assertIn("技术:T1",data["carry"])
        self.assertEqual(data["previous"],panel.digest(self.path))
        self.assertNotIn("reviews",data)

    def test_offline_blind_ballot(self):
        self.prepare()
        vote = json.loads(self.call("ballot", self.path, "传媒"))
        self.assertEqual(vote["note"], "")
        self.assertEqual(vote["items"]["T1"]["points"], None)
        self.assertNotIn("H1", vote["items"])
        self.assertIn("模拟技术区间 10 至 10", self.check())
        with self.assertRaises(ValueError):
            self.call("seal", self.path)
        with self.assertRaises(FileExistsError):
            self.call("init", self.path, "--package", "demo-01")

    def test_package_boundary(self):
        (self.root.parent/"external").write_text("out", encoding="utf-8")
        for name in ("../external", "missing", "draft", "panel.json", str(self.root/"source")):
            self.data["evidence"] = [name]
            self.save()
            with self.assertRaises(ValueError):
                self.call("seal", self.path)

    def test_completeness(self):
        self.data["technical_total"] = 11
        with self.assertRaisesRegex(ValueError, "总分"):
            self.prepare()
        self.data["technical_total"] = 10
        self.data["hard"].pop()
        with self.assertRaisesRegex(ValueError, "缺硬条件类别"):
            self.prepare()

    def test_immutable_inputs(self):
        self.prepare()
        self.data["hard"][0]["exempt"] = ""
        with self.assertRaisesRegex(ValueError, "变化"):
            self.check()
        self.data["hard"][0]["exempt"] = "模拟第 1 条豁免资格记录"
        for name in ("source", "draft", "attachment"):
            (self.root/name).write_text("changed", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "变化"):
                self.check()
            (self.root/name).write_text(name, encoding="utf-8")

    def test_no_self_review(self):
        self.prepare()
        for change in (dict(blind=False), dict(reviewer="WRITER"), dict(reviewer="质疑"),
                       dict(batch="old"), dict(by="未知")):
            original = self.roles["执行"].copy()
            self.roles["执行"].update(change)
            with self.assertRaises(ValueError):
                self.check()
            self.roles["执行"] = original
        del self.roles["质疑"]
        with self.assertRaises(ValueError):
            self.check()

    def test_block_hard_even_with_max_score(self):
        self.prepare()
        risk = self.roles["商务"]["items"]["H4"]
        risk["status"] = "不适用"
        with self.assertRaisesRegex(ValueError, "商务:H4"):
            self.check()
        risk.update(status="通过", file="unregistered")
        with self.assertRaisesRegex(ValueError, "缺定位"):
            self.check()
        del self.roles["质疑"]["items"]["H4"]
        with self.assertRaisesRegex(ValueError, "条款"):
            self.check()

    def test_dispute_and_internal_line(self):
        self.prepare()
        score = self.roles["传媒"]["items"]["T1"]
        for value in (9, -1, 11, True, "6", None):
            score["points"] = value
            with self.assertRaises(ValueError):
                self.check()
        score["points"] = 6
        with self.assertRaisesRegex(ValueError, "分歧"):
            self.check()
        self.data["resolution"] = {"T1": "保留两种理解，补查证据"}
        with self.assertRaisesRegex(ValueError, "低端"):
            self.check()
        self.data["reflection"] = "当前证据只足以支持区间，已另列余留风险。"
        self.assertIn("6 至 10", self.check())

    def test_objective_difference(self):
        self.data["criteria"][0]["kind"] = "客观"
        self.prepare()
        self.roles["技术"]["items"]["T1"]["points"] = 6
        self.data["resolution"] = {"T1": "不应替代复算"}
        with self.assertRaisesRegex(ValueError, "复算客观"):
            self.check()

    def test_no_technical_points(self):
        self.data.update(criteria=[], technical_total=0)
        self.prepare()
        self.assertIn("无主观技术分", self.check())

    def test_revision(self):
        self.prepare()
        risk = self.roles["执行"]["items"]["H6"]
        risk.update(status="返工")
        with self.assertRaisesRegex(ValueError, "未分派"):
            self.check()
        new = self.root/"next.json"
        with self.assertRaisesRegex(ValueError, "责任岗"):
            self.call("revise", self.path, new)
        risk.update(owner="delivery")
        self.save()
        self.call("revise", self.path, new)
        self.path = new
        self.data = panel.load(new)
        self.assertEqual(self.data["revision"], 2)
        self.assertNotIn("reviews", self.data)
        self.prepare()
        with self.assertRaisesRegex(ValueError, "复测"):
            self.check()
        self.data["rechecks"]["执行:H6"].update(change="调整时间", retest="核过版本和原文")
        self.assertIn("六岗模拟记录通过", self.check())


if __name__ == "__main__":
    unittest.main()
