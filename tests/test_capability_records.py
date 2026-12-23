"""Offline unit checks for scope, approvals, versioned evidence and page-level answers."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
                       "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import capabilities as cap


class CapabilityRecords(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.source = self.root / "采购说明.txt"
        self.source.write_text("分段提交说明。活动结束后移交文件。", encoding="utf-8")
        ordered = sorted(cap.CATALOG, key=lambda k: cap.STAGES.index(cap.CATALOG[k]["stage"]))
        self.first, self.later = ordered[0], ordered[-1]
        self.first_stage = cap.CATALOG[self.first]["stage"]
        self.plan = dict(
            package="example", revision=1, seal="map-one",
            requirements={"A": "分段提交说明", "B": "活动结束后移交文件"},
            tasks={"1.1": {"req": ["A", "B"]}, "1.2": {"req": ["B"]}},
            capabilities={k: dict(status="建议执行", reason="项目可选择的辅助工作", sections=[])
                          for k in ordered},
        )
        self.plan["capabilities"][self.first].update(status="必须执行", reason="采购原件规定须完成")
        self.scope, self.replies = cap.templates(self.plan)
        self.scope.update(reviewed_by="编制组", sources=[self.source.name],
                          facts={"交接时点": "活动结束后"}, visual_rules="按原件规定的版式排版")
        for key, item in self.scope["originals"].items():
            item.update(source=self.source.name, location="第一段", section="1.1" if key == "A" else "1.2")
        self.rows = self.scope["capabilities"]
        for key, item in self.rows.items():
            if key != self.first:
                item.update(take=False, reason="采购人负责此项，无须另做")

    def save(self, name, data):
        (self.root / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def seal(self):
        self.save(cap.SCOPE, self.scope)
        with redirect_stdout(StringIO()):
            cap.seal(self.root, self.plan)

    def test_templates_preserve_distinct_requirements_and_shared_answer_choice(self):
        scope, replies = cap.templates(self.plan)
        self.assertEqual(set(scope["capabilities"]), set(cap.CATALOG))
        self.assertEqual(set(scope["originals"]), {"A", "B"})
        self.assertEqual(set(replies["items"]), {"A", "B"})
        self.assertEqual(scope["originals"]["A"]["section"], "1.1")
        self.assertEqual(scope["originals"]["B"]["section"], "")
        self.assertIsNone(scope["capabilities"][self.later]["take"])
        self.assertEqual(cap.check_scope(self.root, self.plan, self.scope), [])
        self.scope["originals"]["A"]["section"] = "1.2"
        self.assertTrue(cap.check_scope(self.root, self.plan, self.scope))
        del self.scope["originals"]["A"]
        with self.assertRaises(ValueError):
            cap.check_scope(self.root, self.plan, self.scope)

    def test_incomplete_catalog_cannot_be_sealed(self):
        del self.rows[self.later]
        with self.assertRaises(ValueError):
            self.seal()
        self.assertFalse((self.root / cap.LOCK).exists())

    def test_mandatory_item_cannot_be_silently_excluded(self):
        self.rows[self.first].update(status="不适用", reason="本轮不打算制作此项")
        with self.assertRaises(ValueError):
            self.seal()
        self.assertFalse((self.root / cap.LOCK).exists())

    def test_recommendation_requires_explicit_choice_and_exclusion_reason(self):
        original = self.plan["capabilities"][self.later]["reason"]
        for take, reason in [(None, original), ("否", original), (0, original), (False, original),
                             (False, "不适用")]:
            with self.subTest(take=take, reason=reason):
                self.rows[self.later].update(take=take, reason=reason)
                self.assertTrue(cap.check_scope(self.root, self.plan, self.scope))
        self.rows[self.later].update(take=True, reason=original)
        self.assertEqual(cap.check_scope(self.root, self.plan, self.scope), [])
        self.assertTrue(cap.active(self.rows[self.later]))

    def test_pending_question_requires_approved_decision(self):
        self.plan["capabilities"][self.later].update(status="需人工确认", reason="需确定资料授权范围")
        row = self.rows[self.later]
        row.update(status="需人工确认", reason="需确定资料授权范围", take=None)
        self.assertTrue(cap.check_scope(self.root, self.plan, self.scope))
        row.update(status="必须执行", reason="已确定按授权范围制作", decision="Q0001")
        for card in [None, dict(state="ask", kind="doubt"), dict(state="hold", kind="major"),
                     dict(state="approve", kind="stage")]:
            with self.subTest(card=card):
                log = SimpleNamespace(items={"Q0001": card} if card else {})
                self.assertTrue(cap.check_scope(self.root, self.plan, self.scope, log))
        approved = SimpleNamespace(items={"Q0001": dict(state="approve", kind="doubt")})
        self.assertEqual(cap.check_scope(self.root, self.plan, self.scope, approved), [])

    def test_locked_scope_rejects_source_facts_or_plan_changes(self):
        self.seal()
        self.assertEqual(cap.locked(self.root, self.plan), self.scope)
        with self.assertRaises(ValueError):
            cap.locked(self.root, dict(self.plan, seal="other"))
        with self.assertRaises(ValueError):
            cap.locked(self.root, dict(self.plan, revision=2))
        before = self.source.read_bytes()
        self.source.write_text("交接时间改为次日。", encoding="utf-8")
        with self.assertRaises(ValueError):
            cap.locked(self.root, self.plan)
        self.source.write_bytes(before)
        self.scope["facts"]["交接时点"] = "次日"
        self.save(cap.SCOPE, self.scope)
        with self.assertRaises(ValueError):
            cap.locked(self.root, self.plan)

    def test_proof_requires_eligible_result_not_original_or_project_record(self):
        self.seal()
        result = self.root / "移交安排.txt"
        result.write_text("现场负责人在活动结束后移交。", encoding="utf-8")
        note = "见移交明细的第一段"
        for key, files, description in [
            (self.first, [], note), (self.first, [self.source.name], note),
            (self.first, [cap.SCOPE], note), (self.first, [cap.LOCK], note),
            (self.first, [result.name, result.name], note), (self.later, [result.name], note),
            (self.first, [result.name], "待核"),
        ]:
            with self.subTest(key=key, files=files, description=description):
                with self.assertRaises(ValueError):
                    cap.proof(self.root, self.plan, key, files, description)
        self.assertFalse((self.root / cap.proof_path(self.first)).exists())

    def test_evidence_tracks_only_active_due_items_and_detects_revision_drift(self):
        self.rows[self.later].update(take=True, reason="继续执行后续交付要求")
        self.seal()
        result = self.root / "交接节点.txt"
        result.write_text("活动结束时交接。", encoding="utf-8")
        check = lambda stage: cap.evidence(self.root, self.plan, self.scope, stage)
        missing, done, count = check(self.first_stage)
        self.assertEqual((len(missing), len(done), count), (1, 0, 1))
        with redirect_stdout(StringIO()):
            cap.proof(self.root, self.plan, self.first, [result.name], "首段列明了交接时点")
        missing, done, count = check(self.first_stage)
        self.assertEqual((missing, set(done), count), ([], {cap.proof_path(self.first)}, 1))
        missing, done, count = check("assembly")
        self.assertEqual((len(missing), len(done), count), (1, 1, 2))
        result.write_text("次日交接。", encoding="utf-8")
        missing, done, count = check(self.first_stage)
        self.assertEqual((len(missing), len(done), count), (1, 0, 1))

    def answer_rows(self):
        data = deepcopy(self.replies)
        for key, state, n, quote in [("A", "已应答", 1, "各阶段分别提交说明"),
                                     ("B", "明确偏离", 2, "活动结束次日移交")]:
            data["items"][key].update(status=state, file="卷一.pdf", page=n,
                                      quote=quote, review="逐条核对移交安排与提交时限")
        return data

    def locate(self, data, valid=(1, 2)):
        self.save(cap.ANSWERS, data)
        pages = lambda name: ["各阶段分别提交说明。", "活动结束次日移交。"]
        return cap.answers(self.root, self.plan, self.scope, pages, {"卷一.pdf": set(valid)})

    def test_explicit_difference_counted_as_located_but_separately_reported(self):
        rows = self.answer_rows()
        self.assertEqual(self.locate(rows), ([], ["B"], 2))
        gaps, differences, count = self.locate(rows, (1,))
        self.assertEqual((len(gaps), differences, count), (1, [], 1))
        self.assertIn("B", gaps[0])
        del rows["items"]["B"]
        with self.assertRaises(ValueError):
            self.locate(rows)

    def test_unverified_locations_are_not_counted(self):
        for changes in [dict(page=True), dict(page=2), dict(file="其他卷.pdf"),
                        dict(review=""), dict(quote="完全响应招标要求"), dict(status="待核")]:
            with self.subTest(changes=changes):
                data = self.answer_rows()
                data["items"]["A"].update(changes)
                gaps, differences, count = self.locate(data)
                self.assertEqual((len(gaps), differences, count), (1, ["B"], 1))
                self.assertIn("A", gaps[0])


if __name__ == "__main__":
    unittest.main()
