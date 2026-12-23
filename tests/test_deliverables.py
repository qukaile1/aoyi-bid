"""Check bid content against synthetic, saved Word files. No external materials or services."""
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"
sys.path.insert(0, str(SCRIPTS))
import deliverables as d
import official_word as word
from workbench import digest


def png(index):
    stream = BytesIO()
    Image.new("RGB", (90, 160), (30 + index * 15, 75, 110)).save(stream, "PNG")
    stream.seek(0)
    return stream


class Deliverables(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / "正文.docx"
        self.doc = word.style_document()
        self.task = {"task": "story", "mode": "sample", "outputs": {}}
        meta = dict(package="demo", revision=1)
        self.plan = dict(meta, output_rules=1, tasks={"1.1": self.task}, seal="sample")
        self.records = {}
        self.trace = dict(meta, map_seal="sample", sections={"1.1": dict(file="正文.pdf", outputs=self.records)})
        self.manuscript = dict(meta, documents={})
        self.portfolio = dict(meta, required=[], works=[])

    def record(self, kind, anchor, **fields):
        self.task["outputs"][kind] = d.LABELS[kind]
        rec = dict(word=self.path.name, anchor=anchor, page=1, **fields)
        self.records[kind] = rec
        return rec

    def work(self, category):
        data = png(0).getvalue()
        (self.root / "作品.png").write_bytes(data)
        self.portfolio["required"].append(dict(kind=category, id="X", count=1))
        item = dict(item="X", file="作品.png", status="通过", review="确认上版画面")
        self.portfolio["works"].append(item)
        return item

    def save(self):
        self.doc.save(self.path)
        self.manuscript["documents"][self.path.name] = {"sha256": digest(self.path)}

    def check(self, **options):
        return d.check(self.root, self.plan, self.trace, self.manuscript, self.portfolio, **options)

    def rejected(self, reason, **options):
        errors = self.check(**options)
        self.assertTrue(any(reason in err for err in errors), errors)

    def test_dispatch_and_legacy_plan(self):
        self.task["tables"] = {"script": "按时段"}
        d.assign(self.task, "主创意和画面分镜", ["board"], {})
        blank = d.blanks(self.task)
        self.assertEqual(set(blank), {"idea", "script", "board", "grid"})
        self.assertIn("picture", blank["board"])
        self.assertIn("table", blank["grid"])
        self.assertEqual(len(self.check()), 4)
        del self.plan["output_rules"]
        with self.assertRaises(ValueError):
            self.check()

    def test_proof_and_execution_do_not_force_a_new_idea(self):
        for role in ("proof", "story"):
            task = dict(task=role, mode="execute")
            d.assign(task, "按指定主创意执行", [], {})
            self.assertEqual(d.blanks(task), {})
        task = dict(task="story", mode="sample")
        d.assign(task, "逐镜画面，不提交九宫格", ["board"], {})
        self.assertNotIn("grid", d.blanks(task))

    def test_native_tables_must_match_assignment_and_data_row(self):
        rows = [
            ("script", ("0–3秒", "师傅将纸张铺平", "纸响", "无")),
            ("shots", ("01", "3秒", "固定", "镜头贴近木纹移动", "擦纸声")),
            ("staff", ("统筹", "协调拍摄场地许可", "开拍前移交摄影", "通告单")),
        ]
        for n, (kind, row) in enumerate(rows, 1):
            word.add_bid_table(self.doc, kind, [row])
            self.record(kind, row[3] if kind == "shots" else row[1], table=n)
        self.doc.add_paragraph("摄影师在窗前调整机位")
        self.save()
        self.assertEqual(self.check(), [])
        staff = self.records["staff"]
        staff["table"] = 2
        self.rejected("表头")
        staff.update(table=3, anchor="摄影师在窗前调整机位")
        self.rejected("定位词")
        staff["table"] = 4
        self.rejected("table")

    def test_plain_text_header_only_and_placeholder_rows_do_not_count(self):
        anchor = "录制现场环境声音"
        self.doc.add_paragraph(anchor)
        self.record("script", anchor, table=1)
        self.save()
        self.rejected("table")
        table = self.doc.add_table(rows=1, cols=3)
        for cell, text in zip(table.rows[0].cells, ("时段", "画面", "旁白")):
            cell.text = text
        self.save()
        self.rejected("表头")
        for cell, text in zip(table.add_row().cells, ("—", "待填", anchor)):
            cell.text = text
        self.save()
        self.rejected("数据行")

    def test_grid_needs_nine_distinct_views_and_ordered_labels(self):
        frames = [(i // 2 + 1, i, png(i)) for i in range(9)]
        table = word.add_storyboard_grid(self.doc, frames)
        self.doc.add_paragraph("依次呈现九个时点")
        rec = self.record("grid", "依次呈现九个时点", table=1)
        self.save()
        self.rejected("定位词")
        rec["anchor"] = "01 00:00"
        self.assertEqual(self.check(), [])
        stamp = table.cell(2, 2).paragraphs[1]
        stamp.text = "05 00:07"
        self.save()
        self.rejected("递增")
        stamp.text = "05 00:08"
        target = table.cell(2, 2).paragraphs[0]
        target.clear()
        self.save()
        self.rejected("画面")
        target.add_run().add_picture(png(0))
        self.save()
        self.rejected("重复")

    def test_single_sheet_windows_count_as_grid_only(self):
        labels = [(i + 1, i) for i in range(9)]
        word.add_storyboard_sheet(self.doc, labels, png(1))
        self.record("grid", "01 00:00", table=1)
        self.save()
        self.assertEqual(self.check(), [])
        self.record("board", "01 00:00", picture=1, item="X")
        self.rejected("作品")

    def test_art_requires_both_registered_work_and_embedded_picture(self):
        anchor = "帆影从纸面升起"
        self.doc.add_paragraph(anchor)
        self.record("art", anchor, item="X", picture=1)
        item = self.work("主视觉")
        self.save()
        self.rejected("picture")
        self.doc.add_picture(png(0))
        self.save()
        self.assertEqual(self.check(), [])
        item["status"] = "待核"
        self.rejected("复核")
        item["status"] = "通过"
        (self.root / "作品.png").unlink()
        self.rejected("缺失")
        self.portfolio["works"].clear()
        self.rejected("作品")

    def test_wrong_image_cannot_stand_in_for_registered_art_or_demo(self):
        anchor = "横滑查看不同场次"
        self.doc.add_paragraph(anchor)
        self.doc.add_picture(png(2))
        self.doc.add_picture(png(0))
        self.save()
        item = self.work("交互界面")
        rec = self.record("demo", anchor, picture=1, item="X")
        self.rejected("登记画面")
        rec["picture"] = 2
        self.assertEqual(self.check(), [])
        rec["picture"] = 1
        item["word_preview"] = "上版预览.png"
        preview = self.root / item["word_preview"]
        preview.write_bytes(png(2).getvalue())
        self.assertEqual(self.check(), [])
        preview.write_bytes(png(3).getvalue())
        self.rejected("登记画面")

    def test_verified_board_still_needs_a_valid_timeline(self):
        anchor = "木勺沿纸背打圈"
        self.doc.add_paragraph(anchor)
        self.doc.add_picture(png(0))
        self.save()
        self.record("board", anchor, picture=1, item="X")
        item = self.work("分镜")
        self.portfolio["required"][0].update(film="board", exact_ms=2000)
        item["film"] = dict(
            choice="先看局部", light="窗边侧光", sound="摩擦声", production="作坊内",
            duration_ms=2000, shots=[dict(start_ms=0, end_ms=2000, frame="特写", action=anchor, audio="纸响")],
        )
        self.assertEqual(self.check(), [])
        item["film"]["shots"][0]["start_ms"] = 1
        self.rejected("时码")

    def test_schedule_preview_cannot_replace_editable_source(self):
        anchor = "完成素材归档交接"
        table = self.doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text, table.cell(0, 1).text = "阶段任务", "日期"
        table.cell(1, 0).text, table.cell(1, 1).text = anchor, "第六天"
        self.record("schedule", anchor, table=1, item="X")
        item = self.work("排期")
        self.save()
        self.rejected("可编辑")
        item["schedule_source"] = self.path.name
        self.assertEqual(self.check(), [])
        item["schedule_source"] = "排期.xlsx"
        (self.root / "排期.xlsx").write_bytes(b"not a workbook")
        self.rejected("排期")

    def test_idea_requires_specific_word_anchor_and_valid_pdf_page(self):
        anchor = "观众手中的纸船在幕布上汇成一条河"
        self.doc.add_paragraph(anchor)
        rec = self.record("idea", anchor)
        self.save()
        self.assertEqual(self.check(), [])
        rec["anchor"] = anchor[:8]
        self.rejected("原句")
        rec["anchor"] = "每人手里的纸船在幕布上汇成一条河"
        self.rejected("原句")
        rec["anchor"] = anchor
        pdf = dict(pages=lambda _: ["目录", anchor], valid={"正文.pdf": {1, 2}})
        self.rejected("有效页", **pdf)
        rec["page"] = 2
        self.assertEqual(self.check(**pdf), [])
        pdf["valid"]["正文.pdf"].discard(2)
        self.rejected("有效页", **pdf)
        self.doc.add_paragraph("投影随即渐暗")
        self.doc.save(self.path)
        self.rejected("换版")


if __name__ == "__main__":
    unittest.main()
