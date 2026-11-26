from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

SPRINT_BEGIN = date(2026, 11, 27)
SPRINT_END = date(2026, 12, 10)
PRE_SPRINT_DAY = date(2026, 11, 26)
WEEKDAYS_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def get_study_date(now: Optional[datetime] = None) -> date:
    """Apply cross-midnight rule: 00:00-02:59 belongs to the previous study day."""
    if now is None:
        now = datetime.now()
    if now.hour < 3:
        return now.date() - timedelta(days=1)
    return now.date()


def get_sprint_day_index(d: date) -> Optional[int]:
    if d == PRE_SPRINT_DAY:
        return 0
    delta = (d - SPRINT_BEGIN).days + 1
    if 1 <= delta <= 14:
        return delta
    return None


def get_sprint_day_badge(date_str: str) -> str:
    try:
        d = date.fromisoformat(date_str)
    except ValueError:
        return ""
    wd = WEEKDAYS_CN[d.weekday()]
    idx = get_sprint_day_index(d)
    if idx == 0:
        return f"✨ 14天冲刺前夜 · Day 0 ({wd} · 今晚预热与收心)"
    if idx is not None:
        return f"🔥 14天考研冲刺 · Day {idx}/14 ({wd} · 锁定净学815m)"
    return ""


# Exact daily targets from 14_day_sprint_plan.md & camp14-schedule.js
_MATH_ZT_DAY = {
    1: "09真题全部18道非绿错题重算清零",
    2: "10(8题)+11(9题)真题非绿清零(共17题)",
    3: "12真题全部16道非绿错题重算清零",
    4: "13非绿(15题) + 🔥24真题3h全真模考(可换张四/李四/超越)",
    5: "14(14题)+15(10题)真题非绿清零(共24题)",
    6: "16真题全部14道非绿错题重算清零",
    7: "17真题全部15道非绿错题重算清零",
    8: "18非绿(14题) + 🔥25真题3h全真模考(可换张四/李四/超越)",
    9: "19真题全部16道非绿错题重算清零",
    10: "20真题全部21道非绿错题重算清零",
    11: "21非绿(11题) + 🔥26真题3h全真模考(可换张四/李四/超越)",
    12: "22(14题)+23(13题)真题收官(🎉09–26一轮全通)",
    13: "🔥数学冲刺模拟卷(一) 模考错题重算与选填热身",
    14: "🔥数学冲刺模拟卷(二) 模考错题重算与选填热身",
}

_MATH_XHY_DAY = {
    1: "《邂逅遗憾》高数Ch3积分全清(79) + Ch4微分方程前15",
    2: "《邂逅遗憾》高数Ch4收官(35) + Ch2导数全绿(61)",
    3: "《邂逅遗憾》高数Ch5多元微分(48) + Ch6二重积分(46)",
    4: "《邂逅遗憾》高数Ch1极限与函数性质(1-55题)",
    5: "《邂逅遗憾》高数Ch1收官(74) + Ch8空间几何前16题",
    6: "《邂逅遗憾》高数Ch8收官(14) + Ch7无穷级数(1-74)",
    7: "《邂逅遗憾》高数Ch7收官(14) + Ch9三重与线面全清(71)",
    8: "《邂逅遗憾》Ch10收官(🎉高数全绿) + 线代Ch1行列式(29)",
    9: "《邂逅遗憾》线代Ch2矩阵(47) + Ch3向量(44)",
    10: "《邂逅遗憾》线代Ch4方程组(21)+Ch5相似(29)+Ch6二次型(42)",
    11: "《邂逅遗憾》线代Ch7收官(🎉线代全绿) + 概率Ch1-2(28)",
    12: "《邂逅遗憾》概率Ch3二维(29)+Ch4数字特征(49)+Ch5大数(13)",
    13: "《邂逅遗憾》概率Ch6-8收官(🎉邂逅25章全书扫通)",
    14: "🏆《邂逅遗憾》&《历年真题》残余黄红题终极清零验收",
}

_MAJOR_851_DAY = {
    1: "南大851(07+08真题10题) + 强化Ch1(15) + 习题Ch1(1-60)",
    2: "南大851(09+10真题8题) + 强化Ch2(31) + 习题Ch1尾(28)&Ch2(1-30)",
    3: "南大851(11-13真题12题) + 强化Ch3(23) + 习题Ch2尾(36)&Ch3(44)",
    4: "南大851(14+15真题14题) + 强化Ch4傅氏(40) + 习题Ch4(前20)",
    5: "南大851(16+17真题14题) + 习题Ch4尾(22) + Ch8傅氏应用(45)",
    6: "南大851(18+19真题15题) + 强化Ch5拉氏(31) + 习题Ch5(前35)",
    7: "南大851(20真题10题) + 习题Ch5尾(31) + 强化Ch6离散复频(1-30)",
    8: "南大851(21+22真题26题) + 强化Ch6尾(25) + 习题Ch6 Z变换(1-30)",
    9: "南大851(23真题18道非绿) + 习题Ch6尾(27) + Ch7 DTFT(35)",
    10: "🎉D10收官：851(24-26真题26)+强化Ch7-8(40)+习题Ch9-10(75)",
    11: "🔥手头851模拟卷 第1套 (3h全真模考+订正) & 前10天残余吸收",
    12: "🔥手头851模拟卷 第2套 (3h全真模考+订正) & 前10天残余吸收",
    13: "🔥手头851模拟卷 第3套 (3h全真模考+订正) & 错题复盘",
    14: "🔥手头851模拟卷 第4套 (3h全真模考+订正) & 851终极验收",
}


