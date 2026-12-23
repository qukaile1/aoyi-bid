"""Six synthetic briefs exercise section dispatch, never model or library access."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import propagation as p


def brief(delivery, rows, mode="sample", scene="public", limits=()):
    """Give every row its own requirement unless a shared ID is supplied."""
    subs, requirements = [], {}
    for i, (heading, requirement, *shared) in enumerate(rows):
        key = shared[0] if shared else f"r{i}"
        requirements[key] = requirement
        subs.append(dict(name=heading, req=[key]))
    data = dict(
        package="regression", revision=1, proposal_start=dict(mode="fresh", reply="从头策划"),
        communication=dict(mode=mode, delivery=delivery, scene=[scene], blind=True, ningxia=False,
                           audience="市民", goal="了解开放时间", barrier="场次差异", measure="到场率"),
        requirement_text=requirements, constraints=list(limits),
        chapters=[dict(name="服务内容", source="演练文件第2页", max=None, subs=subs)],
    )
    return p.build(data, "none", None, fragment=True)


class V6Routing(unittest.TestCase):
    def test_government_event_reworded_timeline_and_staff(self):
        plan = brief("event", [
            ("实施安排", "列出筹备、制作、上线、验收各阶段起止时间和前后依赖"),
            ("执行保障", "列出谁负责现场拍摄、谁负责剪辑、何时移交原片"),
            ("人员分工", "明确各岗位职责和交接事项"),
            ("项目排期", "提交从筹备到验收的进度计划表"),
        ])
        items = p.packet(plan, "core")[0]["outputs"]
        self.assertEqual(items["1.1"], items["1.4"])
        self.assertEqual(items["1.2"], items["1.3"])
        self.assertEqual(set(items["1.1"]), {"schedule"})
        self.assertEqual(set(items["1.2"]), {"staff"})
        self.assertEqual(plan["visuals"]["schedule"]["sections"], ["1.1", "1.4"])
        self.assertIn("staff", plan["tasks"]["1.2"]["routing_basis"])

    def test_tourism_campaign_concept_and_carrier(self):
        rows = [
            ("传播主线", "提炼目的地口号，给出游客参与的互动玩法"),
            ("载体延展", "模拟品牌图案在公交站灯箱上的应用效果"),
        ]
        plan = brief("brand", rows, scene="tourism")
        self.assertIn("idea", plan["tasks"]["1.1"]["outputs"])
        self.assertEqual(plan["visuals"]["art"]["sections"], ["1.2"])
        self.assertIn("art", plan["tasks"]["1.2"]["outputs"])
        limited = brief("brand", rows, scene="tourism", limits=["禁止使用生成式AI"])
        self.assertNotIn("art", limited["visuals"])
        self.assertIn("idea", limited["tasks"]["1.1"]["outputs"])

    def test_film_script_shot_sheet_and_images_have_distinct_scopes(self):
        rows = [
            ("声画安排", "按时段列出画面动作、解说和字幕，另交关键帧"),
            ("导演说明", "注明每个镜头的景别、运镜、动作与秒数，不需要出图"),
        ]
        plan = brief("film", rows)
        self.assertTrue({"script", "shots", "board", "grid"} <= set(plan["tasks"]["1.1"]["outputs"]))
        self.assertEqual(set(plan["tasks"]["1.2"]["outputs"]), {"shots"})
        self.assertIn("script", p.trace_template(plan, None)["sections"]["1.1"]["outputs"])
        limited = brief("film", rows, limits=["禁止使用表格", "不得出图"])
        for task in limited["tasks"].values():
            self.assertFalse(task.get("outputs"))

    def test_social_calendar_is_scoped_and_approval_is_not_new_production(self):
        plan = brief("social", [
            ("日常运营", "逐周规划栏目选题、发布日期及渠道"),
            ("审核", "只审核已有海报、视频脚本和主创意，不负责制作"),
            ("数据汇总", "统计每周发布内容数量、净增粉丝及累计播放量"),
        ])
        self.assertEqual(plan["visuals"]["schedule"]["sections"], ["1.1"])
        self.assertFalse(plan["tasks"]["1.2"].get("outputs"))
        self.assertFalse(plan["tasks"]["1.3"].get("outputs"))

    def test_exhibition_model_and_distinct_shared_responsibilities(self):
        shared = "说明各阶段责任人和成果交接，列明各工序的起止日期与依赖"
        plan = brief("event", [
            ("展示空间", "提交同一三维模型的多视角效果图"),
            ("公共区", shared, "shared"),
            ("内场", shared, "shared"),
            ("落地交接", "各阶段由谁牵头、谁配合、完成后交给谁"),
        ])
        self.assertEqual(plan["visuals"]["model"]["sections"], ["1.1"])
        self.assertNotIn("schedule", plan["visuals"])
        self.assertFalse(plan["tasks"]["1.2"].get("outputs"))
        self.assertFalse(plan["tasks"]["1.3"].get("outputs"))
        self.assertIn("staff", plan["tasks"]["1.4"]["outputs"])

    def test_media_execution_respects_provided_material_and_prior_timetable(self):
        plan = brief("buying", [
            ("媒体资源", "仅投放采购人提供的成片和灯箱主视觉，不另做视频脚本，按既有排期表执行"),
            ("监播", "按核准进度提供车身广告上刊实拍照片，查看应用效果"),
            ("固定版式", "沿用原表，列出各岗位负责人和交接要求"),
            ("另行安排", "制定各渠道投放排期表"),
        ], mode="execute")
        self.assertEqual(set(plan["visuals"]), {"schedule"})
        self.assertEqual(plan["visuals"]["schedule"]["sections"], ["1.4"])
        for pos in ("1.1", "1.2", "1.3"):
            self.assertFalse(plan["tasks"][pos].get("outputs"))

    def test_limits_also_block_implicit_recommendations(self):
        for limit in ("仅提交文字段落", "按规定模板", "不得以表格呈现"):
            with self.subTest(limit=limit):
                plan = brief("event", [("交接", "列明各阶段责任人、协作人员及交接成果")], limits=[limit])
                self.assertNotIn("staff", plan["tasks"]["1.1"].get("outputs", {}))
        plan = brief("event", [("时间安排", "列出各阶段工期、先后顺序")], limits=["不得使用图表"])
        self.assertNotIn("schedule", plan["visuals"])

    def test_no_creation_when_only_reviewing_or_placing_an_existing_asset(self):
        for req in ("仅审核既有视频脚本、画面和海报", "纯投放，沿用原版视频脚本和分镜图"):
            plan = brief("film", [("素材清单", req)])
            self.assertFalse(plan["tasks"]["1.1"].get("outputs"))
        plan = brief("brand", [("应用示意", "展示主题图案在车身的应用效果")], limits=["不得调用内置生图工具"])
        self.assertNotIn("art", plan["visuals"])

    def test_shared_restriction_without_repeating_positive_work(self):
        shared = "禁止使用表格，禁止使用生成式AI"
        plan = brief("event", [
            ("岗位职责", shared, "c"),
            ("主视觉与场景样机", shared, "c"),
        ])
        self.assertFalse(plan["tasks"]["1.1"].get("outputs"))
        self.assertNotIn("art", plan["visuals"])
