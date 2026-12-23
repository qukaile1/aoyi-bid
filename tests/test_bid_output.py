"""Synthetic section dispatch, independent of the underlying project and its evidence."""
import unittest
from test_routing import fragment, p


def build(heading, request, constraints=()):
    data = fragment()
    data["chapters"][0]["subs"][0]["name"] = heading
    data["requirement_text"]["A"] = request
    data["constraints"] = list(constraints)
    return p.build(data, "none", None, fragment=True)


class BidOutput(unittest.TestCase):
    def test_prose_boundary_and_restricted_scope(self):
        plan = build("视频脚本表", "逐段标出字幕和现场声音")
        for key, delta in (("core", False), ("1", True), ("1.1", True), ("1.3", False)):
            info, _ = p.packet(plan, key, delta)
            self.assertIn("编标自查", info["copy_scope"])
        chapter = p.packet(plan, "1", True)[0]["sections"]
        self.assertEqual(list(chapter["1.1"]["tables"]), ["script"])
        self.assertNotIn("tables", chapter["1.2"])
        self.assertNotIn("board", chapter["1.1"].get("visuals", {}))

    def test_tables_separate_from_art(self):
        task = build("分镜头表", "仅交分镜头表")["tasks"]["1.1"]
        self.assertEqual(list(task["tables"]), ["shots"])
        self.assertNotIn("board", task.get("visuals", {}))
        task = build("宣传片分镜头表", "分镜表与逐镜关键帧")["tasks"]["1.1"]
        self.assertIn("board", task["visuals"])
        self.assertEqual(list(task["tables"]), ["shots"])
        task = build("视频脚本与分镜头", "不需要出图")["tasks"]["1.1"]
        self.assertEqual(set(task["tables"]), {"script", "shots"})
        self.assertNotIn("board", task.get("visuals", {}))

    def test_script_table_request_does_not_require_frames(self):
        task = build("视频脚本", "只需提交视频脚本，用表格呈现")["tasks"]["1.1"]
        self.assertEqual(list(task["tables"]), ["script"])
        self.assertNotIn("board", task.get("visuals", {}))

    def test_staff_and_bidder_evidence(self):
        task = build("人员分工", "明确协作岗位及成果")["tasks"]["1.1"]
        self.assertEqual(list(task["tables"]), ["staff"])
        plan = build("同类业绩", "提供合同复印件")
        task = p.packet(plan, "1.1")[0]["task"]
        self.assertNotIn("tables", task)
        self.assertIn("original", task["visuals"])
        self.assertIn("合同服务", p.packet(plan, "1.1")[0]["copy_scope"])

    def test_restrictions(self):
        for heading, req, limits in (
            ("摄制组分工", "照填指定原表", []),
            ("岗位职责", "提供说明", ["不得使用表格"]),
            ("短片脚本", "仅用自然段说明", []),
            ("短片创意", "无需提供分镜头表", []),
            ("既有文稿", "只检查视频脚本", []),
            ("已提供脚本", "采购人提供拍摄脚本", []),
        ):
            with self.subTest(req=req):
                self.assertNotIn("tables", build(heading, req, limits)["tasks"]["1.1"])

    def test_checked_dispatch_carries_expected_outputs(self):
        plan = build("视频脚本与主创意", "交分镜头表、九宫格分镜图和独立关键帧")
        keys = {"board", "shots", "grid", "idea", "script"}
        self.assertEqual(keys, set(p.packet(plan, "core")[0]["outputs"]["1.1"]))
        self.assertEqual(keys, set(p.trace_template(plan, None)["sections"]["1.1"]["outputs"]))
        self.assertNotIn("outputs", plan["tasks"]["1.3"])
        restricted = build("分镜画面", "交逐镜原图", ["无需九宫格"])["tasks"]["1.1"]
        self.assertEqual(set(restricted["outputs"]), {"board", "shots"})
        self.assertNotIn("九宫格", restricted["visuals"]["board"]["action"])

    def test_contact_sheet_only(self):
        plan = build("分镜总览", "仅提供一张九宫格分镜图")
        task = plan["tasks"]["1.1"]
        self.assertEqual(set(task["outputs"]), {"grid"})
        self.assertNotIn("shots", task.get("tables", {}))
        self.assertIn("仅交", task["visuals"]["board"]["action"])
