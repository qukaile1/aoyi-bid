"""Synthetic end-to-end batch controls, offline. No real bid data."""
from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS=Path(__file__).resolve().parents[1]/'plugins/aoyi-bid/skills/aoyi-media-bid/scripts'
sys.path.insert(0,str(SCRIPTS))
import workbench as w


class Workbench(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path=Path(t.name).resolve()
        self.root=self.path/'演练 批次'
        self.csv=self.path/'线索.csv'
        self.csv.write_text('标包标识,项目编号,包号,来源,截止时间,忽略字段\n'
                            'a1,模拟,包一,模拟线索,2030-10-11T15:00:00+08:00,xyz\n'
                            'b2,模拟,包二,附件清单,,xyz\n',encoding='utf-8-sig')
        self.run_cmd('new',self.csv,self.root)
        self.work=self.root/'a1/R0001'

    def run_cmd(self,*args,ok=True,script='workbench'):
        p=subprocess.run([sys.executable,'-B',str(SCRIPTS/(script+'.py')),*map(str,args)],
                          capture_output=True,encoding='utf-8')
        msg=p.stdout+p.stderr
        self.assertEqual(p.returncode,0 if ok else 1,msg)
        self.assertNotIn('Traceback',msg)
        return msg

    def test_resume(self):
        self.assertNotIn('xyz', (self.root/'batch.json').read_text(encoding='utf-8'))
        self.run_cmd('new',self.csv,self.root,ok=False)
        file=self.work/'样章.txt'
        file.write_text('first')
        self.run_cmd('record',self.root,'a1','--stage','intake','--by','招标解析','--next','补图',file.name)
        self.assertIn('补图',self.run_cmd('resume',self.root))
        file.write_text('new')
        self.assertIn('文件变更',self.run_cmd('resume',self.root,ok=False))
        self.assertIn('期限待核',self.run_cmd('resume',self.root,'b2'))
        self.run_cmd('revise',self.root,'a1','--reason','更正已替换交样要求')
        self.assertIn('R0002',self.run_cmd('resume',self.root))
        self.assertTrue(file.exists())
        self.assertFalse((self.root/'a1/R0002/样章.txt').exists())
        self.assertFalse((self.root/'b2/R0002').exists())

    def test_unsafe_input_and_overlap(self):
        row=dict(package='one',project='demo',lot='1',source='fixture',
                 reservations=[dict(resource='摄影A',start='2030-01-01T09:00+08:00',end='2030-01-01T11:00+08:00')])
        self.assertEqual(len(list(w.conflicts(w.validate([row,dict(row,package='a',lot='2')])))),1)
        for bad in (dict(package='../b'),dict(package='ONE',lot='2'),dict(package='other'),
                    dict(package='c',lot='2',due='2026-08-20')):
            with self.assertRaises(ValueError):
                w.validate([row,dict(row,**bad)])
        self.run_cmd('record',self.root,'a1','--stage','intake','--by','技术','--next','复核',
                     '../../b2/R0001/job.json',ok=False)

    def test_templates_and_unfinished(self):
        self.run_cmd('prepare',self.root,'a1')
        self.assertIn('已保留',self.run_cmd('prepare',self.root,'a1'))
        self.assertFalse((self.root/'b2/R0001/panel.json').exists())
        for name in w.MODULES:
            w.same(w.load(self.work/(name+'.json')),'a1',1)
        with self.assertRaises(ValueError):
            w.same(dict(package='a1',revision=True),'a1',1)
        self.assertIn('volume.json',self.run_cmd('audit',self.root,ok=False))

    def test_cross_checks(self):
        data=dict(panel=dict(drafts=['a.pdf'],technical_total=10,criteria=[dict(name='摄影',max=10)]),
                  commercial=dict(quote=[dict(id='A',unit='场',qty=2)]),
                  manuscript=dict(documents={'a.pdf':{}},facts=[dict(commercial_id='A',unit='场',value=2)]))
        volume=dict(documents={'a.pdf':{}},technical_total=10,locked_outline=data['panel']['criteria'])
        problems=[]
        w.cross_check(data,problems)
        w.cross_check_final(data,volume,problems)
        self.assertFalse(problems)
        data['panel']['drafts']=['old.pdf']
        data['commercial']['quote'][0]['qty']=1
        volume.update(technical_total=9,locked_outline=[dict(name='摄影',max=9)])
        w.cross_check(data,problems)
        w.cross_check_final(data,volume,problems)
        self.assertEqual(len(problems),5)

    def test_portfolio(self):
        p=self.work/'portfolio.json'
        self.run_cmd('init',p,'--package','a1',script='portfolio')
        doc=w.load(p)
        doc.update(scope='模拟主视觉',industry='教育',basis='模拟第1项')
        doc['strategy'].update(audience='家长',decision='理解课程',action='查看课程样例')
        doc['research'][0].update(source='模拟附件',location='首行',checked='2020-01-01',fact='一张竖版')
        doc['required'][0].update(clause='模拟第1项',spec='竖版',count=2)
        from test_scene import png
        a=self.work/'a.png'
        a.write_bytes(png(16))
        self.run_cmd('seal',p,script='portfolio',ok=False)
        doc['works'][0].update(file=a.name,purpose='模拟成稿',credit='合成图',rights='仅测试')
        b=self.work/'b.png'
        b.write_bytes(a.read_bytes())
        doc['works'].append(dict(doc['works'][0],file=b.name))
        def save():
            p.write_text(json.dumps(doc),encoding='utf-8')
        save()
        self.assertIn('重复计件',self.run_cmd('seal',p,script='portfolio',ok=False))
        b.write_bytes(png(120))
        self.run_cmd('seal',p,script='portfolio')
        self.run_cmd('check',p,script='portfolio',ok=False)
        for item in doc['works']:
            item.update(status='通过',review='合成文件校验测试')
        save()
        self.run_cmd('check',p,script='portfolio')
        b.write_bytes(png(205))
        self.run_cmd('check',p,script='portfolio',ok=False)

    def test_creative_svg_without_render_and_native_schedule(self):
        from zipfile import ZipFile
        import portfolio
        d = portfolio.template("a1", 1)
        d.update(scope="复核", industry="活动", basis="测试", research=[], research_limit="内部演练")
        d["strategy"].update(audience="观众", decision="选场", action="预约", evidence=[])
        item, work = d["required"][0], d["works"][0]
        item.update(kind="主视觉", clause="A", spec="首屏")
        work.update(file="draft.svg", purpose="展示")
        (self.work / "draft.svg").write_text("<svg />")
        with self.assertRaisesRegex(ValueError, "SVG"):
            portfolio.snapshot(d, self.work, new_seal=True)
        self.assertIn("draft.svg", portfolio.snapshot(d, self.work))  # 历史记录可读
        item["kind"] = "排期"
        work["file"] = "plan.pdf"
        (self.work / "plan.pdf").write_bytes(b"%PDF-1.7")
        with self.assertRaisesRegex(ValueError, "可编辑"):
            portfolio.snapshot(d, self.work, new_seal=True)
        work["schedule_source"] = "plan.xlsx"
        for version in ("first", "changed"):
            with ZipFile(self.work / "plan.xlsx", "w") as z:
                z.writestr("[Content_Types].xml", "<Types/>")
                z.writestr("xl/workbook.xml", "<workbook/>")
                z.writestr("xl/worksheets/sheet1.xml", version)
            files = portfolio.snapshot(d, self.work, new_seal=True)
            self.assertEqual(set(files), {"plan.pdf", "plan.xlsx"})
            if version == "first":
                old = files
            else:
                self.assertNotEqual(files, old)

    def test_unrelated_scene(self):
        import portfolio
        d=portfolio.template('a1',1)
        d.update(scope='构造数据',industry='文旅',basis='测试',research=[],research_limit='无外部资料')
        d['strategy'].update(audience='观众',decision='选择入口',action='识别门头',evidence=[])
        d['required'][0].update(kind='展陈',clause='测试项',spec='入口',spatial=True,scene='scene.json')
        d['works'][0].update(file='preview.svg',purpose='正视')
        d['scenes']=['scene.json']
        (self.work/'preview.svg').write_text('<svg width="10" height="10"></svg>')
        w.write(self.work/'scene.json',dict(sealed=dict(views=dict(hero='unrelated'))))
        with self.assertRaisesRegex(ValueError,'封存视图'):
            portfolio.snapshot(d,self.work)

    def test_do_not_drop_previous_returned_items(self):
        old=dict(package='a1',revision=1,sealed={'test':1},carry={},
                 reviews={'技术':dict(status='返工',owner='总编',note='数量不一致',items={})})
        w.write(self.work/'panel.json',old)
        self.run_cmd('revise',self.root,'a1','--reason','更正')
        x=self.root/'a1/R0002'
        with self.assertRaisesRegex(ValueError,'未正确继承'):
            w.compare_prior(x,'a1',2,dict(previous='',carry={}))

    def test_industry(self):
        result=self.run_cmd('--delivery','film','--mode','sample','--scene','agriculture','education',script='route')
        for key in ('agriculture.md','education.md','portfolio.md'):
            self.assertIn(key,result)
