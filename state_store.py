from __future__ import annotations

import json
import os
import re
import uuid
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from camp14_plan import build_camp14_day_items, generate_all_camp14_days, get_study_date

DEFAULT_CATEGORIES = ["数学", "851专业课", "英语", "政治", "复盘", "午休", "学习", "生活"]

HAT_OPTIONS = [
    ("none", "不戴头饰"),
    ("crown", "金色小皇冠"),
    ("bunny", "粉白兔耳发箍"),
    ("grad_cap", "上岸学士帽"),
    ("witch", "星星魔法帽"),
    ("flower", "元气小雏菊"),
]

SNACK_OPTIONS = [
    ("cocoa", "幽灵棉花糖热可可", 22.0, 4),
    ("pudding", "焦糖牛奶布丁", 18.0, 3),
    ("strawberry", "奶油草莓大福", 20.0, 4),
]

TIME_RANGE_RE = re.compile(
    r"^\s*(\d{1,2}[:：]\d{2})\s*[-—–~至到]+\s*(\d{1,2}[:：]\d{2})\s*(.*)$"
)
CHECKBOX_RE = re.compile(r"^\s*(?:[-*•]\s*)?\[([ xX✓√])\]\s*(.+)$")
CATEGORY_BRACKET_RE = re.compile(r"^[\[【]([^\]】]{1,10})[\]】]\s*(.+)$")
CATEGORY_COLON_RE = re.compile(r"^([^\s:：]{1,6})[:：]\s*(.+)$")


def today_str() -> str:
    return get_study_date().isoformat()


def _parse_hhmm(hhmm: str) -> Optional[int]:
    hhmm = hhmm.replace("：", ":").strip()
    parts = hhmm.split(":")
    if len(parts) != 2:
        return None
    try:
        h = int(parts[0])
        m = int(parts[1])
    except ValueError:
        return None
    if not (0 <= h <= 24 and 0 <= m < 60):
        return None
    return (h % 24) * 60 + m


def parse_time_range_minutes(time_range: str) -> Optional[Tuple[int, int]]:
    """Parse 'HH:MM-HH:MM' into (start_min, end_min) in [0, 1440)."""
    if not time_range:
        return None
    cleaned = time_range.replace("：", ":").strip()
    m = re.match(r"^(\d{1,2}:\d{2})\s*[-—–~至到]+\s*(\d{1,2}:\d{2})$", cleaned)
    if not m:
        return None
    s_min = _parse_hhmm(m.group(1))
    e_min = _parse_hhmm(m.group(2))
    if s_min is None or e_min is None:
        return None
    return s_min, e_min


def is_time_in_range(now_min: int, start_min: int, end_min: int) -> bool:
    """Check time membership on the 03:00-02:59 study-day clock."""
    n_off = (now_min - 180) % 1440
    s_off = (start_min - 180) % 1440
    e_off = (end_min - 180) % 1440
    if s_off <= e_off:
        return s_off <= n_off < e_off
    return n_off >= s_off or n_off < e_off


