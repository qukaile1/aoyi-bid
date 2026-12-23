"""合成标包的影视导演判定。只生成本地派工，不调制作工具。"""
import unittest

from test_registry import plan, registry
from test_v6_routing import brief


class FilmDirectorRouting(unittest.TestCase):
    def test_director_is_a_capability_not_an_extra_deliverable(self):
        spec = registry.CATALOG["director"]
        self.assertEqual((spec["owner"], spec["stage"], spec["guide"]),
                         ("导演", "draft", "references/director.md"))
        self.assertNotIn("director", registry.OUTPUT_KEYS)
        package = plan([("影视创意", "仅交视频脚本，不交样片")], delivery="film")
        self.assertEqual(set(package["tasks"]["1.1"]["outputs"]), {"script"})
        rows = package["capabilities"]
        self.assertEqual(rows["director"]["status"], registry.MUST)
        for key in ("board", "grid", "shots", "clip"):
            self.assertEqual(rows[key]["status"], registry.OMIT)

    def test_local_scope_in_mixed_package(self):
        package = plan([
            ("宣传片创意", "撰写导演阐述及视觉风格"),
            ("资源交接", "列出谁负责现场拍摄、谁负责剪辑、何时移交原片"),
            ("样章", "仅交一张九宫格分镜图"),
            ("片头动效", "描述字形随镜头展开的时间"),
            ("采购媒介", "仅投放已审核成片，留下播出记录"),
            ("执行", "宣传片拍摄排期表"),
            ("展示", "提交可播放的短片样片"),
        ])
        self.assertEqual(package["capabilities"]["director"]["sections"], ["1.1", "1.3", "1.4", "1.7"])
        self.assertEqual(set(package["tasks"]["1.3"]["outputs"]), {"grid"})
        self.assertEqual(package["capabilities"]["clip"]["sections"], ["1.7"])

    def test_directing_can_be_text_only(self):
        for line in ["影视创作方案", "多镜头设计", "仅撰写视频脚本", "片头动画",
                     "品牌动效", "原创城市形象片", "创作动画片", "六镜九帧", "按参考片写导演稿"]:
            with self.subTest(line=line):
                job = brief("event", [("执行要求", line)], limits=["禁止表格", "不得出图"])
                self.assertEqual(registry.profile(job)["director"]["status"], registry.MUST)
                self.assertNotIn("clip", job["visuals"])

    def test_existing_and_non_film_scopes_do_not_commission_a_movie(self):
        for line in ["只审核现有视频脚本", "审核样片", "仅采购媒介", "仅提供样片截图",
                     "只出一张宣传片海报", "宣传片只出一张关键帧", "宣传片字幕翻译",
                     "仅交一张图", "无影视需求", "影片转码", "不需要样片", "按期投放宣传片",
                     "历史业绩提供样片", "购买宣传片播放时段", "界面交互动效", "宣传片拍摄安排及人员分工"]:
            with self.subTest(line=line):
                package = plan([("本节任务", line)], delivery="film")
                for key in ("director", "board", "clip", "grid"):
                    self.assertEqual(package["capabilities"][key]["status"], registry.OMIT)

    def test_edit_may_require_a_clip_without_a_new_storyboard(self):
        for req in ["仅剪辑已有素材，提交样片", "剪辑现有素材并提交样片", "只剪现有素材，输出样片",
                    "仅对已有视频素材做后期剪辑，交付成片", "只剪现有素材，提交可播放的MP4文件"]:
            with self.subTest(req=req):
                job = plan([("后期", req)], delivery="film")
                rows = job["capabilities"]
                self.assertEqual(rows["clip"]["status"], registry.MUST)
                for key in ("director", "board", "grid"):
                    self.assertEqual(rows[key]["status"], registry.OMIT)

    def test_distinct_requests_survive_exclusions(self):
        for line in ["只交样片脚本", "仅交视频脚本，不制作样片"]:
            with self.subTest(line=line):
                package = plan([("文稿", line)], delivery="film")
                self.assertEqual(set(package["tasks"]["1.1"]["outputs"]), {"script"})
        job = brief("film", [("样章", "按期投放宣传片，另交样片")], limits=["需另附人员分工表"])
        self.assertIn("clip", job["visuals"])
        self.assertEqual(registry.profile(job)["director"]["status"], registry.MUST)

    def test_uncertainty_and_shared_clause(self):
        rows = plan([("制作", "是否制作样片待确认")])["capabilities"]
        self.assertEqual(rows["director"]["status"], registry.ASK)
        task = brief("film", [("导演稿", "提交宣传片创意和人员安排", "s"),
                              ("岗位职责", "提交宣传片创意和人员安排", "s")])
        self.assertEqual(registry.profile(task)["director"]["sections"], ["1.1"])

    def test_execution_only_and_unchanged_material(self):
        rows = plan([("视频脚本", "按已审稿执行，不另作创意")],
                    mode="execute", delivery="film")["capabilities"]
        self.assertEqual(rows["director"]["status"], registry.OMIT)
        package = plan([("设计", "按采购人指定构图提交静态节目海报")], delivery="film")
        self.assertEqual(package["capabilities"]["art"]["status"], registry.MUST)
        self.assertEqual(package["capabilities"]["director"]["status"], registry.OMIT)
