"""V6 全量适用性。使用合成输入，不取材、不联网、不触发实际制作。"""
import contextlib
from copy import deepcopy
import io
from pathlib import Path
import sys
import unittest

SKILL = Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid"
sys.path.insert(0, str(SKILL / "scripts"))
import deliverables
import propagation
import registry
import visuals


def plan(rows, mode="sample", delivery="event", fragment=False):
    reqs = {str(i): text for i, (_, text) in enumerate(rows)}
    subs = [dict(name=name, req=[str(i)], pages=1, why="对照采购要求", write="回答本节",
                 proof="交付物及记录") for i, (name, _) in enumerate(rows)]
    raw = dict(package="exercise", revision=1, technical_total=5,
               proposal_start={"mode": "fresh", "reply": "从头策划"},
               communication=dict(mode=mode, delivery=delivery, scene=["public"], blind=True,
                                  ningxia=False, audience="市民", goal="到场", barrier="时间不清",
                                  measure="到场记录"),
               requirements=list(reqs), requirement_text=reqs,
               chapters=[dict(name="项目方案", max=5, source="合成说明第1页", best="分项完整", subs=subs)],
               locked_outline=[dict(name="项目方案", max=5, subs=[r[0] for r in rows])])
    with contextlib.redirect_stdout(io.StringIO()):
        return propagation.build(raw, "none", None, fragment=fragment)


class Registry(unittest.TestCase):
    def test_complete_catalog_includes_every_routed_output_and_real_guides(self):
        self.assertEqual(set(registry.OUTPUT_KEYS), set(deliverables.LABELS) | set(visuals.ROUTES))
        self.assertTrue(set(registry.OUTPUT_KEYS.values()) <= registry.CATALOG.keys())
        result = plan([("岗位职责", "分别列出各岗位职责和交接时间")])
        prior = deepcopy(result)
        rows = registry.profile(result)
        self.assertEqual(result, prior)
        self.assertEqual(result["capabilities"], rows)
        self.assertEqual(list(registry.CATALOG), list(rows))
        for key, spec in registry.CATALOG.items():
            with self.subTest(key=key):
                self.assertTrue((SKILL / spec["guide"]).is_file())
                self.assertTrue(spec["label"] and spec["owner"])
                self.assertIn(spec["stage"], ("intake", "art", "plan", "draft", "bulk", "business", "review", "assembly"))
                self.assertIn(rows[key]["status"], ("必须执行", "建议执行", "不适用", "需人工确认"))
                self.assertGreater(len(rows[key]["reason"]), 4)
                self.assertTrue(set(rows[key]["sections"]) <= result["tasks"].keys())
        for key in ("intake", "scoring", "sample", "staff", "performance", "commercial",
                    "rehearsal", "panel", "official", "volume"):
            self.assertEqual(rows[key]["status"], "必须执行")

    def test_scope_and_suggestion(self):
        result = plan([("执行保障", "列出谁负责现场拍摄、谁负责剪辑、何时移交原片"),
                       ("执行计划", "列出筹备、制作、上线、验收各阶段起止时间和前后依赖")])
        rows = result["capabilities"]
        self.assertEqual(rows["staff"]["sections"], ["1.1"])
        self.assertEqual(rows["schedule"]["sections"], ["1.2"])
        self.assertEqual(rows["gantt"]["status"], "建议执行")
        self.assertEqual(rows["creative"]["status"], "不适用")
        for key in ("script", "grid", "clip", "board"):
            self.assertEqual(rows[key]["status"], "不适用")
        rows = plan([("履约安排", "明确各阶段起止时间并提交甘特图")])["capabilities"]
        self.assertEqual(rows["gantt"]["status"], "必须执行")

    def test_proof_and_placement_do_not_assign_creative_work(self):
        for title, text in (("媒体版位", "纯投放，沿用原版视频脚本和分镜图"),
                            ("历史业绩", "同类合同复印件及验收证明"),
                            ("复核", "只审核已有海报、视频脚本和主创意")):
            with self.subTest(title=title):
                rows = plan([(title, text)])["capabilities"]
                for key in ("creative", "strategy", "art", "mockup", "creative_review", "grid", "model"):
                    self.assertEqual(rows[key]["status"], "不适用")

    def test_review_reuse_uncertainty_and_contact_sheet_only(self):
        job = plan([("主创意", "主视觉与场景样机")], delivery="brand")
        for key in ("creative", "strategy", "propagation", "creative_review", "art", "mockup"):
            self.assertEqual(job["capabilities"][key]["status"], "必须执行")
        job["start_mode"] = "reuse"
        self.assertEqual(registry.profile(job)["creative"]["status"], "不适用")
        self.assertEqual(registry.profile(job)["creative_review"]["status"], "必须执行")
        pending = plan([("设计", "是否需要场景样机待确认")])["capabilities"]
        self.assertEqual(pending["mockup"]["status"], "需人工确认")
        part = plan([("分镜预览", "仅交九宫格分镜图")], delivery="film", fragment=True)
        partial = registry.profile(part)
        self.assertEqual(partial["grid"]["status"], "必须执行")
        for key in ("shots", "board", "creative", "panel", "volume", "commercial"):
            self.assertEqual(partial[key]["status"], "不适用")

    def test_unknown_output_cannot_disappear(self):
        result = plan([("技术", "工作安排")])
        result["tasks"]["1.1"]["outputs"] = {"unsupported": "未知实物"}
        with self.assertRaisesRegex(ValueError, "缺少已派类型"):
            registry.profile(result)
