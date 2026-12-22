"""Original draft fidelity, two-part output and shared pages. Synthetic local files only."""
import contextlib
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from test_routing import fragment, p
import official_word as word
import review_bid


class Original(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.infile = self.base / "方案.md"
        self.infile.write_text("周末两场，凭预约码入场。", encoding="utf-8")
        data = self.data = fragment()
        data["proposal_start"] = dict(mode="reuse", reply="按这份原方案深化")
        data["proposal"] = {"direction":"读者可选择周末两场活动", "files":{self.infile.name:p.digest(self.infile)}}
        self.sub = data["chapters"][0]["subs"][1]
        data["chapters"][0]["subs"] = [self.sub]
        self.sub["expand"] = dict(file=self.infile.name, where="首段", keep="周末两场",
                                  quote="周末两场，凭预约码入场", fixed=["两场"], add="满额时保留原选项")

    def build(self):
        return p.build(self.data, "none", None, fragment=True, folder=self.base)

    def test_assignment_has_anchor(self):
        d = self.build()
        packet, refs = p.packet(d, "1.1")
        self.assertEqual(packet["direction"], self.data["proposal"]["direction"])
        self.assertEqual(packet["task"]["expand"], self.sub["expand"])
        self.assertEqual(refs, [])
        self.assertEqual(p.packet(d, "1", True)[0]["sections"]["1.1"]["expand"], self.sub["expand"])
        new = deepcopy(self.data)
        new["proposal"]["direction"] = "已改主线"
        with self.assertRaisesRegex(ValueError, "重审|变化"):
            p.verify_plan(d, new)

    def test_no_source_or_invented_quote(self):
        with patch.object(p,"material") as lookup:
            self.sub["expand"]["quote"] = "未举行的另一活动"
            with self.assertRaisesRegex(ValueError, "找不到"):
                p.build(self.data,"ima",None,fragment=True,folder=self.base)
            lookup.assert_not_called()
        del self.sub["expand"]
        with self.assertRaisesRegex(ValueError,"扩写"):
            self.build()
        self.data["proposal"]=None
        with self.assertRaisesRegex(ValueError,"原方案"):
            self.build()

    def test_replacement(self):
        d = self.build()
        path = self.base / "signal.json"
        path.write_text(json.dumps(d),encoding="utf-8")
        self.infile.write_text("改期到下月",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"原方案已更换"):
            p.open_map(path)
        with self.assertRaisesRegex(ValueError,"原方案已更换"):
            self.build()

    def test_new_requirement_not_in_original(self):
        self.sub["expand"] = dict(required_by="A", gap="未约定改选办法", add="补改选路径")
        with self.assertRaisesRegex(ValueError,"本节采购要求"):
            self.build()
        self.sub["expand"]["required_by"] = "B"
        self.assertEqual(self.build()["tasks"]["1.1"]["expand"]["required_by"],"B")

    def test_reviewed_image(self):
        item = self.sub["expand"]
        item["visual"] = item.pop("quote")
        self.assertIn("visual", self.build()["tasks"]["1.1"]["expand"])

    def test_draft_preserves_decision(self):
        d = self.build()
        trace = p.trace_template(d,None)
        item = trace["sections"]["1.1"]
        self.assertEqual(item["retain"],"")
        item.update(file="技术标.md", quote="满额时允许改选场次", evidence="以核验记录复查",
                    change="增加满额提示", review="对照原案核对场次和预约方式")
        loc = self.base / item["file"]
        loc.write_text("读者可从周末两场活动中任选一场。满额时允许改选场次。以核验记录复查。",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"原方案决定"):
            p.check(d,trace,self.base)
        item["retain"]="读者可从周末多场活动中任选一场"
        with self.assertRaisesRegex(ValueError,"未保留"):
            p.check(d,trace,self.base)
        item["retain"]="读者可从周末两场活动中任选一场"
        with contextlib.redirect_stdout(io.StringIO()):
            p.check(d,trace,self.base)
        loc.write_text("周末三场。满额时允许改选场次。以核验记录复查。",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"找不到"):
            p.check(d,trace,self.base)


class Scope(unittest.TestCase):
    def test_two_parts(self):
        d=word.style_document()
        for index,name in enumerate(("技术标","商务标","资格标"),1):
            d.add_paragraph(f"第{index}部分　{name}",style="Title")
            d.add_paragraph("一、活动安排",style="Heading 1")
            d.add_paragraph("周末分两场，各场分别核验。")
            self.assertEqual(bool(word.parts_errors(d,"both")),index!=2)
            if index==1:
                self.assertEqual(word.parts_errors(d,"technical"),[])
                self.assertTrue(word.parts_errors(d,"business"))

    def test_no_empty_parts_or_review_titles(self):
        d=word.style_document()
        d.add_paragraph("商务标",style="Title")
        self.assertTrue(word.parts_errors(d,"business"))
        d.add_paragraph("内部审查记录",style="Heading 1")
        d.add_paragraph("内部信息")
        self.assertTrue(word.parts_errors(d,"business"))

    def test_share_page(self):
        a=dict(name="首项",req=["A"],why="简短条件",write="回应时限",proof="承诺书",pages=1)
        b=dict(a,name="次项",pages=0)
        chap=dict(name="服务",max=1,source="演练",best="时限明确",subs=[a,b])
        data=dict(package="test",technical_total=1,requirements=["A"],chapters=[chap],
                  locked_outline=[dict(name="服务",max=1,subs=["首项","次项"])])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(review_bid.check_plan(data)[0],1)
        b["pages"]=-1
        with self.assertRaises(ValueError):
            review_bid.check_plan(data)
