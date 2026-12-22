#!/usr/bin/env python3
"""离线试算同场地的一次换场。用 UTC 偏移不变的当地时间，跨夜写明次日。"""

import argparse
from datetime import datetime, timedelta
import json
import re


def local_time(value):
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}", value):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError("请用有效的当地日期及时间 YYYY-MM-DDTHH:MM")


def estimate(finish, next_start, steps, entry, delay=0):
    """换场工序串行完成后再入场。提前就绪时仍按原计划开演。"""
    end, start = local_time(finish), local_time(next_start)
    if start < end:
        raise ValueError("下一场开演早于计划收场，跨午夜请填写次日日期")
    if not steps or any(type(n) is not int or n < 0 for n in (*steps, entry, delay)):
        raise ValueError("请列出换场步骤，所有用时和延误均须为非负整数分钟")
    window = (start - end) // timedelta(minutes=1)
    turnover = sum(steps)
    required = turnover + entry
    slack = window - required
    try:
        latest = start - timedelta(minutes=required)
        ready = end + timedelta(minutes=required + delay)
    except OverflowError:
        raise ValueError("推算时刻超出日期范围，请核对分钟数") from None
    return dict(
        window_min=window, steps_min=turnover, entry_min=entry, delay_min=delay,
        planned_buffer_min=max(0, slack), planned_shortfall_min=max(0, -slack),
        remaining_buffer_min=max(0, slack - delay), shortfall_min=max(0, delay - slack),
        latest_finish=latest.isoformat(timespec="minutes"),
        ready_at=ready.isoformat(timespec="minutes"),
        expected_start=max(start, ready).isoformat(timespec="minutes"),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--finish", required=True, help="前场计划收场，格式 YYYY-MM-DDTHH:MM")
    p.add_argument("--next", dest="next_start", required=True, help="下一场原定开演，格式同上")
    p.add_argument("--steps", type=int, nargs="+", required=True, help="各串行换场步骤的分钟数")
    p.add_argument("--entry", type=int, required=True, help="预留观众入场分钟数")
    p.add_argument("--delay", type=int, default=0, help="前场收场延误分钟数，默认 0")
    try:
        print(json.dumps(estimate(**vars(p.parse_args())), indent=2))
    except ValueError as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
