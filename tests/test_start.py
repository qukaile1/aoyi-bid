"""Choice of drafting basis is independent of attachments and knowledge permissions."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from test_routing import fragment, p


class StartingPoint(unittest.TestCase):
    def test_ask_before_lookup_or_dispatch(self):
        for attachment in (False, True):
            data=fragment()
            data.pop("proposal_start")
            if attachment:
                data["proposal"]={"direction":"上期方向","files":{"old.md":"test"}}
            with patch.object(p, "material") as lookup, patch.object(p, "choose") as choose:
                with self.assertRaisesRegex(ValueError,"基于原方案深化，还是从头策划"):
                    p.build(data, "ima", None, fragment=True)
                choose.assert_not_called()
                lookup.assert_not_called()

    def test_no_guess(self):
        for reply in ("", "有", "有旧稿", "继续", "还是从头策划？", "沿用还是从头策划", "按原方案扩写", "选A"):
            with self.subTest(reply=reply):
                data=fragment()
                data["proposal_start"]["reply"]=reply
                with self.assertRaisesRegex(ValueError,"这个项目之前"):
                    p.build(data,"none",None,fragment=True)

    def test_missing_original_requests_only_file(self):
        data=fragment()
        data["proposal_start"]=dict(mode="reuse",reply="保留原主题，细节重新策划")
        with self.assertRaisesRegex(ValueError,"补充或指定本包原方案") as error:
            p.build(data,"none",None,fragment=True)
        self.assertNotIn("还是从头策划",str(error.exception))

    def test_restart_cannot_carry_prior_work(self):
        data=fragment()
        data["proposal"]={"direction":"上期主题"}
        with self.assertRaisesRegex(ValueError,"旧方案"):
            p.build(data,"none",None,fragment=True)
        del data["proposal"]
        data["chapters"][0]["subs"][0]["expand"]={"add":"旧的派写"}
        with self.assertRaisesRegex(ValueError,"旧方案"):
            p.build(data,"none",None,fragment=True)

    def test_confirmed_fresh_and_changed_decision(self):
        data=fragment()
        data["proposal_start"]["reply"]="这次还是从头策划"
        d=p.build(data,"none",None,fragment=True)
        p.verify_plan(d,data)
        for key in ("core","1","1.1"):
            report=p.packet(d,key)[0]
            self.assertEqual(report["start_mode"],"fresh")
            self.assertNotIn("这次还是从头策划",json.dumps(report,ensure_ascii=False))
        data["proposal_start"]=dict(mode="reuse",reply="按旧案扩写")
        with self.assertRaisesRegex(ValueError,"变化"):
            p.verify_plan(d,data)

    def test_cli_pauses_and_resumes(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            data=fragment()
            choice=data.pop("proposal_start")
            src,dst=root/"scope.json",root/"signal.json"
            def run():
                src.write_text(json.dumps(data),encoding="utf-8")
                return subprocess.run([sys.executable,"-B",p.__file__,"plan",str(src),str(dst),
                                       "--fragment","--source","none"],capture_output=True,text=True)
            result=run()
            self.assertNotEqual(result.returncode,0)
            self.assertIn("有可沿用的方案吗",result.stderr)
            self.assertFalse(dst.exists())
            data["proposal_start"]=choice
            self.assertEqual(run().returncode,0)
            with redirect_stdout(io.StringIO()):
                d=p.open_map(dst,current=src)
            self.assertEqual(d["start_mode"],"fresh")
