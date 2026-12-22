"""Network-free checks for the beginning of a bid."""
import io
import json
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from email.message import Message

SKILL = Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid"
sys.path.insert(0, str(SKILL / "scripts"))
import check_update as u


class Tests(unittest.TestCase):
    def fake(self, remote, local="3.2.0"):
        with patch.object(u, "installed", return_value=local), patch.object(u, "latest", return_value=remote):
            return u.probe()

    def test_collaboration_release_notification(self):
        for old in ("3.2.0", "3.3.0", "4.0.0"):
            with self.subTest(installed=old):
                result = self.fake("4.1.0", old)
                self.assertEqual(result["status"], "update_available")
                self.assertEqual(result["installed"], old)
                self.assertEqual(result["url"], u.BASE + "tag/v4.1.0")
                self.assertIn("本次沿用当前版本", result["message"])
        self.assertEqual(self.fake("4.1.0", "4.1.0")["status"], "current")
        self.assertEqual(self.fake("4.0.0", "4.1.0")["status"], "ahead")

    def test_version_order(self):
        self.assertEqual(self.fake("3.10.0")["status"], "update_available")
        self.assertEqual(self.fake("3.2.0")["status"], "current")
        self.assertEqual(self.fake("2.99.99")["status"], "ahead")
        for version in ("v3.3.0", "3.3.0-beta", "3.3.1/../x", None, "3.3.0\n"):
            self.assertEqual(self.fake(version)["status"], "unavailable")

    def test_offline(self):
        with patch.object(u,"latest") as lookup:
            self.assertEqual(u.probe(offline=True)["status"], "offline")
            lookup.assert_not_called()

    def test_only_release_tag(self):
        obj = dict(draft=False,prerelease=False,tag_name="v30.0.0",body="ignored",html_url="https://example.org")
        with patch.object(u.request, "build_opener") as b:
            op = b.return_value.open
            op.return_value=io.BytesIO(json.dumps(obj).encode())
            data=u.probe()
            self.assertEqual(data["url"],u.BASE+"tag/v30.0.0")
            req=op.call_args[0][0]
            self.assertEqual(req.full_url,u.API)
            self.assertIsNone(req.data)
            self.assertIsNone(req.get_header("Authorization"))
            self.assertNotIn("ignored",str(data))

    def test_reject_redirects(self):
        for dest,expected in ((u.BASE+"tag/v3.7.0","3.7.0"),("https://example.org/tag/v3.7.0",None),
                              (u.BASE+"tag/v4.0.0-alpha.1",None)):
            hdr=Message()
            hdr["Location"]=dest
            with patch.object(u.request,"build_opener") as b:
                op=b.return_value.open
                op.side_effect=[URLError("offline"), HTTPError(u.BASE+"latest",302,"Redirect",hdr,io.BytesIO())]
                self.assertEqual(u.probe().get("latest"),expected)
                self.assertEqual(op.call_count,2)
                self.assertEqual(op.call_args[0][0].get_method(),"HEAD")

    def test_timeout(self):
        with patch.object(u,"latest",side_effect=lambda: time.sleep(0.2)):
            self.assertEqual(u.probe(timeout=.01)["status"],"unavailable")
    def test_unreachable(self):
        with patch.object(u.request,"build_opener") as b:
            b.return_value.open.side_effect=URLError("not connected")
            self.assertEqual(u.probe()["status"],"unavailable")

    def test_release_consistency(self):
        meta=json.loads((SKILL.parents[1]/".codex-plugin/plugin.json").read_text(encoding="utf-8"))
        skill=(SKILL/"SKILL.md").read_text(encoding="utf-8")
        self.assertIn('version: "'+u.installed()+'"',skill)
        self.assertEqual(u.installed(),meta["version"])
        self.assertIn("scripts/check_update.py --json",skill)
