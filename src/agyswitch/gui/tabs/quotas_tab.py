from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from agyswitch.gui.icons import get_icon
from agyswitch.gui.style import (
    COLOR_ACCENT,
    COLOR_CLAUDE_GPT,
    COLOR_GEMINI,
    COLOR_TEXT_MAIN,
    COLOR_TEXT_MUTED,
    get_progress_bar_qss,
)
from agyswitch.vault import get_active_profile


class QuotaProfileCard(QFrame):
    switched = pyqtSignal(str)

    def __init__(self, quota_data: dict, is_active: bool, parent=None):
        super().__init__(parent)
        self.quota_data = quota_data
        self.is_active = is_active
        self.setObjectName("card")
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        # Header: Name, Email, Tier, Status
        top_layout = QHBoxLayout()
        top_layout.setSpacing(8)

        name_lbl = QLabel(self.quota_data.get("profile", "Unknown"))
        name_lbl.setStyleSheet("font-size: 15px; font-weight: bold;")
        top_layout.addWidget(name_lbl)

        tier_lbl = QLabel(self.quota_data.get("tier", "STANDARD"))
        tier_lbl.setProperty("class", "badgeTier")
        top_layout.addWidget(tier_lbl)

        if self.is_active:
            active_lbl = QLabel("ACTIVE")
            active_lbl.setProperty("class", "badgeActive")
            top_layout.addWidget(active_lbl)

        top_layout.addStretch()

        if not self.is_active:
            switch_btn = QPushButton("Switch to this")
            switch_btn.setObjectName("primaryBtn")
            switch_btn.clicked.connect(lambda: self.switched.emit(self.quota_data["profile"]))
            top_layout.addWidget(switch_btn)

        layout.addLayout(top_layout)

        email_lbl = QLabel(self.quota_data.get("email", ""))
        email_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px;")
        layout.addWidget(email_lbl)

        if self.quota_data.get("error"):
            err_lbl = QLabel(f"Error checking quota: {self.quota_data['error']}")
            err_lbl.setStyleSheet("color: #EF4444; font-size: 12px;")
            layout.addWidget(err_lbl)
            return

        models = self.quota_data.get("models", [])
        gemini_models = [m for m in models if m.get("is_gemini")]
        claude_gpt_models = [m for m in models if not m.get("is_gemini")]

        gauges_grid = QGridLayout()
        gauges_grid.setSpacing(10)

        # Gemini Gauge
        if gemini_models:
            g_pct = min(m["percentage"] for m in gemini_models)
            g_reset = gemini_models[0].get("reset_str", "-")
            g_weekly = gemini_models[0].get("weekly_reset_str", "-")

            g_title = QLabel("GEMINI MODELS")
            g_title.setStyleSheet(f"color: {COLOR_GEMINI}; font-weight: bold; font-size: 11px;")
            gauges_grid.addWidget(g_title, 0, 0)

            g_bar = QProgressBar()
            g_bar.setRange(0, 100)
            g_bar.setValue(int(g_pct))
            g_bar.setFormat(f"{g_pct:.1f}% Available")
            g_bar.setStyleSheet(get_progress_bar_qss(g_pct))
            gauges_grid.addWidget(g_bar, 0, 1)

            g_meta = QLabel(f"Reset in: {g_reset} | Weekly: {g_weekly}")
            g_meta.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px;")
            gauges_grid.addWidget(g_meta, 0, 2)

        # Claude & GPT Gauge
        if claude_gpt_models:
            c_pct = min(m["percentage"] for m in claude_gpt_models)
            c_reset = claude_gpt_models[0].get("reset_str", "-")
            c_weekly = claude_gpt_models[0].get("weekly_reset_str", "-")

            c_title = QLabel("CLAUDE & GPT MODELS")
            c_title.setStyleSheet(f"color: {COLOR_CLAUDE_GPT}; font-weight: bold; font-size: 11px;")
            gauges_grid.addWidget(c_title, 1, 0)

            c_bar = QProgressBar()
            c_bar.setRange(0, 100)
            c_bar.setValue(int(c_pct))
            c_bar.setFormat(f"{c_pct:.1f}% Available")
            c_bar.setStyleSheet(get_progress_bar_qss(c_pct))
            gauges_grid.addWidget(c_bar, 1, 1)

            c_meta = QLabel(f"Reset in: {c_reset} | Weekly: {c_weekly}")
            c_meta.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px;")
            gauges_grid.addWidget(c_meta, 1, 2)

        layout.addLayout(gauges_grid)


