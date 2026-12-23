#!/usr/bin/env python3
"""只读复核本地影片的主画面、解码及约定规格。用法见 --help。"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def _positive(value, field):
    text = str(value).strip()
    if not re.fullmatch(r"(?:[0-9]{1,12}(?:[./][0-9]{1,12})?|\.[0-9]{1,12})", text):
        raise ValueError(field + "须为正数或正分数")
    try:
        number = Fraction(text)
    except (ValueError, ZeroDivisionError):
        raise ValueError(field + "无效") from None
    if number <= 0:
        raise ValueError(field + "须大于零")
    return number


def _run(tool, args, output=subprocess.PIPE):
    try:
        result = subprocess.run([tool, "-v", "error", *args], stdin=subprocess.DEVNULL,
                                stdout=output, stderr=subprocess.PIPE, timeout=1800)
    except subprocess.TimeoutExpired:
        raise ValueError(Path(tool).name + " 检查超时，未完成复核") from None
    if result.returncode or result.stderr:
        detail = result.stderr.decode("utf-8", "replace").strip()[:350]
        raise ValueError(Path(tool).name + " 无法完整读取或解码影片 " + detail)
    return result.stdout


def _timeline(lines, stream, size, seconds, fps):
    # ffprobe emits decoded frames in display order. Sorting packets would hide bad timestamps.
    tick = _positive(stream["time_base"], "视频时基")
    if fps and fps * tick > 1:
        raise ValueError("视频时基不足以核对指定帧率")
    count = 0
    first = last = tail = None
    for line in lines:
        if not line.startswith(b"frame|"):
            continue
        fields = dict(part.split(b"=", 1) for part in line.rstrip().split(b"|") if b"=" in part)
        if (int(fields[b"width"]), int(fields[b"height"])) != size:
            raise ValueError("影片画幅在播放中改变")
        if fields.get(b"pts", b"N/A") == b"N/A":
            raise ValueError("缺少可核对的画面呈现时间戳")
        now = int(fields[b"pts"])
        if first is None:
            first = now
        elif now <= last:
            raise ValueError("画面呈现时间戳重复或倒退")
        # Permit quantisation by a coarse container clock, but not a missing frame.
        if fps and abs((now - first) * tick * fps - count) >= min(tick * fps, 1):
            raise ValueError("第 %d 帧偏离指定恒定帧率 %s" % (count + 1, fps))
        count += 1
        last = now
        tail = fields.get(b"duration", fields.get(b"pkt_duration", b"N/A"))
    if count < 2:
        raise ValueError("未解码出连续视频画面")
    if tail not in (b"N/A", b"0"):
        span = last - first + int(_positive(tail.decode("ascii"), "末帧时长"))
    else:
        span = int(stream.get("duration_ts") or 0)
    if span <= last - first:
        raise ValueError("无法核定画面结束时间")
    actual = span * tick
    if fps and abs(actual * fps - count) >= min(tick * fps, 1):
        raise ValueError("末帧时长与指定恒定帧率不符")
    if seconds is not None:
        # When no frame rate was requested, tolerate one tick of the media clock.
        slack = max(tick, Fraction(1, 2) / fps) if fps else tick
        if abs(actual - seconds) > slack:
            raise ValueError("画面时长不符，实测 %.6f 秒" % float(actual))
    return count, actual


def verify(path, *, seconds=None, size=None, fps=None, audio=False):
    """Return measured values. Raise ValueError on failed or incomplete technical checks."""
    if type(audio) is not bool:
        raise ValueError("音轨要求须为布尔值")
    duration = _positive(seconds, "目标时长") if seconds is not None else None
    rate = _positive(fps, "目标帧率") if fps is not None else None
    if size is not None and not re.fullmatch(r"[1-9][0-9]{0,5}x[1-9][0-9]{0,5}", str(size), re.I):
        raise ValueError("编码画幅格式应为 1920x1080")
    try:
        media = Path(path).resolve()
        if not media.is_file() or not media.stat().st_size:
            raise ValueError("请指定非空的本地影片")
        probe, decoder = shutil.which("ffprobe"), shutil.which("ffmpeg")
        if not probe or not decoder:
            raise ValueError("未找到 FFprobe 或 FFmpeg，请安装两者并加入 PATH 后再复核影片")
        source = ["-protocol_whitelist", "file", "-i", str(media)]
        data = _run(probe, ["-of", "json", "-show_entries",
                           "stream=index,codec_type,time_base,width,height,duration_ts:"
                           "stream_disposition=attached_pic", *source])
        streams = json.loads(data)["streams"]
        main = next((s for s in streams if s["codec_type"] == "video"
                     and not s.get("disposition", {}).get("attached_pic")), None)
        if main is None:
            raise ValueError("没有可检查的视频轨，封面图片不计")
        index = str(int(main["index"]))
        dimensions = int(main["width"]), int(main["height"])
        measured = "%dx%d" % dimensions
        if min(dimensions) <= 0 or (size is not None and str(size).lower() != measured):
            raise ValueError("编码画幅不符，实测 " + measured)
        sound = sum(s["codec_type"] == "audio" for s in streams)
        if audio and not sound:
            raise ValueError("缺少要求的音轨")
        # Keep only compact timing data in an automatically discarded temporary file.
        with tempfile.TemporaryFile() as times:
            _run(probe, ["-select_streams", index, "-show_frames", "-show_entries",
                         "frame=pts,duration,pkt_duration,width,height:frame_side_data=",
                         "-of", "compact=p=1:nk=0", *source], output=times)
            times.seek(0)
            frames, span = _timeline(times, main, dimensions, duration, rate)
        _run(decoder, ["-nostdin", "-xerror", "-abort_on", "empty_output_stream",
                       *source, "-map", "0:" + index, "-map", "0:a?", "-f", "null", "-"],
             output=subprocess.DEVNULL)
    except (OSError, RuntimeError, TypeError, KeyError, AttributeError, OverflowError,
            json.JSONDecodeError, IndexError) as exc:
        raise ValueError("未完成技术复核，请核对文件、工具及媒体信息 " + str(exc)) from exc
    return dict(file=media.name, decoded=True, size=measured, seconds=round(float(span), 9),
                frames=frames, average_fps=str(frames / span), checked_fps=str(rate) if rate else None,
                audio_tracks=sound, checks=dict(size=size is not None, seconds=duration is not None,
                                               fps=rate is not None, audio=audio),
                scope="主视频轨编码尺寸及呈现时长，主视频与音轨解码。恒帧率仅在指定时核对。"
                      "画面创意、字幕、音轨内容与声画同步须另行审听审看。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", help="本地影片路径")
    parser.add_argument("--seconds", help="目标画面秒数，如 60 或 10.5")
    parser.add_argument("--size", help="目标编码尺寸，如 1920x1080")
    parser.add_argument("--fps", help="仅在要求恒定帧率时指定，如 24 或 30000/1001")
    parser.add_argument("--audio", action="store_true", help="要求存在可解码的音轨")
    args = parser.parse_args()
    try:
        result = verify(args.file, seconds=args.seconds, size=args.size, fps=args.fps, audio=args.audio)
    except ValueError as exc:
        parser.exit(1, "影片核查暂停。" + str(exc) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
