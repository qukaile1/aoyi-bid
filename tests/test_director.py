"""Offline, synthetic lot with the actual decision log, manifests and optional MP4."""
import contextlib
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import test_v6_integration as wb
from decisions import Log, read
from workbench import write
import capabilities as cap
import director


class FilmCase(unittest.TestCase):
    cmd = wb.Execution.cmd
    approve = wb.Execution.approve

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        self.root=base/"batch"
        write(base/"lots.json",[dict(package="demo",project="离线测试",lot="测试包",source="演练资料")])
        self.cmd("workbench","new",base/"lots.json",self.root)
        self.r=base/"batch/demo/R0001"

    def build(self, text_only=False):
        r=self.r
        data=wb.exercise()
        data["communication"].update(mode="sample",delivery="film")
        task="仅交视频脚本，不交样片" if text_only else "提交公益宣传片可播放样片和分镜"
        data["requirement_text"]={"R1":task,"R2":"片头聚焦观众如何寻找正确的站台"}
        data["chapters"][0].update(name="影视创作",best="时间线明确")
        data["chapters"][0]["subs"][0].update(name="宣传片创作",write="片头场景",proof="脚本")
        data["locked_outline"][0].update(name="影视创作",subs=["宣传片创作"])
        write(r/"volume.json",data)
        self.cmd("propagation","plan",r/"volume.json",r/"signal.json","--source","none")
        self.plan=plan=cap.load_plan(r)
        self.assertEqual(plan["capabilities"]["director"]["status"],"必须执行")
        scope=cap.at(r,cap.SCOPE,plan)
        scope.update(reviewed_by="总编",facts={"片长":"两秒演练"},visual_rules="冷色环境与暖色路标",
                     sources=["原件.txt"])
        (r/"原件.txt").write_text(task,encoding="utf8")
        for loc in scope["originals"].values():
            loc.update(source="原件.txt",location="附件一")
        for k,row in scope["capabilities"].items():
            if row["status"] in ("建议执行","不适用"):
                row.update(take=False,reason="附件一仅需宣传片片头内容，不要求"+cap.CATALOG[k]["label"])
        (r/cap.SCOPE).write_text(json.dumps(scope),encoding="utf8")
        self.approve("intake")
        self.approve("art")
        self.cmd("capabilities","seal",r)
        for k,row in scope["capabilities"].items():
            if cap.active(row) and cap.CATALOG[k]["stage"] in ("intake","research","art","plan"):
                name=k+"附件.md"
                (r/name).write_text("演练材料"+cap.CATALOG[k]["label"],encoding="utf8")
                with contextlib.redirect_stdout(StringIO()):
                    cap.proof(r,plan,k,[name],"片头构思与站台场景记录")
        self.approve("plan")
        self.cmd("director","init",r)
        self.data=read(r/director.FILE)
        self.f=f=self.data["films"][0]
        f.update(title="站牌",audience="乘客",idea="走到路牌下才读出目的地",
                 look="夕阳下的暖光",continuity="蓝伞方向朝左",sound="静音版",
                 mode="自主原创",level="文稿" if text_only else "样片",
                 segment_ms=[] if text_only else [0,1000],output="" if text_only else "test.mp4")
        f["shots"]=[dict(start_ms=0,end_ms=1000,frame="特写",action="收伞",transition="接手部",
                         voice="无",caption="无",audio="静音"),
                    dict(start_ms=1000,end_ms=2000,frame="全景",action="指向站牌",transition="定格",
                         voice="无",caption="东口",audio="静音")]
        f["spec"].update(duration_ms=2000,language="中文",size="96x64",fps=24,audio=False,delivery="内部演练文件")
        self.save()

    def save(self):
        (self.r/director.FILE).write_text(json.dumps(self.data),encoding="utf8")

    def ask(self, choice):
        r=self.r
        self.cmd("director","preview",r)
        card=director.review_files(r,[self.f])[1]
        self.cmd("decisions","ask",r,r/card)
        ref=list(Log(r).items)[-1]
        self.cmd("decisions","answer",r,ref,choice,"--by","制片人","--reply","选"+choice)

    def permit(self,ok=True,level="样片",end=1000):
        return self.cmd("director","permit",self.r,"F01",level,"--start-ms","0","--end-ms",end,ok=ok)

    def test_text_only_stops_without_production(self):
        self.build(True)
        self.cmd("director","preview",self.r)
        self.assertFalse(list(self.r.glob("*-ask.json")))
        self.permit(False)
        self.cmd("capabilities","proof",self.r,"director",director.FILE,"--note","第一章片头设计稿")
        self.assertIn("director.json",self.cmd("capabilities","proof",self.r,"director","原件.txt",
                                          "--note","第一章片头设计稿",ok=False))

    def test_text_preview_does_not_release_future_movie(self):
        self.build()
        self.f.update(level="文稿",segment_ms=[],output="")
        self.save()
        self.cmd("director","preview",self.r)
        self.assertFalse(list(self.r.glob("*-ask.json")))
        self.permit(False)
        self.cmd("capabilities","proof",self.r,"director",director.FILE,"--note","阶段性文稿不能交片",ok=False)
        self.f.update(level="关键帧",version="V2")
        self.save()
        self.ask("A")
        self.cmd("director","permit",self.r,"F01","关键帧")
        self.permit(False)
        self.cmd("capabilities","proof",self.r,"director",director.FILE,"--note","出图许可不能交片",ok=False)

    def test_provisional_preview_is_not_a_commission(self):
        from test_registry import plan
        p=plan([("宣传片创作","只要先看导演稿，确认后可以先做前8秒样片")],delivery="film")
        self.assertNotIn("clip",p["tasks"]["1.1"].get("visuals",{}))
        self.assertNotIn("board",p["tasks"]["1.1"].get("visuals",{}))

    def test_reference_timing_and_coverage(self):
        self.build()
        self.f["mode"]="混合创作"
        self.save()
        self.assertIn("拉片",self.cmd("director","preview",self.r,ok=False))
        self.f["reference"]=[dict(source="内部参考甲",range_ms=[800,1200],observed="门框遮挡",
                                  effect="延迟揭示",adapt="雨伞打开时引出路牌")]
        self.f["shots"][1]["start_ms"]=1001
        self.save()
        self.assertIn("缺口",self.cmd("director","preview",self.r,ok=False))
        self.f["shots"][1]["start_ms"]=1000
        self.save()
        self.cmd("director","preview",self.r)
        view=next(self.r.glob("director-*.md")).read_text(encoding="utf8")
        self.assertNotIn("内部参考甲",view)
        for title in director.FIELDS.values():
            self.assertIn(title,view)
        with self.assertRaisesRegex(ValueError,"片号"):
            self.data["films"].append(self.f)
            self.save()
            director.films(self.r,self.plan)

    def test_exact_production_consent_and_version_invalidation(self):
        self.build()
        self.cmd("director","preview",self.r)
        self.permit(False)
        self.cmd("capabilities","proof",self.r,"director",director.FILE,"--note","核对片头制作范围",ok=False)
        self.ask("A")
        self.permit()
        self.permit(False,level="成片",end=2000)
        self.permit(False,end=2000)
        self.cmd("capabilities","proof",self.r,"director",director.FILE,"--note","核对片头制作范围")
        self.assertIn("F01",self.cmd("propagation","read",self.r/"signal.json","1.1"))
        self.f["version"]="V2"
        self.save()
        self.permit(False)
        self.cmd("workbench","resume",self.root,ok=False)

    def test_defer_or_revise_does_not_grant_consent(self):
        self.build()
        self.ask("B")
        self.permit(False)
        self.f["version"]="V2"
        self.save()
        self.cmd("director","preview",self.r)
        changed=next(self.r.glob("director-*-Q*-ask.json"))
        self.cmd("decisions","ask",self.r,changed)
        ref=list(Log(self.r).items)[-1]
        self.cmd("decisions","answer",self.r,ref,"C","--by","制片人","--reply","选C")
        self.permit(False)
        self.cmd("decisions","answer",self.r,ref,"A","--by","制片人","--reply","选A")
        self.permit()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools required")
    def test_real_sample_range_and_digest(self):
        self.build()
        self.ask("A")
        self.permit()
        self.cmd("capabilities","proof",self.r,"director",director.FILE,"--note","开场一秒预演授权")
        movie=self.r/"test.mp4"
        for frames in (48,24):
            result=subprocess.run(["ffmpeg","-nostdin","-y","-v","error","-f","lavfi","-i",
                                   "color=c=red:s=96x64:r=24","-frames:v",str(frames),"-an",
                                   "-c:v","mpeg4",str(movie)],capture_output=True,timeout=30)
            if result.returncode:
                self.skipTest("Requires lavfi color and mpeg4 encoder")
            self.cmd("capabilities","proof",self.r,"clip",movie.name,
                     "--note","标书片头一秒演练",ok=frames==24)
        receipt=read(self.r/"proofs/clip.json")
        self.assertEqual(receipt["film_checks"][movie.name]["frames"],24)
        self.assertEqual(receipt["film_checks"][movie.name]["review"]["last_action"],"收伞")
        movie.write_bytes(movie.read_bytes()[:-12])
        self.cmd("workbench","resume",self.root,ok=False)