class QuotasTab(QWidget):
    request_refresh = pyqtSignal()
    profile_switched = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.quotas_data: list[dict] = []
        self._is_polling_paused = False
        self._poll_seconds_left = 120
        self._poll_interval = 120

        self._setup_ui()
        self._setup_poll_timer()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 14, 14, 14)
        main_layout.setSpacing(12)

        # ---------------- Top Control Bar ----------------
        control_bar = QFrame()
        control_bar.setObjectName("cardSubtle")
        control_layout = QHBoxLayout(control_bar)
        control_layout.setContentsMargins(10, 8, 10, 8)
        control_layout.setSpacing(12)

        # View Mode Toggle
        view_lbl = QLabel("View Mode:")
        view_lbl.setObjectName("mutedLabel")
        control_layout.addWidget(view_lbl)

        self.btn_view_summary = QPushButton("Summary Cards")
        self.btn_view_summary.setCheckable(True)
        self.btn_view_summary.setChecked(True)
        self.btn_view_summary.clicked.connect(lambda: self._set_view_mode(0))
        control_layout.addWidget(self.btn_view_summary)

        self.btn_view_detail = QPushButton("Detailed Table")
        self.btn_view_detail.setCheckable(True)
        self.btn_view_detail.clicked.connect(lambda: self._set_view_mode(1))
        control_layout.addWidget(self.btn_view_detail)

        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.btn_view_summary)
        self.mode_group.addButton(self.btn_view_detail)

        control_layout.addStretch()

        # Polling status and manual refresh
        self.poll_label = QLabel("Next auto-check in: 120s")
        self.poll_label.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px;")
        control_layout.addWidget(self.poll_label)

        self.btn_pause_poll = QPushButton("Pause")
        self.btn_pause_poll.setFixedWidth(64)
        self.btn_pause_poll.clicked.connect(self._toggle_polling)
        control_layout.addWidget(self.btn_pause_poll)

        self.btn_refresh = QPushButton("Refresh Now (F5)")
        self.btn_refresh.setIcon(get_icon("refresh", COLOR_TEXT_MAIN, 14))
        self.btn_refresh.clicked.connect(self._on_refresh_clicked)
        control_layout.addWidget(self.btn_refresh)

        main_layout.addWidget(control_bar)

        # ---------------- Auto-Best Banner ----------------
        self.best_banner = QFrame()
        self.best_banner.setObjectName("card")
        self.best_banner.setStyleSheet(f"""
            QFrame#card {{
                background-color: #11271D;
                border: 1px solid {COLOR_ACCENT};
                border-radius: 6px;
            }}
        """)
        best_layout = QHBoxLayout(self.best_banner)
        best_layout.setContentsMargins(12, 10, 12, 10)

        best_icon = QLabel()
        best_icon.setPixmap(get_icon("zap", COLOR_ACCENT, 18).pixmap(18, 18))
        best_layout.addWidget(best_icon)

        self.best_text_label = QLabel("Evaluating optimal profile for tasks...")
        self.best_text_label.setStyleSheet(f"color: {COLOR_TEXT_MAIN}; font-weight: bold; font-size: 12px;")
        best_layout.addWidget(self.best_text_label, 1)

        self.btn_best_switch = QPushButton("Switch to Best")
        self.btn_best_switch.setObjectName("primaryBtn")
        self.btn_best_switch.clicked.connect(self._switch_to_best)
        self.btn_best_switch.hide()
        best_layout.addWidget(self.btn_best_switch)

        main_layout.addWidget(self.best_banner)

        # ---------------- Stacked View ----------------
        self.stacked_widget = QStackedWidget()

        # Page 0: Summary Cards
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("background: transparent; border: none;")

        self.cards_container = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_container)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(10)
        self.cards_layout.addStretch()

        scroll_area.setWidget(self.cards_container)
        self.stacked_widget.addWidget(scroll_area)

        # Page 1: Detailed Table
        detail_widget = QWidget()
        detail_layout = QVBoxLayout(detail_widget)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        detail_layout.setSpacing(8)

        # Model Search Filter
        filter_layout = QHBoxLayout()
        filter_icon = QLabel()
        filter_icon.setPixmap(get_icon("search", COLOR_TEXT_MUTED, 14).pixmap(14, 14))
        filter_layout.addWidget(filter_icon)

        self.table_search_input = QLineEdit()
        self.table_search_input.setPlaceholderText("Filter by model name...")
        self.table_search_input.textChanged.connect(self._render_detailed_table)
        filter_layout.addWidget(self.table_search_input)
        detail_layout.addLayout(filter_layout)

        self.detail_table = QTableWidget()
        self.detail_table.setColumnCount(6)
        self.detail_table.setHorizontalHeaderLabels([
            "Category", "Model Name", "Profile", "Quota Available", "5h Reset In", "Weekly Reset"
        ])
        self.detail_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.detail_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.detail_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.detail_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.detail_table.setColumnWidth(3, 160)
        self.detail_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.detail_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.detail_table.verticalHeader().setVisible(False)
        self.detail_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.detail_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        detail_layout.addWidget(self.detail_table)

        self.stacked_widget.addWidget(detail_widget)
        main_layout.addWidget(self.stacked_widget, 1)

    def _setup_poll_timer(self):
        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(1000)
        self.poll_timer.timeout.connect(self._on_poll_tick)
        self.poll_timer.start()

    def set_poll_interval(self, seconds: int):
        self._poll_interval = seconds
        self._poll_seconds_left = seconds

    def _on_poll_tick(self):
        if self._is_polling_paused:
            return
        self._poll_seconds_left -= 1
        if self._poll_seconds_left <= 0:
            self._poll_seconds_left = self._poll_interval
            self.request_refresh.emit()
        self.poll_label.setText(f"Next auto-check in: {self._poll_seconds_left}s")

    def _toggle_polling(self):
        self._is_polling_paused = not self._is_polling_paused
        if self._is_polling_paused:
            self.btn_pause_poll.setText("Resume")
            self.poll_label.setText("Auto-check paused")
        else:
            self.btn_pause_poll.setText("Pause")
            self._poll_seconds_left = self._poll_interval

    def _on_refresh_clicked(self):
        self._poll_seconds_left = self._poll_interval
        self.request_refresh.emit()

    def _set_view_mode(self, index: int):
        self.stacked_widget.setCurrentIndex(index)
        self.btn_view_summary.setChecked(index == 0)
        self.btn_view_detail.setChecked(index == 1)

    def update_quotas(self, quotas_data: list[dict]):
        self.quotas_data = quotas_data
        self._update_best_banner()
        self._render_summary_cards()
        self._render_detailed_table()

    def _update_best_banner(self):
        active_name = get_active_profile()
        valid = [
            q for q in self.quotas_data
            if not q.get("is_exhausted") and q.get("min_gemini_quota", 0) > 0
        ]
        if not valid:
            self.best_text_label.setText("Notice: All accounts are currently exhausted or unavailable.")
            self.btn_best_switch.hide()
            return

        valid.sort(key=lambda x: (x["min_gemini_quota"], x["avg_gemini_quota"]), reverse=True)
        best = valid[0]
        best_name = best["profile"]
        best_pct = best["min_gemini_quota"]

        if best_name == active_name:
            self.best_text_label.setText(
                f"Auto-Best Engine: Active profile '{best_name}' currently holds the highest available quota ({best_pct:.0f}%)."
            )
            self.btn_best_switch.hide()
        else:
            self.best_text_label.setText(
                f"Auto-Best Recommendation: Profile '{best_name}' has {best_pct:.0f}% available quota."
            )
            self.btn_best_switch.setText(f"Switch to {best_name}")
            self.btn_best_switch.show()
            self._recommended_best = best_name

    def _switch_to_best(self):
        if hasattr(self, "_recommended_best") and self._recommended_best:
            self.profile_switched.emit(self._recommended_best)

    def _render_summary_cards(self):
        # Clear existing cards
        while self.cards_layout.count() > 1:
            item = self.cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        active_name = get_active_profile()
        if not self.quotas_data:
            lbl = QLabel("No quota data available. Click 'Refresh Now (F5)' to check.")
            lbl.setObjectName("mutedLabel")
            self.cards_layout.insertWidget(0, lbl)
            return

        for q in self.quotas_data:
            is_active = (q.get("profile") == active_name)
            card = QuotaProfileCard(q, is_active)
            card.switched.connect(self.profile_switched.emit)
            self.cards_layout.insertWidget(self.cards_layout.count() - 1, card)

    def _render_detailed_table(self):
        query = self.table_search_input.text().strip().lower()
        rows: list[dict] = []

        for p in self.quotas_data:
            p_name = p.get("profile", "")
            for m in p.get("models", []):
                m_name = m.get("name", "")
                if query and query not in m_name.lower() and query not in p_name.lower():
                    continue
                rows.append({
                    "category": "GEMINI" if m.get("is_gemini") else "CLAUDE / GPT",
                    "model": m_name,
                    "profile": p_name,
                    "pct": m.get("percentage", 0.0),
                    "reset": m.get("reset_str", "-"),
                    "weekly": m.get("weekly_reset_str", "-"),
                })

        self.detail_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            cat_item = QTableWidgetItem(r["category"])
            cat_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if r["category"] == "GEMINI":
                cat_item.setForeground(Qt.GlobalColor.cyan)
            else:
                cat_item.setForeground(Qt.GlobalColor.magenta)

            model_item = QTableWidgetItem(r["model"])
            prof_item = QTableWidgetItem(r["profile"])
            prof_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            pct_bar = QProgressBar()
            pct_bar.setRange(0, 100)
            pct_bar.setValue(int(r["pct"]))
            pct_bar.setFormat(f"{r['pct']:.1f}%")
            pct_bar.setStyleSheet(get_progress_bar_qss(r["pct"]))

            reset_item = QTableWidgetItem(r["reset"])
            reset_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            weekly_item = QTableWidgetItem(r["weekly"])
            weekly_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.detail_table.setItem(i, 0, cat_item)
            self.detail_table.setItem(i, 1, model_item)
            self.detail_table.setItem(i, 2, prof_item)
            self.detail_table.setCellWidget(i, 3, pct_bar)
            self.detail_table.setItem(i, 4, reset_item)
            self.detail_table.setItem(i, 5, weekly_item)
