"""Local visual assignments from synthetic briefs. No real files, artwork or service calls."""
from pathlib import Path
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"
sys.path.insert(0, str(SCRIPTS))
import propagation
from visuals import bind_sources, pick, plan_visuals


def task(heading, **fields):
    return dict({"heading": heading, "chapter": "交付", "task": "story",
                 "jobs": [], "mode": "sample", "req": []}, **fields)


class VisualScheduleTests(unittest.TestCase):
    def test_dispatch(self):
        raw = dict(
            package="sample", revision=1, proposal_start=dict(mode="fresh", reply="从头策划"),
            communication=dict(mode="sample", delivery="other", scene=[], blind=True, ningxia=False,
                               audience="观众", goal="找到活动", barrier="入口不清", measure="完成率"),
            requirement_text={"A": "提交项目 Roadmap 与甘特图", "B": "交接流程图",
                              "C": "创意飞机稿、场景样机和视觉 Demo"},
            chapters=[dict(name="项目实施", source="练习文件第2页", max=None, best="逐项可复核",
                           subs=[dict(name="总排期", req=["A"]), dict(name="审核", req=["B"]),
                                 dict(name="视觉表达", req=["C"])])],
        )
        plan = propagation.build(raw, "none", None, fragment=True)
        rows = plan["visuals"]
        self.assertEqual(set(rows), {"schedule", "flow", "art", "demo"})
        self.assertEqual(rows["schedule"]["sections"], ["1.1"])
        self.assertEqual(rows["schedule"]["method"], "native")
        self.assertEqual(plan["tasks"]["1.1"]["visuals"]["schedule"]["guide"], "references/schedule.md")
        self.assertEqual(rows["flow"]["method"], "svg")
        self.assertEqual(rows["flow"]["sections"], ["1.2"])
        for key in ("art", "demo"):
            self.assertEqual(rows[key]["method"], "imagegen")
            self.assertEqual(rows[key]["sections"], ["1.3"])
            self.assertIn("Codex 内置生图", rows[key]["action"])
            self.assertNotIn("Google Imagen", rows[key]["action"])

    def test_scheduling_with_no_new_creative(self):
        for text in ("传播节奏图", "内容日历", "项目路线图", "项目排期", "分钟级换场",
                     "提供投放排期表", "制作进度计划表", "Roadmap", "宣传片拍摄排期表", "排期泳道图"):
            with self.subTest(text=text):
                self.assertEqual(pick(task("", jobs=["film"]), text, False), ["schedule"])
                self.assertEqual(pick(task("", mode="execute", footage_scope="placement"),
                                      text, True), ["schedule"])
        self.assertEqual(pick(task(""), "技术路线图", False), ["map"])
        self.assertEqual(pick(task(""), "宣传片分镜与发布排期表", False), ["schedule", "board"])
        self.assertEqual(pick(task("", task="proof"), "项目排期表", False), ["original"])

    def test_scope(self):
        for text in ("核对原排期表", "禁止另交甘特图", "投放由甲方确认排期", "按指定排期表执行",
                     "仅需文字说明项目排期", "项目路线图只提交文字说明", "不要求项目路线图"):
            with self.subTest(text=text):
                self.assertEqual(pick(task(""), text, False), [])
        self.assertEqual(pick(task(""), "不要求项目路线图，但需内容日历", False), ["schedule"])
        self.assertEqual(pick(task(""), "无需海报，提交甘特图", False), ["schedule"])
        self.assertEqual(pick(task(""), "场景样机和排期表", True), ["schedule"])

    def test_gen_ban_does_not_block_native_schedule(self):
        t = task("入围飞机稿、关键帧和项目路线图", interfaces={"A": {"scope": "design"}})
        plan = dict(tasks={"1.1": t}, requirements={}, constraints=["不得使用生成式 AI"])
        data = {"chapters": [{"subs": [{}]}]}
        self.assertEqual(set(plan_visuals(plan, data)), {"schedule"})
        self.assertNotIn("Imagen", t["interfaces"]["A"]["action"])
        data["chapters"][0]["subs"][0].update(visuals=["schedule", "board"], basis="测试")
        with self.assertRaises(ValueError):
            plan_visuals(plan, data)

    def test_overrides_and_shared_requirements(self):
        t = task("手作体验", req=["A"])
        plan = dict(tasks={"1.1": t, "1.2": task("排期表", req=["A"])},
                    requirements={"A": "逐日内容日历与主视觉"})
        data = {"chapters": [{"subs": [{}, {}]}]}
        self.assertEqual(plan_visuals(plan, data)["schedule"]["sections"], ["1.2"])
        self.assertNotIn("visuals", t)
        plan["constraints"] = ["仅提交文字，禁止绘制图表"]
        data["chapters"][0]["subs"][0].update(visuals=["schedule"], basis="测试")
        with self.assertRaises(ValueError):
            plan_visuals(plan, data)

    def test_svg_cannot_substitute_for_artwork(self):
        for kind in ("主视觉", "包装", "文创", "海报", "视觉样稿", "分镜", "交互界面"):
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "SVG"):
                bind_sources(dict(kind=kind, render="svg"), {}, None, None, {}, None)
        # Legacy records without render still use the existing portfolio checks.
        bind_sources(dict(kind="主视觉"), {}, None, None, {}, None)
