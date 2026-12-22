"""结果复盘仅用本地虚构记录验证统计与边界。"""
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"))
import outcomes as o


class Outcomes(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.rows = [dict(package=f"demo-{i}", project="演练", lot=str(i), source="虚构样例", sector="测试行业")
                     for i in range(1, 8)]
        o.wb.write(self.root/"batch.json", self.rows)
        for row in self.rows:
            base = self.root/row["package"]
            work = base/"R0001"
            work.mkdir(parents=True)
            o.wb.write(work/"job.json", dict(package=row["package"], revision=1, intake=row))

    def path(self, n):
        return self.root/f"demo-{n}"/"R0001"/"outcome.json"

    def add(self, n, result, **extras):
        item = o.template(f"demo-{n}", 1)
        item.update(result=result, basis="虚构样本第 2 页", project_type="样例活动", methods=["A"])
        item.update(extras)
        o.wb.write(self.path(n), item)

    def show(self, *args, code=0):
        with redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(o.main(["report", str(self.root), *args]), code)
        return buf.getvalue()

    def test_init_only_current(self):
        with redirect_stdout(io.StringIO()):
            args = ["init", str(self.path(1)), "--package", "demo-1", "--revision", "1"]
            self.assertEqual(o.main(args), 0)
            with self.assertRaises(FileExistsError):
                o.main(args)
            with self.assertRaises(ValueError):
                o.main(args[:-1]+["2"])
        self.assertIn("暂无已核样本", self.show())
        self.assertIn("待核 1", self.show())

    def test_denominator_and_metrics(self):
        self.add(1, "中标", profit=-50, hours=2.25, expense=10, amount_basis="财务已结算，人民币元",
                 sources=dict(profit="结项第 1 页", hours="工时单", expense="费用单"))
        self.add(2, "未中标", hours=0, sources={"hours": "工时单"})
        self.add(3, "待核")
        self.add(4, "未公示")
        self.add(5, "未投", hours=1, sources={"hours": "工时单"})
        self.add(6, "项目终止")
        result = self.show()
        self.assertIn("1/2 其余不进分母 5", result)
        self.assertIn("未登记 1", result)
        self.assertIn("合计 3.25，已填 3 包", result)
        self.assertIn("合计 -50，已填 1 包", result)
        self.assertIn("合计 10，已填 1 包", result)
        self.assertIn("0/1 其余不进分母 0", self.show("demo-2"))

    def test_exclude_invalid(self):
        self.add(1, "未投", bid=100, sources={"bid": "提交回执"}, amount_basis="元")
        self.add(2, "未中标", profit=10, sources={"profit": "账本"}, amount_basis="元")
        self.add(3, "中标", technical=90, score_origin="正式反馈", maxima={"technical": 80},
                 sources={"technical": "结果第 1 页"})
        self.add(4, "中标", technical=70, score_origin="正式反馈", maxima={"technical": 80},
                 sources={"technical": "模拟分 panel.json"})
        self.add(5, "中标", technical=70, score_origin="自评", maxima={"technical": 80},
                 sources={"technical": "内部简报"})
        self.add(6, "中标", hours=True, sources={"hours":"工时单"})
        self.add(7, "未中标")
        out = self.show(code=1)
        self.assertIn("异常 6", out)
        self.assertIn("0/1 其余不进分母 6", out)
        self.assertIn("暂无实录", out)

    def test_losses_and_no_repeated_revision(self):
        for n in [1, 2]:
            self.add(n, "未中标", losses=[dict(item="创意", score=5, max=6, basis="反馈表第 3 行")],
                     technical=7, maxima={"technical":10}, score_origin="正式反馈",
                     sources={"technical":"书面反馈第 2 页"})
        out = self.show()
        self.assertIn("重复失分 创意 2 包", out)
        self.assertIn("技术 7/10", out)
        with redirect_stdout(io.StringIO()):
            o.wb.make_revision(self.root/"demo-1", self.rows[0], 2, "修正")
        self.assertNotIn("重复失分", self.show())
        new = self.root/"demo-1"/"R0002"/"outcome.json"
        new.write_bytes(self.path(1).read_bytes())
        self.assertIn("包号或版本", self.show(code=1))

    def test_other_batch_and_link(self):
        with self.assertRaises(ValueError):
            self.show("bad-key")
        self.add(1, "中标")
        other = self.path(2)
        try:
            other.symlink_to(self.path(1))
        except OSError:
            self.skipTest("运行环境无法创建符号链接")
        self.assertIn("异常 1", self.show(code=1))
