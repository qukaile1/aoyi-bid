"""Offline synthetic sign-offs. No personal identities or project evidence."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS=Path(__file__).resolve().parents[1]/'plugins/aoyi-bid/skills/aoyi-media-bid/scripts'
sys.path.insert(0,str(SCRIPTS))
from decisions import KEY, STEPS, Log, check_command
import workbench as wb


class Decisions(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name).resolve()
        self.root=self.path/'测试 批次'
        queue=self.path/'测试.json'
        wb.write(queue,[dict(package=k,project='模拟',lot=k,source='合成样例') for k in ('one','two')])
        self.cmd('new',queue,self.root,script='workbench')
        self.work=self.root/'one/R0001'
        self.other=self.root/'two/R0001'
        std=contextlib.redirect_stdout(io.StringIO())
        std.__enter__()
        self.addCleanup(std.__exit__,None,None,None)

    def cmd(self,*args,ok=True,script='decisions'):
        p=subprocess.run([sys.executable,'-B',str(SCRIPTS/(script+'.py')),*map(str,args)],
                         text=True,capture_output=True)
        out=p.stdout+p.stderr
        self.assertEqual(p.returncode,0 if ok else 1,out)
        self.assertNotIn('Traceback',out)
        return out

    def revise(self,mode='B'):
        self.cmd('revise',self.root,'one','--reason','模拟更正','--mode',mode,script='workbench')
        self.work=wb.revision(self.work.parent)[0]

    def card(self,stage='intake',kind='gate',**props):
        p=self.work/(stage+'.txt')
        if not p.exists():
            p.write_text('示例',encoding='utf-8')
        data=dict(package='one',revision=Log(self.work).rev,stage=stage,kind=kind,role='负责人',
                  basis='模拟简报有两种执行范围',question=stage+' 如何处理？',recommend='B',
                  reason='需再核对工作量',files=[p.name],options={
                      'A':dict(action='approve',label='按本稿范围继续',impact='进入本阶段后续'),
                      'B':dict(action='hold',label='先核实',impact='等待补件'),
                      'C':dict(action='revise',label='修改',impact='本步修改后再问'),
                      'D':dict(action='stop',label='放弃本包',impact='停止本包工作')})
        data.update(props)
        return data

    def ask(self,*args,**kwargs):
        c=self.card(*args,**kwargs)
        log=Log(self.work)
        log.ask(c)
        return log.ref(len(log.events))

    def answer(self,ref,k='A'):
        Log(self.work).answer(ref,k,'负责人','选'+k)

    def gate(self,stage,**opts):
        log=Log(self.work)
        log.guard(stage)
        ref=self.ask(stage,**opts)
        with self.assertRaises(ValueError):
            Log(self.work).guard(stage)
        self.answer(ref)
        self.assertTrue(Log(self.work).approved(stage))
        return ref

    def test_default_and_all_six(self):
        self.assertEqual(wb.load(self.work/'job.json')['mode'],'B')
        self.assertEqual(KEY,('intake','art','plan','draft','business','assembly'))
        for step in STEPS:
            if step not in KEY:
                Log(self.work).guard(step)
                continue
            with self.assertRaises(ValueError):
                Log(self.work).guard('final')
            self.gate(step)
        Log(self.work).guard('final')
        with self.assertRaises(ValueError):
            Log(self.work).bound_final()

    def test_receipts_required_for_actual_final_documents(self):
        wb.write(self.work/'commercial.json',{'simulation':True})
        wb.write(self.work/'volume.json',{'documents':{'sample.pdf':'mock'}})
        f=self.work/'sample.pdf'
        f.write_bytes(b'sample')
        for stage in KEY:
            self.gate(stage)
        self.cmd('check',self.work,'final')
        f.write_bytes(b'new')
        self.cmd('check',self.work,'final',ok=False)
        self.assertFalse(Log(self.work).approved('assembly'))
        self.assertTrue(Log(self.work).approved('business'))
        (self.work/'commercial.json').write_text('{}')
        self.assertFalse(Log(self.work).approved('business'))

    def test_unresolved_persists_one_lot_only(self):
        ref=self.ask('intake','doubt')
        self.assertIn('先核实',self.cmd('status',self.work))
        self.assertIn(ref,self.cmd('resume',self.root,script='workbench'))
        self.cmd('check',self.work,'intake',ok=False)
        self.cmd('check',self.other,'intake')
        self.cmd('record',self.root,'one','--stage','intake','--by','统筹','--next','审稿',
                 'intake.txt',ok=False,script='workbench')
        self.cmd('answer',self.other,ref,'A','--by','统筹','--reply','选A',ok=False)
        self.answer(ref,'B')
        self.cmd('check',self.work,'intake',ok=False)
        self.answer(ref)
        self.cmd('check',self.work,'intake')
        self.cmd('check',self.work,'art',ok=False)
        self.assertIn('按本稿范围继续',self.cmd('status',self.work))

    def test_ambiguous_or_mixed_replies_fail(self):
        ref=self.ask()
        for text in ('','收到','好','继续','不要选A','A 或 B','暂选A','选B','选A，前提是降价','另一个包选A'):
            with self.assertRaises(ValueError):
                Log(self.work).answer(ref,'A','统筹',text)
        for actor in ('AI','Codex','系统',''):
            with self.assertRaises(ValueError):
                Log(self.work).answer(ref,'A',actor,'选A')
        self.assertEqual(len(Log(self.work).events),1)
        self.cmd('answer',self.work,ref,'A','--by','统筹','--reply','选择Ａ。')
        self.cmd('answer',self.work,ref,'A','--by','统筹','--reply','选A',ok=False)
        self.assertIn('选择Ａ。',self.cmd('history',self.work))

    def test_invalid_cards_and_order(self):
        for change in (dict(options={}),dict(package='two'),dict(revision=2),dict(recommend='E'),
                       dict(files=['../job.json']),dict(files=[]),dict(answer='A'),dict(reason='待定'),
                       dict(files=['job.json']),dict(stage='assembly')):
            with self.assertRaises(ValueError):
                self.ask(**change)
        self.assertFalse(Log(self.work).events)
        first=self.ask()
        issue=self.ask('intake','major')
        with self.assertRaises(ValueError):
            self.answer(first)
        self.answer(issue)
        self.answer(first)

    def test_no_auto_pass_on_changes(self):
        self.gate('intake')
        art=self.gate('art')
        self.gate('plan')
        (self.work/'art.txt').write_text('changed')
        log=Log(self.work)
        self.assertTrue(log.approved('intake'))
        self.assertFalse(log.approved('plan'))
        with self.assertRaises(ValueError):
            log.guard('draft')
        replacement=self.ask('art',replace=art)
        self.answer(replacement)
        self.assertTrue(Log(self.work).approved('art'))
        self.assertFalse(Log(self.work).approved('plan'))

    def test_revise_only_allows_same_stage(self):
        ref=self.ask()
        self.answer(ref,'C')
        (self.work/'intake.txt').write_text('revised')
        self.assertIn('仅可',self.cmd('check',self.work,'intake'))
        self.cmd('check',self.work,'art',ok=False)
        self.gate('intake',replace=ref)

    def test_stop_reopen(self):
        ref=self.ask()
        self.answer(ref,'D')
        self.cmd('revise',self.root,'one','--reason','新版本',script='workbench',ok=False)
        for bad in ('不要重开本包','可以','重新开启另一包'):
            self.cmd('reopen',self.work,ref,'--by','负责人','--reply',bad,ok=False)
        self.cmd('check',self.work,'intake',ok=False)
        self.cmd('reopen',self.work,ref,'--by','负责人','--reply','确认重开')
        self.gate('intake',replace=ref)

    def test_late_uncertainty_requires_fresh_approval(self):
        self.gate('intake')
        art=self.gate('art')
        self.gate('plan')
        issue=self.ask('art','doubt')
        self.assertFalse(Log(self.work).approved('art'))
        self.assertFalse(Log(self.work).approved('plan'))
        self.answer(issue)
        with self.assertRaises(ValueError):
            Log(self.work).guard('draft')
        self.answer(self.ask('art',replace=art))
        self.assertTrue(Log(self.work).approved('art'))
        self.assertFalse(Log(self.work).approved('plan'))

    def test_reopen_does_not_release_other_questions(self):
        ref=self.gate('intake')
        pending=self.ask('intake','doubt')
        held=self.ask('intake','major')
        self.answer(held,'B')
        self.cmd('reopen',self.work,pending,'--by','负责人','--reply','确认重开',ok=False)
        self.cmd('reopen',self.work,ref,'--by','负责人','--reply','确认重开')
        log=Log(self.work)
        self.assertEqual(log.items[pending]['state'],'ask')
        self.assertEqual(log.items[held]['state'],'hold')
        self.cmd('check',self.work,'intake',ok=False)
        self.cmd('record',self.root,'one','--stage','intake','--by','统筹','--next','确认',
                 'intake.txt',script='workbench',ok=False)
        self.answer(pending)
        self.cmd('check',self.work,'intake',ok=False)
        Log(self.work).answer(held,'A','负责人','A. 按本稿范围继续')
        self.gate('intake',replace=ref)

    def test_A_every_stage(self):
        self.revise('A')
        for i,stage in enumerate(STEPS):
            if i:
                with self.assertRaises(ValueError):
                    Log(self.work).guard(stage)
                self.gate(list(STEPS)[i-1])
        self.gate('assembly')
        Log(self.work).guard('final')

    def test_C_explicit_step_only(self):
        self.revise('C')
        self.cmd('check',self.work,'business',ok=False)
        for bad in ('不要开始商务','只做样章','只查商务再定价','好的','开始所有工作'):
            with self.assertRaises(ValueError):
                check_command('start','统筹',bad,'business')
        self.cmd('start',self.work,'business','--by','统筹','--reply','只查商务')
        self.cmd('check',self.work,'business')
        self.cmd('check',self.work,'research',ok=False)
        self.gate('business')
        self.assertIn('等待本步指令',self.cmd('status',self.work))
        self.cmd('check',self.work,'review',ok=False)
        self.cmd('check',self.work,'final',ok=False)
        self.cmd('start',self.work,'bulk','--by','统筹','--reply','开始 bulk',ok=False)
        self.cmd('start',self.work,'plan','--by','统筹','--reply','只列技术标目录，完成后停下')
        ref=self.ask('plan','doubt')
        self.cmd('check',self.work,'plan',ok=False)
        self.answer(ref)
        self.gate('plan')

    def test_legacy_work_no_inferred_approval(self):
        p=self.work/'job.json'
        old=wb.load(p)
        old.pop('mode')
        p.write_text(json.dumps(old))
        self.assertEqual(Log(self.work).mode,'B')
        self.cmd('check',self.work,'art',ok=False)
        self.assertIn('协同暂停',self.cmd('audit',self.root,'one','--draft',script='workbench',ok=False))

    def test_reuse_verified_prior_scope_only(self):
        for stage in KEY:
            self.gate(stage)
        prior=self.work
        self.revise()
        self.assertFalse(Log(self.work).approved('intake'))
        self.cmd('check',prior,'intake',ok=False)
        for p in prior.glob('*.txt'):
            shutil.copyfile(p,self.work/p.name)
        (self.work/'draft.txt').write_text('changed')
        self.cmd('carry',self.work,'--before','business','--reason','商务变化',ok=False)
        with self.assertRaises(ValueError):
            Log(self.work).carry('assembly','不能沿用商务')
        msg=self.cmd('carry',self.work,'--before','draft','--reason','仅样章起变动')
        self.assertIn('沿用 one/R0001/',msg)
        log=Log(self.work)
        log.guard('draft')
        for s in ('draft','business','assembly'):
            self.assertFalse(log.approved(s))
        self.assertTrue(log.approved('plan'))
        self.assertTrue(Log(prior).approved('assembly'))
        self.cmd('carry',self.work,'--before','draft','--reason','重复',ok=False)

    def test_scope_and_conflicting_writers(self):
        original=Log(self.work)
        self.ask()
        with self.assertRaises(FileExistsError):
            original.ask(self.card())
        shutil.copytree(self.work/'decisions',self.other/'decisions')
        self.cmd('status',self.other,ok=False)
        self.assertEqual(len(Log(self.work).events),1)


if __name__=='__main__':
    unittest.main()