class DailyPlanStore:
    """Manages daily study/work plans with JSON storage, Camp14 sprint sync, and MD export."""

    def __init__(self, data_dir: str) -> None:
        self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)
        self.json_path = os.path.join(self.data_dir, "daily_plans.json")
        self.md_path = os.path.join(self.data_dir, "daily_plans.md")
        self._data: Dict = {"days": {}, "default_template": [], "camp14_injected": False}
        self._load_or_init()

    def _load_or_init(self) -> None:
        if os.path.exists(self.json_path):
            try:
                with open(self.json_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    self._data["days"] = loaded.get("days", {}) or {}
                    self._data["default_template"] = loaded.get("default_template", []) or []
                    self._data["camp14_injected"] = bool(loaded.get("camp14_injected", False))
            except Exception:
                pass

        if not self._data.get("camp14_injected"):
            camp_days = generate_all_camp14_days()
            existing_days = self._data["days"]
            for d_str, items in camp_days.items():
                cur = existing_days.get(d_str)
                is_starter_only = (
                    isinstance(cur, list)
                    and any("上午核心专注任务（点击左侧方框" in x.get("title", "") for x in cur)
                )
                if not cur or is_starter_only:
                    existing_days[d_str] = items
            self._data["camp14_injected"] = True
            self._save()
        else:
            self.export_markdown()

    def _save(self) -> None:
        with open(self.json_path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)
        self.export_markdown()

    def export_markdown(self) -> None:
        lines = ["# 每日计划档案（含 14天考研冲刺作战总方案）", ""]
        days = self._data.get("days", {})
        for d_str in sorted(days.keys()):
            items = days[d_str]
            done_cnt = sum(1 for x in items if x.get("done"))
            lines.append(f"## {d_str}（已完成 {done_cnt}/{len(items)}）")
            if not items:
                lines.append("- （暂无计划）")
            else:
                for item in items:
                    mark = "x" if item.get("done") else " "
                    tr = item.get("time_range", "").strip()
                    cat = item.get("category", "").strip()
                    title = item.get("title", "").strip()
                    prefix = f"{tr} " if tr else ""
                    tag = f"[{cat}] " if cat else ""
                    lines.append(f"- [{mark}] {prefix}{tag}{title}")
            lines.append("")
        with open(self.md_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    def has_template(self) -> bool:
        return bool(self._data.get("default_template"))

    def get_day_items(self, date_str: str) -> List[Dict]:
        days = self._data["days"]
        if date_str not in days:
            camp_items = build_camp14_day_items(date_str)
            if camp_items is not None:
                days[date_str] = camp_items
                self._save()
            elif self._data.get("default_template"):
                days[date_str] = [
                    {
                        "id": uuid.uuid4().hex[:8],
                        "time_range": t.get("time_range", ""),
                        "category": t.get("category", "学习"),
                        "title": t.get("title", ""),
                        "done": False,
                    }
                    for t in self._data["default_template"]
                ]
                self._save()
        return list(days.get(date_str, []))

    def reset_day_to_camp14(self, date_str: str) -> int:
        items = build_camp14_day_items(date_str)
        if items is None:
            return 0
        self._data["days"][date_str] = items
        self._save()
        return len(items)

    def get_progress(self, date_str: str) -> Tuple[int, int]:
        items = self._data["days"].get(date_str, [])
        done = sum(1 for x in items if x.get("done"))
        return done, len(items)

    def add_item(
        self,
        date_str: str,
        time_range: str,
        category: str,
        title: str,
        done: bool = False,
    ) -> Dict:
        title = title.strip()
        if not title:
            raise ValueError("任务内容不能为空")
        item = {
            "id": uuid.uuid4().hex[:8],
            "time_range": time_range.strip(),
            "category": (category or "学习").strip(),
            "title": title,
            "done": bool(done),
        }
        self._data["days"].setdefault(date_str, []).append(item)
        self._save()
        return item

    def update_item(
        self,
        date_str: str,
        item_id: str,
        time_range: str,
        category: str,
        title: str,
    ) -> bool:
        items = self._data["days"].get(date_str, [])
        for item in items:
            if item["id"] == item_id:
                item["time_range"] = time_range.strip()
                item["category"] = (category or "学习").strip()
                item["title"] = title.strip()
                self._save()
                return True
        return False

    def toggle_item(self, date_str: str, item_id: str) -> Optional[bool]:
        items = self._data["days"].get(date_str, [])
        for item in items:
            if item["id"] == item_id:
                item["done"] = not bool(item.get("done"))
                self._save()
                return item["done"]
        return None

    def delete_item(self, date_str: str, item_id: str) -> bool:
        items = self._data["days"].get(date_str, [])
        new_items = [x for x in items if x["id"] != item_id]
        if len(new_items) != len(items):
            self._data["days"][date_str] = new_items
            self._save()
            return True
        return False

    def clear_day(self, date_str: str) -> None:
        self._data["days"][date_str] = []
        self._save()

    def save_as_template(self, date_str: str) -> int:
        items = self._data["days"].get(date_str, [])
        self._data["default_template"] = [
            {
                "time_range": x.get("time_range", ""),
                "category": x.get("category", "学习"),
                "title": x.get("title", ""),
            }
            for x in items
        ]
        self._save()
        return len(self._data["default_template"])

    def apply_template(self, date_str: str) -> int:
        tpl = self._data.get("default_template", [])
        if not tpl:
            return 0
        target = self._data["days"].setdefault(date_str, [])
        for t in tpl:
            target.append(
                {
                    "id": uuid.uuid4().hex[:8],
                    "time_range": t.get("time_range", ""),
                    "category": t.get("category", "学习"),
                    "title": t.get("title", ""),
                    "done": False,
                }
            )
        self._save()
        return len(tpl)

    def copy_unfinished_from_yesterday(self, date_str: str) -> int:
        try:
            d = date.fromisoformat(date_str)
        except ValueError:
            return 0
        prev_str = (d - timedelta(days=1)).isoformat()
        prev_items = self._data["days"].get(prev_str, [])
        unfinished = [x for x in prev_items if not x.get("done")]
        if not unfinished:
            return 0
        target = self._data["days"].setdefault(date_str, [])
        existing_titles = {x.get("title", "") for x in target}
        added = 0
        for x in unfinished:
            if x.get("title", "") in existing_titles:
                continue
            target.append(
                {
                    "id": uuid.uuid4().hex[:8],
                    "time_range": x.get("time_range", ""),
                    "category": x.get("category", "学习"),
                    "title": x.get("title", ""),
                    "done": False,
                }
            )
            added += 1
        if added:
            self._save()
        return added

    def import_from_text(self, date_str: str, text: str, replace: bool = False) -> int:
        """Parse multi-line plan text into structured tasks and add to date_str."""
        parsed: List[Dict] = []
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            done = False
            m_chk = CHECKBOX_RE.match(line)
            if m_chk:
                done = m_chk.group(1).lower() in ("x", "✓", "√")
                line = m_chk.group(2).strip()
            else:
                line = re.sub(r"^\s*(?:[-*•]|\d+[.)、])\s*", "", line).strip()

            if not line:
                continue

            time_range = ""
            m_tr = TIME_RANGE_RE.match(line)
            if m_tr:
                t1 = m_tr.group(1).replace("：", ":")
                t2 = m_tr.group(2).replace("：", ":")
                time_range = f"{t1}-{t2}"
                line = m_tr.group(3).strip()

            category = "学习"
            m_cat = CATEGORY_BRACKET_RE.match(line)
            if m_cat:
                category = m_cat.group(1).strip()
                line = m_cat.group(2).strip()
            else:
                m_col = CATEGORY_COLON_RE.match(line)
                if m_col and len(m_col.group(1)) <= 5:
                    category = m_col.group(1).strip()
                    line = m_col.group(2).strip()

            if line:
                parsed.append(
                    {
                        "id": uuid.uuid4().hex[:8],
                        "time_range": time_range,
                        "category": category,
                        "title": line,
                        "done": done,
                    }
                )

        if replace:
            self._data["days"][date_str] = parsed
        else:
            self._data["days"].setdefault(date_str, []).extend(parsed)
        if parsed or replace:
            self._save()
        return len(parsed)

    def get_current_active_item(self, now: Optional[datetime] = None) -> Optional[Dict]:
        """Return active task matching current time on the 03:00-02:59 study-day clock."""
        if now is None:
            now = datetime.now()
        d_str = get_study_date(now).isoformat()
        items = self.get_day_items(d_str)
        now_min = now.hour * 60 + now.minute

        fallback_done: Optional[Dict] = None
        for item in items:
            tr = parse_time_range_minutes(item.get("time_range", ""))
            if not tr:
                continue
            if is_time_in_range(now_min, tr[0], tr[1]):
                if not item.get("done"):
                    return item
                if fallback_done is None:
                    fallback_done = item
        return fallback_done


class PetProfileStore:
    """Persists pet affection, hunger, wardrobe, and display preferences."""

    def __init__(self, data_dir: str) -> None:
        self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)
        self.json_path = os.path.join(self.data_dir, "pet_profile.json")
        self.data: Dict = {
            "affection": 25,
            "hunger": 85.0,
            "study_minutes": 0,
            "completed_tasks_total": 0,
            "equipped_hat": "none",
            "scale": 1.0,
            "opacity": 1.0,
            "backend_mode": "v2",
            "walk_mode": "interpolated",
            "roam_enabled": True,
            "window_climb_enabled": True,
        }
        self._load()

    def _load(self) -> None:
        if os.path.exists(self.json_path):
            try:
                with open(self.json_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    self.data.update(loaded)
            except Exception:
                pass
        self.save()

    def save(self) -> None:
        with open(self.json_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    @property
    def affection(self) -> int:
        return int(self.data.get("affection", 25))

    @property
    def hunger(self) -> float:
        return float(self.data.get("hunger", 85.0))

    def add_affection(self, delta: int) -> int:
        val = max(0, self.affection + delta)
        self.data["affection"] = val
        self.save()
        return val

    def add_hunger(self, delta: float) -> float:
        val = max(0.0, min(100.0, self.hunger + delta))
        self.data["hunger"] = round(val, 1)
        self.save()
        return val

    def add_study_minutes(self, mins: int) -> int:
        val = int(self.data.get("study_minutes", 0)) + mins
        self.data["study_minutes"] = val
        self.save()
        return val

    def increment_completed_tasks(self) -> int:
        val = int(self.data.get("completed_tasks_total", 0)) + 1
        self.data["completed_tasks_total"] = val
        self.save()
        return val

    def affection_level(self) -> Tuple[int, str]:
        aff = self.affection
        thresholds = [
            (0, "初遇小友"),
            (30, "熟悉伙伴"),
            (80, "贴心同桌"),
            (150, "亲密搭档"),
            (260, "灵魂挚友"),
            (400, "满级守护灵"),
        ]
        lvl = 1
        title = thresholds[0][1]
        for idx, (th, name) in enumerate(thresholds, start=1):
            if aff >= th:
                lvl = idx
                title = name
        return lvl, title
