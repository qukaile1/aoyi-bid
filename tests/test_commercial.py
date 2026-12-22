"""Synthetic local commercial review fixtures. No real qualifications or quotations."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import commercial as c


def demo(folder):
    d = c.template("demo-01")
    d.update(bidder="合成样例单位甲", as_of="2026-10-20", basis="合成清单第 1 条，含税总价，逐行取分",
             cap=2500, cap_basis="模拟第 1 条上限 2500 元", declared_gross=2120,
             evidence_scope="模拟资格一项、服务案例一项，全部为虚构测试数据")
    d["proofs"].clear()
    for key, kind, content in [("Q", "资格", "有效期至 2026-10-20"), ("C", "合同", "演练 A，签约 2026-03-05，1000 元"),
                               ("A", "验收", "演练 A，验收 2026-04-01"), ("K", "询价", "演练摄影每场未税 700 元")]:
        name = f"mock-commercial-{key}.txt"
        data = f"虚构测试材料，不可用于投标。合成样例单位甲，{kind}，{content}。".encode()
        (folder/name).write_bytes(data)
        doc = dict(kind=kind, file=name, location="第 1 行", review="模拟核对 "+content,
                   sha256=hashlib.sha256(data).hexdigest(), holder=d["bidder"],
                   valid_from=None, valid_until=d["as_of"] if key == "Q" else None)
        if key in ("C", "A"):
            doc.update(contract="演练 A")
        d["proofs"][key] = doc
    d["qualifications"] = [dict(basis="模拟第 2 条", kind="资格", proof="Q")]
    d["requirements"] = [dict(id="L1", source="模拟第 3 条", unit="场", qty=2, unit_cap=1100)]
    d["quote"] = [dict(id="L1", unit="场", qty=2, unit_gross=1060, rate="0.06", line_gross=2120,
                       costs=[dict(name="摄影", qty=2, unit_net=700, proof="K")])]
    d["cases"] = [dict(id="C1", contract="演练 A", tags=["摄影"], dates={"验收": "2026-04-01"},
                       amount=1000, proofs=["C", "A"])]
    d["case_rules"] = [dict(basis="模拟第 4 条", tags=["摄影"], event="验收", start="2026-01-01", end=None,
                            minimum=1000, kinds=["合同", "验收"], count=1, selected=["C1"])]
    d["score"] = dict(mode="lowest_ratio", confirmed=True, basis="模拟第 5 条，最低有效价比例法",
                      weight=20, places=2, rounding="half_up", deduction=0, others=[1908, 2200])
    return d


class Commercial(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root/"commercial.json"
        self.data = demo(self.root)

    def invoke(self, action="check"):
        self.path.write_text(json.dumps(self.data), encoding="utf-8")
        with redirect_stdout(io.StringIO()) as out:
            c.main([action, str(self.path)])
            return out.getvalue()

    def test_check(self):
        out = self.invoke()
        self.assertIn("折算税额 120.00", out)
        self.assertIn("未税成本 1400.00", out)
        self.assertIn("估算差额 600.00", out)
        self.assertIn("差额率 30.00%", out)
        self.assertIn("模拟价格分 18.00", out)
        self.assertIn("模拟价格分 20.00", out)
        self.assertIn(self.data["proofs"]["Q"]["sha256"], self.invoke("hashes"))
        with self.assertRaises(FileExistsError):
            c.main(["init", str(self.path)])

    def test_no_autofill(self):
        for key, value in [("qty", 1), ("qty", True), ("qty", 0), ("unit", "份"),
                           ("unit_gross", "-1"), ("unit_gross", "1e5"), ("unit_gross", None),
                           ("line_gross", 2121), ("rate", 6), ("costs", []), ("rate", "NaN")]:
            with self.subTest(key=key, value=value):
                self.data = demo(self.root)
                self.data["quote"][0][key] = value
                with self.assertRaises(ValueError):
                    self.invoke()

    def test_caps_and_missing_lines(self):
        self.data["cap"] = 2100
        with self.assertRaisesRegex(ValueError, "总限价"):
            self.invoke()
        self.data["cap"] = None
        self.data["requirements"][0]["unit_cap"] = 1000
        with self.assertRaisesRegex(ValueError, "单价限价"):
            self.invoke()
        self.data["requirements"].append(dict(id="L2"))
        with self.assertRaisesRegex(ValueError, "缺项"):
            self.invoke()

    def test_expiry_and_stale(self):
        doc = self.data["proofs"]["Q"]
        doc["valid_until"] = "2026-10-19"
        with self.assertRaisesRegex(ValueError, "已过期"):
            self.invoke()
        doc["valid_until"] = None
        (self.root/doc["file"]).write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "变更"):
            self.invoke()
        doc["file"] = "../external"
        with self.assertRaisesRegex(ValueError, "本包目录"):
            self.invoke()

    def test_screen(self):
        self.data["proofs"]["C"]["holder"] = "合成样例单位乙"
        self.assertIn("主体不匹配", self.invoke("match"))
        with self.assertRaisesRegex(ValueError, "筛选条件"):
            self.invoke()
        self.data = demo(self.root)
        self.data["cases"][0]["dates"]["验收"] = "2027-04-01"
        self.assertIn("日期不符", self.invoke("match"))
        self.data = demo(self.root)
        self.data["cases"].append(dict(self.data["cases"][0], id="C2"))
        self.data["case_rules"][0]["selected"].append("C2")
        with self.assertRaisesRegex(ValueError, "重复计入"):
            self.invoke()

    def test_other_formula(self):
        rule = self.data["score"]
        for key, val in [("confirmed", False), ("mode", "other"), ("rounding", "floor"),
                         ("places", 9), ("deduction", "0.1"), ("others", [0]), ("others", [])]:
            with self.subTest(key=key, value=val):
                self.data["score"] = dict(rule, **{key: val})
                with self.assertRaises((ValueError, KeyError)):
                    self.invoke()
        self.data["score"] = dict(mode="none", basis="模拟不设价格分")
        self.assertNotIn("模拟价格分", self.invoke())

    def test_nonpositive_margin(self):
        self.data["quote"][0]["costs"][0]["unit_net"] = 1000
        with self.assertRaisesRegex(ValueError, "人工复核"):
            self.invoke()

    def test_adjustment_requires_bidder_proof(self):
        self.data["score"].update(deduction="0.10", deduction_proof="Q")
        out = self.invoke()
        self.assertIn("本方评审价 1908.00", out)
        self.assertIn("估算差额 600.00", out)
        self.assertEqual(out.count("模拟价格分 20.00"), 2)
        self.data["proofs"]["Q"]["holder"] = "其他测试主体"
        self.data["qualifications"] = []
        with self.assertRaisesRegex(ValueError, "主体不匹配"):
            self.invoke()

    def test_round_lines_before_sum(self):
        self.data["quote"][0].update(unit_gross="0.5025", line_gross="1.01", rate=0)
        self.data["quote"][0]["costs"][0].update(unit_net="0.0025")
        self.data["quote"].append(dict(self.data["quote"][0], id="L2"))
        self.data["requirements"].append(dict(self.data["requirements"][0], id="L2"))
        self.data["declared_gross"] = "2.02"
        out = self.invoke()
        self.assertIn("未税成本 0.02", out)
        self.assertIn("估算差额 2.00", out)
        self.data["declared_gross"] = "2.01"
        with self.assertRaisesRegex(ValueError, "含税总价与分项不符"):
            self.invoke()

    def test_empty_init_and_no_case_scope(self):
        self.data = c.template("demo-01")
        with self.assertRaises(ValueError):
            self.invoke()
        self.data = demo(self.root)
        self.data.update(cases=[], case_rules=[], qualifications=[], evidence_scope="演练仅核价格")
        self.assertIn("估算差额 600.00", self.invoke())
        self.data["proofs"]["K"]["valid_from"] = "2026-10-22"
        with self.assertRaisesRegex(ValueError, "未生效"):
            self.invoke()
