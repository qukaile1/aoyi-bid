"""Offline checks for the local motion-preview verifier. No project footage required."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1] / "plugins/aoyi-bid/skills/aoyi-media-bid/scripts"
sys.path.insert(0, str(HERE))
import film_check as film


def frame_lines(timestamps=(0, 1001, 2002), last=1001):
    return "".join("frame|pts=%s|duration=%s|width=96|height=64|\n" % (t, last)
                   for t in timestamps).encode()


class FilmCheckTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "本地 样片.mp4"
        self.file.write_bytes(b"synthetic file for mocked probes")
        self.video = dict(codec_type="video", time_base="1/30000", width=96, height=64, index=1)
        self.streams = [dict(codec_type="video", disposition=dict(attached_pic=1)), self.video]
        self.frames = frame_lines()
        self.decoder_exit = 0

    def run_double(self, cmd, **kwargs):
        self.assertIn("-protocol_whitelist", cmd)
        self.assertIn(str(self.file.resolve()), cmd)
        data, code = b"", 0
        if "-show_frames" in cmd:
            self.assertEqual(cmd[cmd.index("-select_streams") + 1], "1")
            kwargs["stdout"].write(self.frames)
        elif "-show_entries" in cmd:
            data = json.dumps(dict(streams=self.streams)).encode()
        else:
            self.assertIn("-xerror", cmd)
            self.assertIn("0:1", cmd)
            self.assertIn("0:a?", cmd)
            code = self.decoder_exit
        return subprocess.CompletedProcess(cmd, code, stdout=data, stderr=b"")

    def inspect(self, **options):
        with patch.object(film.shutil, "which", side_effect=lambda name: name), \
                patch.object(film.subprocess, "run", side_effect=self.run_double):
            return film.verify(self.file, **options)

    def test_fractional_rate_and_technical_limits(self):
        self.streams.append(dict(codec_type="audio"))
        report = self.inspect(fps="30000/1001", audio=True, seconds="0.1001", size="96x64")
        self.assertEqual(report["checked_fps"], "30000/1001")
        self.assertEqual(report["audio_tracks"], 1)
        self.assertTrue(report["decoded"])
        self.assertTrue(all(report["checks"].values()))
        json.dumps(report)

    def test_optional_checks_are_not_claimed(self):
        self.frames = frame_lines((0, 200, 900))
        report = self.inspect()
        self.assertFalse(any(report["checks"].values()))
        self.assertIsNone(report["checked_fps"])
        with self.assertRaisesRegex(ValueError, "恒定帧率"):
            self.inspect(fps=30)

    def test_wrong_specs_fail(self):
        for options in [dict(seconds=60), dict(size="1080x1920"), dict(fps=25), dict(audio=True)]:
            with self.subTest(spec=options), self.assertRaises(ValueError):
                self.inspect(**options)

    def test_bad_input_rejected_before_decode(self):
        with patch.object(film.subprocess, "run") as run:
            for options in [dict(size="0x64"), dict(seconds=-1), dict(seconds="nan"),
                            dict(fps="25/0"), dict(fps="1e99999999"), dict(fps=False), dict(audio=1)]:
                with self.subTest(spec=options), self.assertRaises(ValueError):
                    film.verify(self.file, **options)
            run.assert_not_called()

    def test_tool_required(self):
        with patch.object(film.shutil, "which", return_value=None):
            with self.assertRaisesRegex(ValueError, "PATH"):
                film.verify(self.file)

    def test_bad_timing(self):
        for pts in [(), (0,), (0, 1001, 1001), (0, 2002, 1001), ("N/A", 1, 2)]:
            self.frames = frame_lines(pts)
            with self.subTest(pts=pts), self.assertRaises(ValueError):
                self.inspect()
        # Same average, wrong cadence in the middle.
        self.frames = frame_lines((0, 900, 2002))
        with self.assertRaisesRegex(ValueError, "恒定帧率"):
            self.inspect(fps="30000/1001")

    def test_clock_quantization(self):
        self.video["time_base"] = "1/1000"
        self.frames = frame_lines((0, 33, 67), last=33)
        self.assertEqual(self.inspect(fps=30)["frames"], 3)

    def test_last_frame_requires_sufficient_timing_information(self):
        self.frames = frame_lines(last="N/A")
        with self.assertRaisesRegex(ValueError, "结束时间"):
            self.inspect()
        self.video["duration_ts"] = 3003
        self.assertEqual(self.inspect()["seconds"], 0.1001)

    def test_attached_picture_is_not_a_video(self):
        self.streams.pop()
        with self.assertRaisesRegex(ValueError, "封面"):
            self.inspect()

    def test_decode_requires_success(self):
        self.decoder_exit = 1
        with self.assertRaisesRegex(ValueError, "解码"):
            self.inspect()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requires FFmpeg and FFprobe")
    def test_real_silent_color_clip(self):
        self.file.unlink()
        command = ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                   "color=c=blue:s=96x64:r=24000/1001", "-frames:v", "24", "-an", "-c:v",
                   "mpeg4", str(self.file)]
        result = subprocess.run(command, capture_output=True, timeout=30)
        if result.returncode:
            self.skipTest("The test fixture needs the FFmpeg color source and MPEG-4 encoder")
        cli = [sys.executable, "-B", str(HERE / "film_check.py"), str(self.file), "--size",
               "96x64", "--fps", "24000/1001", "--seconds", "1.001"]
        data = json.loads(subprocess.check_output(cli, timeout=30))
        self.assertEqual((data["frames"], data["audio_tracks"]), (24, 0))
        for options in [dict(audio=True), dict(seconds=2), dict(fps=30), dict(size="64x96")]:
            with self.subTest(spec=options), self.assertRaises(ValueError):
                film.verify(self.file, **options)
        self.file.write_bytes(self.file.read_bytes()[:64])
        with self.assertRaises(ValueError):
            film.verify(self.file)
