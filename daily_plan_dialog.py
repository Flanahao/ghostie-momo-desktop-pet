from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from typing import Optional

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from camp14_plan import WEEKDAYS_CN, get_sprint_day_badge
from state_store import (
    DEFAULT_CATEGORIES,
    DailyPlanStore,
    PetProfileStore,
    is_time_in_range,
    parse_time_range_minutes,
    today_str,
)

CATEGORY_COLORS = {
    "数学": ("#fef2f2", "#dc2626"),
    "851专业课": ("#eff6ff", "#2563eb"),
    "专业课": ("#eff6ff", "#2563eb"),
    "英语": ("#ecfdf5", "#059669"),
    "政治": ("#fffbeb", "#d97706"),
    "复盘": ("#f3e8ff", "#7c3aed"),
    "午休": ("#eef6ff", "#4b79a1"),
    "学习": ("#eef2ff", "#4f46e5"),
    "工作": ("#f3e8ff", "#7c3aed"),
    "生活": ("#fdf2f8", "#db2777"),
}


class EditTaskDialog(QDialog):
    def __init__(self, time_range: str, category: str, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("编辑计划项")
        self.setFixedWidth(360)
        layout = QVBoxLayout(self)

        row1 = QHBoxLayout()
        self.time_edit = QLineEdit(time_range)
        self.time_edit.setPlaceholderText("时间段如 08:30-11:30（可选）")
        self.cat_combo = QComboBox()
        self.cat_combo.addItems(DEFAULT_CATEGORIES)
        if category and category not in DEFAULT_CATEGORIES:
            self.cat_combo.addItem(category)
        if category:
            self.cat_combo.setCurrentText(category)
        row1.addWidget(self.time_edit, 2)
        row1.addWidget(self.cat_combo, 1)
        layout.addLayout(row1)

        self.title_edit = QLineEdit(title)
        self.title_edit.setPlaceholderText("任务内容")
        layout.addWidget(self.title_edit)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


class BatchImportDialog(QDialog):
    def __init__(self, date_str: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"批量导入计划 ({date_str})")
        self.resize(440, 340)
        layout = QVBoxLayout(self)

        tip = QLabel(
            "每行一条计划，支持以下常见格式自动识别：\n"
            "• 08:30-11:30 [数学] 2023真题整卷练习\n"
            "• 14:00-17:00 专业课：电路专题与错题复盘\n"
            "• - [ ] 背诵英语作文模板 30 分钟"
        )
        tip.setStyleSheet("color: #555; font-size: 12px;")
        layout.addWidget(tip)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText("在这里粘贴你的每日计划文本...")
        layout.addWidget(self.text_edit)

        self.replace_chk = QCheckBox("导入前清空当天已有任务")
        layout.addWidget(self.replace_chk)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


class DailyPlanWindow(QWidget):
    """Floating rounded card board showing daily schedule & quick pet actions."""

    taskCompleted = Signal(str)
    requestPetAction = Signal(str)

    def __init__(
        self,
        plan_store: DailyPlanStore,
        profile_store: PetProfileStore,
        assets_dir: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.plan_store = plan_store
        self.profile_store = profile_store
        self.assets_dir = assets_dir
        self.current_date = today_str()
        self._drag_offset: Optional[QPoint] = None

        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(460, 580)

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)

        self.card = QFrame()
        self.card.setObjectName("MainCard")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(35, 30, 50, 75))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

        self.setStyleSheet(
            """
            QFrame#MainCard {
                background-color: #fdf8f4;
                border: 1.5px solid #eadad6;
                border-radius: 18px;
            }
            QLabel {
                color: #5c4d51;
                font-family: "Microsoft YaHei UI";
            }
            QPushButton {
                font-family: "Microsoft YaHei UI";
                border-radius: 8px;
                padding: 4px 9px;
            }
            QLineEdit, QComboBox {
                border: 1.2px solid #e3d2cf;
                border-radius: 8px;
                padding: 5px 8px;
                background: #ffffff;
                color: #5c4d51;
                font-family: "Microsoft YaHei UI";
                font-size: 12px;
            }
            QLineEdit:focus, QComboBox:focus {
                border: 1.5px solid #9cb0c9;
            }
            """
        )

        root = QVBoxLayout(self.card)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # 1. Header bar (draggable)
        self.header_widget = QWidget()
        header = QHBoxLayout(self.header_widget)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)

        self.avatar_lbl = QLabel()
        self.avatar_lbl.setFixedSize(44, 44)
        avatar_path = os.path.join(self.assets_dir, "avatar_circle.png")
        if os.path.exists(avatar_path):
            pix = QPixmap(avatar_path).scaled(
                44, 44, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            self.avatar_lbl.setPixmap(pix)
        header.addWidget(self.avatar_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_lbl = QLabel("👻 Ghostie Momo · 每日计划看板")
        title_lbl.setFont(QFont("Microsoft YaHei UI", 12, QFont.Bold))
        self.status_badge = QLabel("❤️ 好感 Lv.1 · 🍙 85%")
        self.status_badge.setStyleSheet("color: #8a777c; font-size: 11px;")
        title_col.addWidget(title_lbl)
        title_col.addWidget(self.status_badge)
        header.addLayout(title_col, 1)

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(28, 28)
        close_btn.setStyleSheet(
            "QPushButton { background: #f3edf5; color: #6e5f74; border: none; font-weight: bold; }"
            "QPushButton:hover { background: #ffe4ec; color: #d94872; }"
        )
        close_btn.clicked.connect(self.hide)
        header.addWidget(close_btn)
        root.addWidget(self.header_widget)

        # 2. Date Navigation Row
        nav_row = QHBoxLayout()
        nav_row.setSpacing(6)
        btn_style = (
            "QPushButton { background: #f4eff6; color: #4e4457; border: none; font-size: 12px; }"
            "QPushButton:hover { background: #eadff0; }"
        )
        prev_btn = QPushButton("◀ 前一天")
        prev_btn.setStyleSheet(btn_style)
        prev_btn.clicked.connect(lambda: self._shift_day(-1))

        self.date_lbl = QLabel()
        self.date_lbl.setAlignment(Qt.AlignCenter)
        self.date_lbl.setStyleSheet("font-weight: bold; font-size: 13px; color: #3a3142;")

        next_btn = QPushButton("后一天 ▶")
        next_btn.setStyleSheet(btn_style)
        next_btn.clicked.connect(lambda: self._shift_day(1))

        today_btn = QPushButton("今天")
        today_btn.setStyleSheet(
            "QPushButton { background: #ffe8ef; color: #d14d75; border: none; font-weight: bold; font-size: 12px; }"
            "QPushButton:hover { background: #ffd7e4; }"
        )
        today_btn.clicked.connect(self._go_today)

        nav_row.addWidget(prev_btn)
        nav_row.addWidget(self.date_lbl, 1)
        nav_row.addWidget(today_btn)
        nav_row.addWidget(next_btn)
        root.addLayout(nav_row)

        self.sprint_badge = QLabel()
        self.sprint_badge.setAlignment(Qt.AlignCenter)
        self.sprint_badge.setStyleSheet(
            "background: #fdf0f1; color: #b5586c; border-radius: 8px; padding: 3px 8px; font-size: 11px; font-weight: bold;"
        )
        root.addWidget(self.sprint_badge)

        # 3. Progress Bar & Current Time Slot Banner
        prog_box = QFrame()
        prog_box.setObjectName("ProgBox")
        prog_box.setStyleSheet(
            "QFrame#ProgBox { background: #f8f4fa; border-radius: 12px; border: 1px solid #ece3f0; }"
        )
        prog_layout = QVBoxLayout(prog_box)
        prog_layout.setContentsMargins(10, 8, 10, 8)
        prog_layout.setSpacing(5)

        self.progress_lbl = QLabel("今日进度：0 / 0")
        self.progress_lbl.setStyleSheet(
            "font-size: 12px; font-weight: bold; color: #564a60; border: none; background: transparent;"
        )
        prog_layout.addWidget(self.progress_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setStyleSheet(
            "QProgressBar { background: #e8dfec; border-radius: 4px; border: none; }"
            "QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #f48fb1, stop:1 #9c89e8); border-radius: 4px; }"
        )
        prog_layout.addWidget(self.progress_bar)

        self.active_banner = QLabel()
        self.active_banner.setWordWrap(True)
        self.active_banner.setStyleSheet(
            "background: #fff3e0; color: #b45309; border: none; border-radius: 8px; padding: 4px 8px; font-size: 11px; font-weight: bold;"
        )
        prog_layout.addWidget(self.active_banner)
        root.addWidget(prog_box)

        # 4. Task Scroll Area
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.list_container = QWidget()
        self.list_container.setStyleSheet("background: transparent;")
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 2, 4, 2)
        self.list_layout.setSpacing(6)
        self.scroll.setWidget(self.list_container)
        root.addWidget(self.scroll, 1)

        # 5. Quick Add Bar
        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        self.time_input = QLineEdit()
        self.time_input.setFixedWidth(96)
        self.time_input.setPlaceholderText("08:30-10:00")

        self.cat_input = QComboBox()
        self.cat_input.setFixedWidth(74)
        self.cat_input.addItems(DEFAULT_CATEGORIES)

        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("输入新计划，回车快速添加...")
        self.title_input.returnPressed.connect(self._on_add_clicked)

        add_btn = QPushButton("＋ 添加")
        add_btn.setStyleSheet(
            "QPushButton { background: #7f6be6; color: #ffffff; border: none; font-weight: bold; padding: 6px 11px; }"
            "QPushButton:hover { background: #6b56d9; }"
        )
        add_btn.clicked.connect(self._on_add_clicked)

        add_row.addWidget(self.time_input)
        add_row.addWidget(self.cat_input)
        add_row.addWidget(self.title_input, 1)
        add_row.addWidget(add_btn)
        root.addLayout(add_row)

        # 6. Plan Tools Row
        tools_row = QHBoxLayout()
        tools_row.setSpacing(6)
        tool_btn_css = (
            "QPushButton { background: #f4eff6; color: #564a60; border: none; font-size: 11px; padding: 5px 8px; }"
            "QPushButton:hover { background: #e8ddf0; }"
        )
        import_btn = QPushButton("📥 批量导入")
        import_btn.setStyleSheet(tool_btn_css)
        import_btn.clicked.connect(self._on_batch_import)

        tpl_save_btn = QPushButton("📌 存为每日模板")
        tpl_save_btn.setStyleSheet(tool_btn_css)
        tpl_save_btn.clicked.connect(self._on_save_template)

        tpl_apply_btn = QPushButton("🔄 顺延昨日未完")
        tpl_apply_btn.setStyleSheet(tool_btn_css)
        tpl_apply_btn.clicked.connect(self._on_copy_yesterday)

        tiku_btn = QPushButton("🎯 打开题库指挥舱")
        tiku_btn.setStyleSheet(
            "QPushButton { background: #eff6ff; color: #2563eb; border: none; font-size: 11px; padding: 5px 8px; font-weight: bold; }"
            "QPushButton:hover { background: #dbeafe; }"
        )
        tiku_btn.clicked.connect(self._on_open_tiku)

        restore_btn = QPushButton("🔄 恢复冲刺排期")
        restore_btn.setStyleSheet(tool_btn_css)
        restore_btn.clicked.connect(self._on_reset_camp14)

        tools_row.addWidget(import_btn)
        tools_row.addWidget(tpl_save_btn)
        tools_row.addWidget(tpl_apply_btn)
        tools_row.addWidget(tiku_btn)
        tools_row.addWidget(restore_btn)
        root.addLayout(tools_row)

        # 7. Pet Quick Interaction Row
        pet_row = QHBoxLayout()
        pet_row.setSpacing(6)
        pet_btn_css = (
            "QPushButton { background: #fdf0f1; color: #b5586c; border: 1px solid #f2cfd5; font-size: 11px; padding: 5px 6px; font-weight: bold; }"
            "QPushButton:hover { background: #fae1e5; }"
        )
        for label, act in [
            ("👋 摸摸头", "pat"),
            ("☕ 暖心投喂", "feed"),
            ("🫣 逗她害羞", "shy"),
            ("📖 陪学番茄钟", "pomodoro"),
            ("🎀 换装", "hat"),
        ]:
            b = QPushButton(label)
            b.setStyleSheet(pet_btn_css)
            b.clicked.connect(lambda _chk=False, a=act: self.requestPetAction.emit(a))
            if act == "pomodoro":
                self.pomo_btn = b
            pet_row.addWidget(b, 1)
        root.addLayout(pet_row)

    # Dragging the borderless card by its header
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and event.position().y() <= 72:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def _shift_day(self, delta: int) -> None:
        d = date.fromisoformat(self.current_date) + timedelta(days=delta)
        self.current_date = d.isoformat()
        self.refresh()

    def _go_today(self) -> None:
        self.current_date = today_str()
        self.refresh()

    def refresh(self) -> None:
        # Update pet stats badge & focus button label
        lvl, title = self.profile_store.affection_level()
        hunger = int(round(self.profile_store.hunger))
        mins = int(self.profile_store.data.get("study_minutes", 0))
        self.status_badge.setText(f"❤️ 好感 Lv.{lvl} ({title}) · 🍙 {hunger}% · ⏱ {mins}m")
        if hasattr(self, "pomo_btn"):
            f_state = self.profile_store.data.get("v21_focus") or {}
            f_status = f_state.get("status", "idle") if isinstance(f_state, dict) else "idle"
            if f_status == "running":
                self.pomo_btn.setText("⏸ 暂停专注")
            elif f_status == "paused":
                self.pomo_btn.setText("▶️ 恢复专注")
            else:
                self.pomo_btn.setText("📖 陪学番茄钟")

        # Update date label
        d = date.fromisoformat(self.current_date)
        wd = WEEKDAYS_CN[d.weekday()]
        is_today = self.current_date == today_str()
        suffix = " · 当前学习日" if is_today else ""
        self.date_lbl.setText(f"{self.current_date} ({wd}){suffix}")

        badge_text = get_sprint_day_badge(self.current_date)
        if badge_text:
            self.sprint_badge.setText(badge_text)
            self.sprint_badge.show()
        else:
            self.sprint_badge.hide()

        items = self.plan_store.get_day_items(self.current_date)
        done_cnt = sum(1 for x in items if x.get("done"))
        total_cnt = len(items)
        pct = int(round(done_cnt * 100 / total_cnt)) if total_cnt else 0
        self.progress_lbl.setText(f"完成进度：{done_cnt} / {total_cnt} 项 ({pct}%)")
        self.progress_bar.setValue(pct)

        now = datetime.now()
        now_min = now.hour * 60 + now.minute
        active_item = self.plan_store.get_current_active_item(now) if is_today else None
        if active_item:
            tr = active_item.get("time_range", "")
            self.active_banner.setText(f"🔥 当前时段 [{tr}]：{active_item.get('title', '')}")
            self.active_banner.show()
        else:
            self.active_banner.hide()

        # Rebuild task rows
        while self.list_layout.count():
            child = self.list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if not items:
            empty = QLabel("这一天还没有计划哦～\n在下方输入添加，或点击「批量导入」粘贴日程 ✨")
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet("color: #9b8da2; padding: 36px 10px; font-size: 12px;")
            self.list_layout.addWidget(empty)
        else:
            for item in items:
                is_now = False
                if is_today:
                    tr_parsed = parse_time_range_minutes(item.get("time_range", ""))
                    if tr_parsed and is_time_in_range(now_min, tr_parsed[0], tr_parsed[1]):
                        is_now = True
                row_widget = self._create_task_row(item, highlight=is_now)
                self.list_layout.addWidget(row_widget)

        self.list_layout.addStretch(1)

    def _create_task_row(self, item: dict, highlight: bool = False) -> QFrame:
        done = bool(item.get("done"))
        row = QFrame()
        bg = "#fff9ed" if (highlight and not done) else ("#f6f4f8" if done else "#ffffff")
        border = "#f6b756" if (highlight and not done) else "#eae2ee"
        row.setStyleSheet(
            f"QFrame {{ background: {bg}; border: 1.2px solid {border}; border-radius: 10px; }}"
        )

        lay = QHBoxLayout(row)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(6)

        chk = QCheckBox()
        chk.setChecked(done)
        chk.setStyleSheet("QCheckBox { border: none; background: transparent; }")
        chk.toggled.connect(
            lambda _checked, iid=item["id"], title=item["title"]: self._on_toggle(iid, title)
        )
        lay.addWidget(chk)

        tr = item.get("time_range", "").strip()
        if tr:
            tr_lbl = QLabel(tr)
            tr_lbl.setStyleSheet(
                "background: #f1edf7; color: #5b4d70; border: none; border-radius: 6px;"
                "padding: 2px 5px; font-size: 10px; font-weight: bold;"
            )
            lay.addWidget(tr_lbl)

        cat = item.get("category", "学习").strip()
        c_bg, c_fg = CATEGORY_COLORS.get(cat, ("#f1f5f9", "#475569"))
        cat_lbl = QLabel(cat)
        cat_lbl.setStyleSheet(
            f"background: {c_bg}; color: {c_fg}; border: none; border-radius: 6px;"
            "padding: 2px 6px; font-size: 10px; font-weight: bold;"
        )
        lay.addWidget(cat_lbl)

        title_lbl = QLabel(item.get("title", ""))
        title_lbl.setWordWrap(True)
        if done:
            title_lbl.setStyleSheet(
                "color: #9e95a6; text-decoration: line-through; border: none; font-size: 12px;"
            )
        else:
            title_lbl.setStyleSheet("color: #2f2936; border: none; font-size: 12px;")
        lay.addWidget(title_lbl, 1)

        edit_btn = QPushButton("✎")
        edit_btn.setFixedSize(24, 24)
        edit_btn.setStyleSheet(
            "QPushButton { background: transparent; color: #8c7f96; border: none; padding: 0; }"
            "QPushButton:hover { background: #efe9f4; color: #4b3d57; }"
        )
        edit_btn.clicked.connect(lambda _c=False, it=item: self._on_edit_item(it))

        del_btn = QPushButton("🗑")
        del_btn.setFixedSize(24, 24)
        del_btn.setStyleSheet(
            "QPushButton { background: transparent; color: #a7929c; border: none; padding: 0; }"
            "QPushButton:hover { background: #ffe4eb; color: #d94872; }"
        )
        del_btn.clicked.connect(lambda _c=False, iid=item["id"]: self._on_delete_item(iid))

        lay.addWidget(edit_btn)
        lay.addWidget(del_btn)
        return row

    def _on_toggle(self, item_id: str, title: str) -> None:
        new_state = self.plan_store.toggle_item(self.current_date, item_id)
        self.refresh()
        if new_state is True:
            self.taskCompleted.emit(title)

    def _on_add_clicked(self) -> None:
        title = self.title_input.text().strip()
        if not title:
            return
        self.plan_store.add_item(
            self.current_date,
            self.time_input.text().strip(),
            self.cat_input.currentText(),
            title,
        )
        self.title_input.clear()
        self.refresh()

    def _on_edit_item(self, item: dict) -> None:
        dlg = EditTaskDialog(
            item.get("time_range", ""),
            item.get("category", "学习"),
            item.get("title", ""),
            self,
        )
        if dlg.exec() == QDialog.Accepted:
            new_title = dlg.title_edit.text().strip()
            if new_title:
                self.plan_store.update_item(
                    self.current_date,
                    item["id"],
                    dlg.time_edit.text().strip(),
                    dlg.cat_combo.currentText(),
                    new_title,
                )
                self.refresh()

    def _on_delete_item(self, item_id: str) -> None:
        self.plan_store.delete_item(self.current_date, item_id)
        self.refresh()

    def _on_batch_import(self) -> None:
        dlg = BatchImportDialog(self.current_date, self)
        if dlg.exec() == QDialog.Accepted:
            count = self.plan_store.import_from_text(
                self.current_date,
                dlg.text_edit.toPlainText(),
                replace=dlg.replace_chk.isChecked(),
            )
            self.refresh()
            QMessageBox.information(self, "导入完成", f"已成功导入 {count} 条计划！")

    def _on_save_template(self) -> None:
        cnt = self.plan_store.save_as_template(self.current_date)
        QMessageBox.information(
            self,
            "模板已保存",
            f"已将当前 {cnt} 条计划存为每日默认模板，切换到新日期时将自动套用 ✨",
        )

    def _on_copy_yesterday(self) -> None:
        added = self.plan_store.copy_unfinished_from_yesterday(self.current_date)
        self.refresh()
        if added:
            QMessageBox.information(self, "顺延成功", f"已从昨天顺延 {added} 条未完成计划！")
        else:
            QMessageBox.information(self, "提示", "昨天没有可顺延的新增未完成计划~")

    def _on_open_tiku(self) -> None:
        study_html = r"D:\考研题库网站\study.html"
        if os.path.exists(study_html):
            os.startfile(study_html)
        else:
            QMessageBox.information(self, "提示", f"未找到题库页面：{study_html}")

    def _on_reset_camp14(self) -> None:
        cnt = self.plan_store.reset_day_to_camp14(self.current_date)
        self.refresh()
        if cnt:
            QMessageBox.information(self, "已恢复", f"已恢复 {self.current_date} 的 14天考研冲刺标准排期（共 {cnt} 项）🔥")
        else:
            QMessageBox.information(self, "提示", "该日期不在 11.26–12.10 冲刺周期内，可自行添加或导入计划~")

    def toggle_near_pet(self, pet_x: int, pet_y: int, pet_w: int, pet_h: int) -> None:
        if self.isVisible():
            self.hide()
            return
        self.refresh()
        avail = (
            self.screen().availableGeometry()
            if self.screen()
            else self.windowHandle().screen().availableGeometry()
            if self.windowHandle() and self.windowHandle().screen()
            else None
        )
        w, h = self.width(), self.height()
        if avail is None:
            from PySide6.QtGui import QGuiApplication
            avail = QGuiApplication.primaryScreen().availableGeometry()

        # Prefer placing beside pet (left or right), fallback above pet
        if pet_x + pet_w + 12 + w <= avail.right():
            x = pet_x + pet_w + 12
        elif pet_x - 12 - w >= avail.left():
            x = pet_x - 12 - w
        else:
            x = max(avail.left() + 8, min(pet_x - w // 4, avail.right() - w - 8))

        y = max(avail.top() + 8, min(pet_y + pet_h - h, avail.bottom() - h - 8))
        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()