def _item(time_range: str, category: str, title: str) -> Dict:
    return {
        "id": uuid.uuid4().hex[:8],
        "time_range": time_range,
        "category": category,
        "title": title,
        "done": False,
    }


def build_camp14_day_items(date_str: str) -> Optional[List[Dict]]:
    """Return structured tasks for Day 0 (2026-11-26) or Day 1-14 (11.27-12.10)."""
    try:
        d = date.fromisoformat(date_str)
    except ValueError:
        return None

    idx = get_sprint_day_index(d)
    if idx is None:
        return None

    if idx == 0:
        return [
            _item("19:00-20:00", "政治", "今晚热身：整理肖八错题或背诵核心分析题框架"),
            _item("20:00-22:00", "数学", "导入最新题库备份 kaoyan-tiku-backup-2026-11-26.json，检查D1状态"),
            _item("22:00-23:00", "生活", "闭馆回家 + 垫餐洗漱，准备好明日早5:40作息"),
            _item("23:00-00:00", "数学", "预热《邂逅遗憾》高数Ch3积分非绿错题（轻装推进）"),
            _item("00:00-00:40", "复盘", "看一眼851核心公式(15m) + 闭目冥想(25m)，00:40准时入睡"),
        ]

    is_odd = (idx % 2 == 1)
    is_mock_math_am = idx in (4, 8, 11)
    is_sprint_mock_math = idx >= 13

    if is_sprint_mock_math:
        am_math_title = f"🔥考场3h：{_MATH_ZT_DAY[idx].replace('模考错题重算与选填热身', '3h全真模考+订正(张四/李四/超越)')}"
    elif is_mock_math_am:
        am_math_title = f"🔥考场3h：{_MATH_ZT_DAY[idx]} + {_MATH_XHY_DAY[idx]}"
    else:
        am_math_title = f"🔥考场3h：{_MATH_XHY_DAY[idx]}"

    pol_am = "核心考点 / 肖八分析题背诵 (20m)" if idx <= 8 else "肖八大题核心语料与时政背诵 (20m)"
    pol_pm = (
        f"《27肖秀荣八套卷》第{idx}套选择题(33题) + 听讲解"
        if idx <= 8
        else "政治50题刷题与错题复盘（腿姐/徐涛/肖八错题）"
    )
    en_mid = (
        "【单日·小三门】1篇完形填空精做 + 查单词吃透 (60m)"
        if is_odd
        else "【双日·小三门】七选五/新题型精做 + 逻辑复盘 (60m)"
    )
    en_read = (
        "🔥【单日·阅读】严格卡70m连做4篇阅读（练考场耐力）"
        if is_odd
        else "🔥【双日·阅读】精复盘昨日4篇阅读错题 + 长难句精读 (70m)"
    )
    night_math = (
        "终极验收：《邂逅遗憾》&《历年真题》残余黄红题清零"
        if idx == 14
        else "居家《邂逅遗憾》高效率刷题标绿 (60m)"
    )

    return [
        _item("05:50-06:15", "英语", "大小作文模板与功能句早背 (25m)"),
        _item("06:15-06:35", "政治", pol_am),
        _item("06:35-07:30", "数学", f"早间清零：{_MATH_ZT_DAY[idx]}"),
        _item("08:15-08:30", "英语", "入座图书馆背核心高频词汇/熟词生义 (15m)"),
        _item("08:30-11:30", "数学", am_math_title),
        _item("11:30-12:30", "英语", en_mid),
        _item("13:30-14:20", "午休", "💤 黄金午睡（严格闹钟50m，不睡沉）"),
        _item("15:00-18:00", "851专业课", f"🔥考场3h：{_MAJOR_851_DAY[idx]}"),
        _item("19:00-20:00", "政治", pol_pm),
        _item("20:00-20:50", "数学", f"晚间推进：{_MATH_XHY_DAY[idx]}"),
        _item("20:50-22:00", "英语", en_read),
        _item("23:00-00:00", "数学", night_math),
        _item("00:00-00:40", "复盘", "851核心公式(15m) + 闭目冥想回放今日知识点(25m) → 00:40睡"),
    ]


def generate_all_camp14_days() -> Dict[str, List[Dict]]:
    res: Dict[str, List[Dict]] = {}
    for offset in range(0, 15):
        d = PRE_SPRINT_DAY + timedelta(days=offset)
        d_str = d.isoformat()
        items = build_camp14_day_items(d_str)
        if items is not None:
            res[d_str] = items
    return res
