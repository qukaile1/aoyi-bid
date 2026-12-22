"""Synthetic topic, dispatch and page-boundary checks. No network or internal data."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import ima_reader as reader
import pages
import propagation as p


def fragment():
    return dict(
        package="sample", revision=1, proposal_start=dict(mode="fresh", reply="从头策划"),
        communication=dict(mode="sample", delivery="other", scene=[], blind=True, ningxia=False,
                           audience="参观者", goal="找到场次", barrier="入口不清", measure="测试完成率"),
        requirement_text={"A": "短片重点镜头连贯", "B": "报名页满额可改选", "C": "审核退回路径清晰"},
        chapters=[dict(name="创作分工", source="演练文件第3页", max=None,
                       best="关键镜头连贯、满额可改选和审核退回路径清晰",
                       subs=[dict(name="短片分镜", req=["A"]), dict(name="可点击报名页", req=["B"]),
                             dict(name="审核流程示意", req=["C"])])],
    )


class Routing(unittest.TestCase):
    def test_fragment_and_roles(self):
        with patch.object(reader, "read_topics") as lookup:
            plan = p.build(fragment(), "none", None, fragment=True)
            lookup.assert_not_called()
        for kind, section in (("board", "1.1"), ("prototype", "1.2"), ("flow", "1.3")):
            self.assertEqual(plan["visuals"][kind]["sections"], [section])
        self.assertIn("film", plan["tasks"]["1.1"]["jobs"])
        self.assertEqual(plan["assignments"]["interaction"]["sections"], ["1.2"])
        self.assertEqual(plan["tasks"]["1.2"]["interfaces"]["B"]["scope"], "design")
        self.assertEqual(plan["tasks"]["1.3"]["visuals"]["flow"]["method"], "svg")

    def test_review_scope_follows_the_requested_deliverables(self):
        src = fragment()
        src["requirement_text"]["A"] = "提交宣传片拍摄排期表"
        src["chapters"][0]["subs"][0]["name"] = "宣传片拍摄排期表"
        plan = p.build(src, "none", None, fragment=True)
        schedule = p.packet(plan, "1.1")[0]
        self.assertEqual(set(schedule["task"]["visuals"]), {"schedule"})
        self.assertIn("schedule_review", schedule["assignments"])
        self.assertIn("references/schedule.md", schedule["guides"])
        for key in ("creative_review", "film", "sample"):
            self.assertNotIn(key, schedule["assignments"])
        artwork = p.packet(plan, "1.2")[0]
        self.assertEqual(artwork["assignments"]["creative_review"]["sections"], ["1.2"])
        self.assertNotIn("schedule_review", artwork["assignments"])
        self.assertNotIn("references/schedule.md", artwork["guides"])
        self.assertNotIn("creative_review", p.packet(plan, "1.3")[0]["assignments"])

    def test_change_scope_versus_pagination(self):
        raw = fragment()
        plan = p.build(raw, "none", None, fragment=True)
        for field, value in (("mode", "execute"), ("write", "仅播现有片段"), ("jobs", ["delivery"])):
            changed = deepcopy(raw)
            changed["chapters"][0]["subs"][0][field] = value
            with self.assertRaisesRegex(ValueError, "1.1"):
                p.verify_plan(plan, changed)
        raw["chapters"][0]["subs"][0]["pages"] = 5
        p.verify_plan(plan, raw)

    def test_explicit_scope(self):
        with patch.object(reader, "KB", ""), patch.object(reader, "_cli") as cli, patch.object(reader, "_mirror") as local:
            code = sorted(reader.MD)[0]
            self.assertEqual(reader.read_topics(code)[code]["status"], "unavailable")
            self.assertEqual(reader.read_topics(code, offline=True, mirror="missing")[code]["status"], "unavailable")
            cli.assert_not_called()
            local.assert_not_called()

    def test_denial_does_not_use_mirror(self):
        code = sorted(reader.MD)[0]
        with patch.multiple(reader, KB="test", ZONE="texts", METHOD="examples"), patch.object(
            reader, "_cli", side_effect=reader.Stop("denied")
        ), patch.object(reader, "_mirror") as local:
            self.assertEqual(reader.read_topics(code, mirror="missing")[code]["detail"], "denied")
            local.assert_not_called()

    def test_blind_terms(self):
        raw = fragment()
        raw["communication"]["blind_terms"] = "invalid"
        with self.assertRaisesRegex(ValueError, "匿名"):
            p.build(raw, "none", None, fragment=True)

    def test_page_edges(self):
        self.assertEqual(pages.locate(["主备", "切换"], "主备切换"), [(1, 2)])
        self.assertEqual(pages.locate(["主备", "", "切换"], "主备切换"), [])
        self.assertEqual(pages.locate(["主备", "切换", "主备切换"], "主备切换"), [(1, 2), (3, 3)])
