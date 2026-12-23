"""Exercise versioned, offline planning, human gates and resume across processes."""
import contextlib
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"
sys.path.insert(0, str(HERE))
import capabilities as cap
import propagation as p
from decisions import Log
from workbench import write


def exercise():
    return dict(package="demo", revision=1, requirements=["R1","R2"], technical_total=5,
                proposal_start=dict(mode="fresh", reply="从头策划"),
                communication=dict(mode="execute", delivery="buying", scene=[], blind=True, ningxia=False,
                                   audience="乘客", goal="看到线路调整", barrier="班次变化", measure="实播记录"),
                requirement_text={"R1":"仅投放已审定成片，逐日留存实播记录。","R2":"缺播须在当日安排补播。"},
                locked_outline=[dict(name="投放执行",max=5,subs=["播出及补播"])],
                chapters=[dict(name="投放执行",max=5,source="附件第1页",best="播出可复核，缺播有处置",
                               subs=[dict(name="播出及补播", req=["R1","R2"], pages=2, proof="实播单",
                                          why="缺播可追溯", write="播出频次与补播")])])


class Execution(unittest.TestCase):
    def cmd(self, script, *args, ok=True):
        result = subprocess.run([sys.executable,"-B",str(HERE/(script+".py")),*map(str,args)],
                                capture_output=True, encoding="utf8")
        out = result.stdout+result.stderr
        self.assertNotIn("Traceback",out)
        self.assertEqual(result.returncode == 0, ok, out)
        return out

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.root = base/"batch"
        write(base/"lots.json",[dict(package="demo",project="演练",lot="演练包",source="模拟材料")])
        self.cmd("workbench","new",base/"lots.json",self.root)
        self.r = r = self.root/"demo/R0001"
        write(r/"volume.json",exercise())
        self.cmd("propagation","plan",r/"volume.json",r/"signal.json","--source","none")
        self.plan=cap.load_plan(r)
        self.scope=scope=cap.at(r,cap.SCOPE,self.plan)
        self.assertEqual(set(scope["capabilities"]),set(cap.CATALOG))
        self.assertEqual(set(cap.at(r,cap.ANSWERS,self.plan)["items"]),{"R1","R2"})
        scope.update(reviewed_by="总编", facts={"补播时限":"当日"}, visual_rules="沿用原审定画面",
                     sources=["采购附件.txt"])
        (r/"采购附件.txt").write_text("仅做已审定成片投放，缺播当日补播。",encoding="utf-8")
        for record in scope["originals"].values():
            record.update(source="采购附件.txt",location="附件一")
        for key,row in scope["capabilities"].items():
            if row["status"]=="不适用":
                row["reason"]="本包仅投放已定稿视频，采购附件未委托"+cap.CATALOG[key]["label"]
            if row["status"]=="建议执行":
                row["take"]=False
                row["reason"]="采购仅有一个已排定档期，成片不可改动"
        self.save_scope()

    def save_scope(self):
        (self.r/cap.SCOPE).write_text(json.dumps(self.scope,ensure_ascii=False),encoding="utf-8")

    def approve(self,stage):
        r=self.r
        file=stage+"简报.txt"
        (r/file).write_text("演练材料，核对本阶段的成片排期和交接。",encoding="utf-8")
        card=dict(package="demo",revision=1,kind="gate",stage=stage,role="负责人",files=[file],
                  basis="采购附件指定原片投放",question="是否按核定范围继续？",recommend="A",
                  reason="播出档期已确定",options={"A":dict(action="approve",label="采用本版",impact="进入下一阶段"),
                                             "B":dict(action="hold",label="暂缓",impact="补充材料")})
        with contextlib.redirect_stdout(StringIO()):
            log=Log(r)
            log.ask(card)
            ref=list(log.items)[-1]
            log.answer(ref,"A","项目负责人","选A")

    def test_new_session_uses_only_current_facts_and_approved_scope(self):
        r=self.r
        self.approve("intake")
        self.approve("art")
        self.cmd("capabilities","seal",r)
        with self.assertRaisesRegex(ValueError,"成果"):
            self.approve("plan")
        for key, row in self.scope["capabilities"].items():
            if cap.active(row) and cap.CATALOG[key]["stage"] in ("intake","art","plan"):
                name=key+"成果.txt"
                (r/name).write_text(cap.CATALOG[key]["label"]+"核对播出和补播两个要求。",encoding="utf-8")
                self.cmd("capabilities","proof",r,key,name,"--note","对应附件一的播出和补播时点")
        self.approve("plan")
        self.assertIn("已恢复",self.cmd("workbench","resume",self.root))
        packet=self.cmd("propagation","read",r/"signal.json","1.1")
        self.assertIn("补播时限",packet)
        self.assertIn("沿用原审定画面",packet)
        self.assertIn("采用本版",packet)
        self.assertIn("样章",self.cmd("capabilities","check",r,"--stage","draft",ok=False))
        (r/"采购附件.txt").write_text("更正后补播期限改变。",encoding="utf-8")
        self.assertIn("依据有变",self.cmd("workbench","resume",self.root,ok=False))
        self.assertFalse(Log(r).approved("plan"))
        self.cmd("propagation","read",r/"signal.json","1.1",ok=False)

    def test_no_auto_exclusions_no_replacement(self):
        key=next(k for k,x in self.scope["capabilities"].items() if x["status"]=="不适用")
        self.scope["capabilities"][key]["reason"]=self.plan["capabilities"][key]["reason"]
        self.save_scope()
        self.assertIn("排除",self.cmd("capabilities","seal",self.r,ok=False))
        self.assertFalse((self.r/cap.LOCK).exists())
        before=(self.r/cap.SCOPE).read_bytes()
        self.cmd("capabilities","init",self.r)
        self.assertEqual(before,(self.r/cap.SCOPE).read_bytes())

    def test_fragment_cannot_replace_full_plan(self):
        path=self.r/"片段"
        path.mkdir()
        self.cmd("propagation","plan",self.r/"volume.json",path/"signal.json","--source","none","--fragment")
        self.assertFalse((path/cap.SCOPE).exists())
        self.cmd("capabilities","init",path,ok=False)

    def test_early_approval_cannot_cover_a_later_plan(self):
        r = self.r
        for name in (cap.PLAN, cap.SCOPE):
            (r/name).rename(r/(name+".hold"))
        self.approve("intake")
        self.approve("art")
        self.approve("plan")
        self.assertTrue(Log(r).approved("plan"))
        for name in (cap.PLAN, cap.SCOPE):
            (r/(name+".hold")).rename(r/name)
        self.assertFalse(Log(r).approved("plan"))
        self.cmd("decisions","check",r,"draft",ok=False)
        self.cmd("workbench","revise",self.root,"demo","--reason","工序变更后按本版核对")
        message=self.cmd("decisions","carry",r.parent/"R0002","--before","draft",
                         "--reason","按本版重新核对",ok=False)
        self.assertIn("--before plan",message)

    def test_real_pdf_wrong_page_then_correct_and_reopen(self):
        try:
            from docx import Document
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.cidfonts import UnicodeCIDFont
            from reportlab.pdfgen.canvas import Canvas
            import pypdf
        except ImportError as exc:
            self.skipTest(str(exc))
        from workbench import digest
        r = self.r
        self.approve("intake")
        self.approve("art")
        self.cmd("capabilities","seal",r)
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        pdf = Canvas(str(r/"演练.pdf"))
        doc = Document()
        parts = [
            ["播出岗逐日留存实播记录", "逐条记录频道、时间、素材版本和实际播出长度。",
             "每天关账前核对排期单，移交原始凭证和当日差异清单。"],
            ["发现缺播后当日安排补播", "监播人员电话通知播控岗，确认当日剩余可用时段。",
             "补播完成后用回放片段与播出单交叉核对，补入原记录。"],
        ]
        for lines in parts:
            pdf.setFont("STSong-Light", 13)
            for n, line in enumerate(lines):
                doc.add_paragraph(line)
                pdf.drawString(72,630-22*n,line)
            pdf.showPage()
        pdf.save()
        doc.save(r/"演练.docx")
        name = "演练.pdf"
        vol = exercise()
        vol["documents"]={name:dict(package="demo",sha256=digest(r/name),reviewed="1-2",
                              confirm={"1-2":"复核演练页，实际包含执行岗位与凭证。"})}
        vol["chapters"][0]["subs"][0]["evidence"]=dict(status="verified",file=name,
                                                     pages="1-2",note="两页演练时限与依据")
        (r/"volume.json").write_text(json.dumps(vol),encoding="utf-8")
        write(r/"commercial.json",dict(package="demo",revision=1))
        trace=p.trace_template(self.plan,[])
        trace["sections"]["1.1"].update(file=name,quote=parts[0][0],evidence=parts[1][0])
        write(r/"trace.json",trace)
        for key, row in self.scope["capabilities"].items():
            if cap.active(row):
                file = {"volume":name,"official":"演练.docx"}.get(key)
                if not file:
                    file=key+".txt"
                    (r/file).write_text(cap.CATALOG[key]["label"]+"演练记录",encoding="utf-8")
                self.cmd("capabilities","proof",r,key,file,"--note","演练档案第一节的交接凭证")
        for stage in ("plan","draft","business"):
            self.approve(stage)
        replies=cap.at(r,cap.ANSWERS,self.plan)
        for n, row in enumerate(replies["items"].values()):
            row.update(status="已应答",file=name,page=1,quote=parts[n][0],review="逐条核对当日播出及补播记录")
        def save():
            (r/cap.ANSWERS).write_text(json.dumps(replies),encoding="utf-8")
        save()
        with self.assertRaisesRegex(ValueError,"R2 原句不在所报页"):
            self.approve("assembly")
        replies["items"]["R2"]["page"]=2
        save()
        self.approve("assembly")
        self.assertTrue(Log(r).approved("assembly"))
        replies["items"]["R2"]["page"]=1
        save()
        self.assertFalse(Log(r).approved("assembly"))
