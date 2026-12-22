"""Offline synthetic decision tests for independent questions."""
from contextlib import redirect_stdout
from pathlib import Path
import io
import subprocess
import sys
import tempfile
import unittest

scripts=Path(__file__).resolve().parents[1]/'plugins/aoyi-bid/skills/aoyi-media-bid/scripts'
sys.path.insert(0,str(scripts))
from decisions import Log
import workbench as wb


class Approval(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        sink=redirect_stdout(io.StringIO())
        sink.__enter__()
        self.addCleanup(sink.__exit__,None,None,None)
        base=Path(tmp.name).resolve()/'demo'
        base.mkdir()
        wb.make_revision(base,dict(package='demo',project='合成',lot='测试',source='演练'),1,'测试')
        self.work=base/'R0001'
        (self.work/'成果.md').write_text('演练稿',encoding='utf-8')

    def ask(self,question='场地',label='用北门',**extra):
        c=dict(package='demo',revision=1,stage='intake',kind='doubt',role='负责人',
               question=question+'？',basis='合成材料',files=['成果.md'],recommend='A',reason='符合要求',
               options={k:dict(label=t,action=a,impact='合成依据') for k,t,a in (
                   ('A',label,'approve'),('B','等补件','hold'),('C','返工','revise'),('D','放弃本包','stop'))})
        c.update(extra)
        log=Log(self.work)
        log.ask(c)
        return log.ref(len(log.events))

    def run_cli(self,op,*args,ok=True):
        result=subprocess.run([sys.executable,'-B',str(scripts/'decisions.py'),op,str(self.work),*args],
                              text=True,capture_output=True)
        self.assertEqual(result.returncode,0 if ok else 1,result.stdout+result.stderr)
        self.assertNotIn('Traceback',result.stderr)
        return result.stdout

    def answer(self,text,by='负责人'):
        Log(self.work).answer(None,None,by,text)

    def test_by_question_one_write_and_replay(self):
        a,b=self.ask(),self.ask('时段','周六上午')
        self.assertIn('待处理 2 项',self.run_cli('status'))
        raw='时段选B，场地选Ａ。'
        self.run_cli('answer','--by','负责人','--reply',raw)
        log=Log(self.work)
        self.assertEqual(len(log.events),3)
        self.assertEqual(log.items[a]['state'],'approve')
        self.assertEqual(log.items[b]['state'],'hold')
        self.assertEqual(log.items[a]['answer']['reply'],raw)
        self.assertEqual(log.items[b]['answer']['choice'],'B')
        self.assertIn(raw,self.run_cli('history'))
        self.assertRaises(ValueError,log.guard,'intake')
        self.answer('周六上午')
        Log(self.work).guard('intake')

    def test_unique_labels(self):
        self.ask()
        self.ask('时段','周六上午')
        self.answer('用北门，周六上午')
        Log(self.work).guard('intake')

    def test_atomic_rejection(self):
        self.ask()
        self.ask('时段','周六上午')
        for s in ('场地选A，时段选B，前提是降价','选A','按推荐','A，B','场地选A，时段不选A',
                  '场地选A，别的包选B','场地选A，时段选E','场地选A，场地选B','场地选A，时段选D',
                  '场地选A，时段选B还是A','场地选A，另一个包时段选A','场地选A，如果时段选A'):
            with self.subTest(s=s):
                self.assertRaises(ValueError,self.answer,s)
        self.assertRaises(ValueError,self.answer,'场地选A，时段选B','AI')
        self.assertEqual(len(Log(self.work).events),2)

    def test_distinct_roles_stages(self):
        self.ask()
        self.ask('时段','周六上午',role='制片')
        self.ask('主题','春日市集',stage='art')
        for text in ('场地选A，时段选B','主题选A，场地选A'):
            self.assertRaises(ValueError,self.answer,text)
        self.assertEqual(len(Log(self.work).events),3)

    def test_gate_cannot_bypass_doubt(self):
        self.ask()
        self.ask('参投','参与本包',kind='gate')
        self.assertRaises(ValueError,self.answer,'场地选A，参投选A')
        self.assertEqual(len(Log(self.work).events),2)
        self.answer('场地选A')
        self.answer('参与本包')
        self.assertTrue(Log(self.work).approved('intake'))

    def test_edit_and_replace(self):
        ref=self.ask(kind='gate')
        for s in ('本包修改一下','本包把标题改成另一包主题','本包把标题改成春日如果通过',
                  '本包改标题并递交','选A，但标题改成春日','其他包删除标题','本包只改报价',
                  '本包把标题改成春日，顺便提交','如果本包删除第一段','本包改标题？'):
            with self.subTest(s=s):
                self.assertRaises(ValueError,self.answer,s)
        raw='本包把标题改成春日市集'
        self.assertRaises(ValueError,Log(self.work).answer,ref,'A','负责人',raw)
        self.answer(raw)
        log=Log(self.work)
        self.assertEqual(log.items[ref]['state'],'revise')
        log.guard('intake')
        self.assertRaises(ValueError,log.guard,'research')
        (self.work/'成果.md').write_text('春日市集',encoding='utf-8')
        new=self.ask(kind='gate',replace=ref)
        self.assertFalse(Log(self.work).approved('intake'))
        Log(self.work).answer(new,'A','负责人','场地选A')
        self.assertTrue(Log(self.work).approved('intake'))

    def test_reopen_limited_to_approved_gate(self):
        ref=self.ask(kind='gate')
        self.answer('选A')
        self.run_cli('reopen',ref,'--by','负责人','--reply','本包只修改样章第三页标题，其他不变')
        self.assertFalse(Log(self.work).approved('intake'))
        self.assertRaises(ValueError,Log(self.work).guard,'research')
        new=self.ask(kind='gate',replace=ref)
        self.answer('放弃本包')
        self.run_cli('reopen',new,'--by','负责人','--reply','本包只删掉第一段',ok=False)
        self.assertEqual(Log(self.work).items[new]['state'],'stop')

    def test_old_punctuated_label(self):
        ref=self.ask(label='用北门，周六上午')
        Log(self.work).answer(ref,'A','负责人','A、用北门，周六上午')
        self.assertEqual(Log(self.work).items[ref]['state'],'approve')

    def test_digest_invalidation(self):
        self.ask()
        self.ask('时段','周六上午')
        log=Log(self.work)
        (self.work/'成果.md').write_text('修改稿',encoding='utf-8')
        self.assertRaises(ValueError,log.answer,None,None,'负责人','场地选A，时段选A')
        self.assertEqual(len(Log(self.work).events),2)


if __name__=='__main__':
    unittest.main()
