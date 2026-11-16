from __future__ import annotations

import shutil
import time
from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction, QCloseEvent, QKeySequence
from PyQt6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from agyswitch.gui.icons import get_app_icon, get_icon
from agyswitch.gui.style import (
    COLOR_ACCENT,
    COLOR_BORDER,
    COLOR_TEXT_MAIN,
    COLOR_TEXT_MUTED,
    DARK_THEME_QSS,
)
from agyswitch.gui.tabs.profiles_tab import ProfilesTab
from agyswitch.gui.tabs.quotas_tab import QuotasTab
from agyswitch.gui.tray import SystemTrayManager
from agyswitch.gui.workers import QuotaWorker
from agyswitch.keyring import get_system_token
from agyswitch.runner import switch_profile
from agyswitch.vault import get_active_profile, list_profiles, load_profile


class QuickSwitcherModal(QDialog):
    """Quick Switcher (Ctrl+K) command palette for switching profiles."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Quick Switch Profile")
        self.setMinimumWidth(400)
        self.setModal(True)
        self.selected_profile: str | None = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(14, 14, 14, 14)

        header = QLabel("Quick Profile Switcher (Ctrl+K)")
        header.setObjectName("sectionHeader")
        layout.addWidget(header)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Type to filter profiles, then press Enter...")
        self.search_input.textChanged.connect(self._filter_list)
        layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet(f"""
            QListWidget {{
                background-color: transparent;
                border: 1px solid {COLOR_BORDER};
                border-radius: 4px;
            }}
            QListWidget::item {{
                padding: 8px 10px;
                border-bottom: 1px solid {COLOR_BORDER};
            }}
            QListWidget::item:selected {{
                background-color: #243044;
            }}
        """)
        self.list_widget.itemDoubleClicked.connect(self._on_item_chosen)
        layout.addWidget(self.list_widget, 1)

        btn_box = QDialogButtonBox(
            QDialogButtonBox.ButtonRole.Ok | QDialogButtonBox.ButtonRole.Cancel
        )
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

        self._populate_list()

    def _populate_list(self):
        self.profiles = list_profiles()
        self.active_name = get_active_profile()
        self._filter_list(self.search_input.text())

    def _filter_list(self, query: str = ""):
        self.list_widget.clear()
        query = query.lower().strip()
        matched = [
            p for p in self.profiles
            if not query or query in p.name.lower() or query in p.email.lower()
        ]
        for p in matched:
            is_active = (p.name == self.active_name)
            prefix = "[ACTIVE] " if is_active else "         "
            item = QListWidgetItem(f"{prefix}{p.name}  —  {p.email}")
            item.setData(Qt.ItemDataRole.UserRole, p.name)
            if is_active:
                item.setForeground(Qt.GlobalColor.green)
            self.list_widget.addItem(item)

        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def _on_item_chosen(self, item: QListWidgetItem):
        self.selected_profile = item.data(Qt.ItemDataRole.UserRole)
        self.accept()

    def _on_accept(self):
        current = self.list_widget.currentItem()
        if current:
            self.selected_profile = current.data(Qt.ItemDataRole.UserRole)
            self.accept()
        else:
            self.reject()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("agyswitch — Antigravity Profile & Quota Manager")
        self.setWindowIcon(get_app_icon())
        self.resize(1080, 680)
        self.setMinimumSize(820, 520)

        self.quota_worker: QuotaWorker | None = None
        self._cached_quotas: list[dict] = []
        self._last_sync_time: float | None = None

        self._setup_ui()
        self._setup_shortcuts()
        self._setup_tray()
        self.setStyleSheet(DARK_THEME_QSS)

        # Initial refresh
        self.trigger_quota_refresh()

    def _setup_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ---------------- Top Global Header Bar ----------------
        header_frame = QFrame()
        header_frame.setObjectName("headerBar")
        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(14, 8, 14, 8)
        header_layout.setSpacing(14)

        # App Brand Title
        brand_layout = QHBoxLayout()
        brand_layout.setSpacing(8)

        brand_icon = QLabel()
        brand_icon.setPixmap(get_app_icon().pixmap(24, 24))
        brand_layout.addWidget(brand_icon)

        brand_lbl = QLabel("agyswitch")
        brand_lbl.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {COLOR_TEXT_MAIN};")
        brand_layout.addWidget(brand_lbl)

        version_pill = QLabel("v0.1.0")
        version_pill.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px; padding-top: 3px;")
        brand_layout.addWidget(version_pill)
        header_layout.addLayout(brand_layout)

        header_layout.addSpacing(16)

        # Active Profile Chip (Clickable for quick switcher)
        self.active_chip = QPushButton("Active: Checking...")
        self.active_chip.setObjectName("activeProfileChip")
        self.active_chip.setIcon(get_icon("users", COLOR_ACCENT, 14))
        self.active_chip.setToolTip("Click to quickly switch profile (Ctrl+K)")
        self.active_chip.clicked.connect(self._open_quick_switcher)
        header_layout.addWidget(self.active_chip)

        # Auto-Best Quick Action Button
        self.btn_auto_best_hdr = QPushButton("Auto-Best: Evaluating...")
        self.btn_auto_best_hdr.setIcon(get_icon("zap", COLOR_ACCENT, 14))
        self.btn_auto_best_hdr.setToolTip("Evaluate quotas and switch to highest capacity profile (Ctrl+B)")
        self.btn_auto_best_hdr.clicked.connect(self._on_auto_best_clicked)
        header_layout.addWidget(self.btn_auto_best_hdr)

        header_layout.addStretch()

        # Sync / Refresh Button
        self.btn_refresh = QPushButton("Sync (F5)")
        self.btn_refresh.setIcon(get_icon("refresh", COLOR_TEXT_MAIN, 14))
        self.btn_refresh.setToolTip("Fetch latest quotas from Google Antigravity servers (F5)")
        self.btn_refresh.clicked.connect(self.trigger_quota_refresh)
        header_layout.addWidget(self.btn_refresh)

        main_layout.addWidget(header_frame)

        # ---------------- Center Body (Sidebar + Tabs) ----------------
        body_widget = QWidget()
        body_layout = QHBoxLayout(body_widget)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        # Navigation Sidebar
        self.sidebar = QFrame()
        self.sidebar.setObjectName("navSidebar")
        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(8, 12, 8, 12)
        sidebar_layout.setSpacing(6)

        self.nav_group = QButtonGroup(self)
        self.nav_buttons: list[QPushButton] = []

        tabs_meta = [
            ("Profiles", "users"),
            ("Quotas", "chart"),
        ]

        for idx, (title, icon_name) in enumerate(tabs_meta):
            btn = QPushButton(f"  {title}")
            btn.setProperty("class", "navBtn")
            btn.setCheckable(True)
            btn.setIcon(get_icon(icon_name, COLOR_TEXT_MUTED, 18))
            btn.setIconSize(btn.sizeHint())
            btn.clicked.connect(lambda _, i=idx: self._switch_tab(i))
            self.nav_group.addButton(btn, idx)
            self.nav_buttons.append(btn)
            sidebar_layout.addWidget(btn)

        sidebar_layout.addStretch()
        body_layout.addWidget(self.sidebar)

        # Content Stack
        self.stack = QStackedWidget()

        # Tab 0: Profiles
        self.tab_profiles = ProfilesTab(self)
        self.tab_profiles.profile_changed.connect(self._on_profile_changed_externally)
        self.stack.addWidget(self.tab_profiles)

        # Tab 1: Quotas
        self.tab_quotas = QuotasTab(self)
        self.tab_quotas.request_refresh.connect(self.trigger_quota_refresh)
        self.tab_quotas.profile_switched.connect(self._on_profile_switched_from_tab)
        self.stack.addWidget(self.tab_quotas)

        body_layout.addWidget(self.stack, 1)
        main_layout.addWidget(body_widget, 1)

        # ---------------- Bottom Status Bar ----------------
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

        self.status_keyring = QLabel("Keyring: Initializing...")
        self.status_bar.addWidget(self.status_keyring)

        self.status_bar.addWidget(QLabel(" | "))

        self.status_cli = QLabel(f"CLI: {'agy detected' if shutil.which('agy') else 'agy not in PATH'}")
        self.status_bar.addWidget(self.status_cli)

        self.status_bar.addWidget(QLabel(" | "))

        self.status_sync = QLabel("Sync: Never")
        self.status_bar.addWidget(self.status_sync)

        # Initial active tab: Profiles (Tab 0)
        self._switch_tab(0)
        self._update_header_profile_chip()

    def _setup_shortcuts(self):
        # Ctrl+1 and Ctrl+2 for tabs
        for i in range(2):
            shortcut = QAction(self)
            shortcut.setShortcut(QKeySequence(f"Ctrl+{i+1}"))
            shortcut.triggered.connect(lambda _, idx=i: self._switch_tab(idx))
            self.addAction(shortcut)

        # F5 and Ctrl+R for refresh
        refresh_action = QAction(self)
        refresh_action.setShortcuts([QKeySequence("F5"), QKeySequence("Ctrl+R")])
        refresh_action.triggered.connect(self.trigger_quota_refresh)
        self.addAction(refresh_action)

        # Ctrl+K for quick switcher
        switcher_action = QAction(self)
        switcher_action.setShortcut(QKeySequence("Ctrl+K"))
        switcher_action.triggered.connect(self._open_quick_switcher)
        self.addAction(switcher_action)

        # Ctrl+B for auto-best
        best_action = QAction(self)
        best_action.setShortcut(QKeySequence("Ctrl+B"))
        best_action.triggered.connect(self._on_auto_best_clicked)
        self.addAction(best_action)

    def _setup_tray(self):
        self.tray = SystemTrayManager(self)
        self.tray.request_show_window.connect(self._show_and_activate)
        self.tray.request_refresh.connect(self.trigger_quota_refresh)
        self.tray.request_auto_best.connect(self._on_auto_best_clicked)
        self.tray.profile_switched.connect(self._on_profile_switched_from_tab)
        self.tray.show()

    def _switch_tab(self, index: int):
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)
            if i == index:
                btn.setProperty("class", "navBtn active")
            else:
                btn.setProperty("class", "navBtn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _update_header_profile_chip(self):
        active_name = get_active_profile()
        if active_name:
            p = load_profile(active_name)
            email_part = f" ({p.email})" if p and p.email else ""
            self.active_chip.setText(f"Active: {active_name}{email_part}")
            self.active_chip.setStyleSheet(f"""
                QPushButton#activeProfileChip {{
                    background-color: #13271F;
                    border: 1px solid {COLOR_ACCENT};
                    border-radius: 14px;
                    color: {COLOR_ACCENT};
                    font-weight: bold;
                    padding: 4px 12px;
                }}
            """)
        else:
            self.active_chip.setText("No Active Profile")
            self.active_chip.setStyleSheet("""
                QPushButton#activeProfileChip {{
                    background-color: #243044;
                    border: 1px solid #475569;
                    border-radius: 14px;
                    color: #94A3B8;
                    padding: 4px 12px;
                }}
            """)

        # Keyring status
        has_tok = bool(get_system_token())
        self.status_keyring.setText("Keyring: Active (Staged)" if has_tok else "Keyring: Standby")

    def trigger_quota_refresh(self):
        if self.quota_worker and self.quota_worker.isRunning():
            return

        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText("Syncing...")
        self.status_sync.setText("Sync: Fetching live quotas...")

        self.quota_worker = QuotaWorker(self)
        self.quota_worker.quotas_ready.connect(self._on_quotas_ready)
        self.quota_worker.error.connect(self._on_quotas_error)
        self.quota_worker.start()

    def _on_quotas_ready(self, results: list[dict]):
        self.btn_refresh.setEnabled(True)
        self.btn_refresh.setText("Sync (F5)")
        self._cached_quotas = results
        self._last_sync_time = time.time()

        now_str = datetime.now().strftime("%H:%M:%S")
        self.status_sync.setText(f"Sync: Updated at {now_str}")

        # Update remaining tabs & tray
        self.tab_quotas.update_quotas(results)
        self.tab_profiles.update_quotas_cache(results)
        self.tray.rebuild_menu(results)

        # Update auto-best in header
        self._update_header_auto_best(results)

    def _on_quotas_error(self, err_msg: str):
        self.btn_refresh.setEnabled(True)
        self.btn_refresh.setText("Sync (F5)")
        self.status_sync.setText(f"Sync error: {err_msg[:30]}")

    def _update_header_auto_best(self, results: list[dict]):
        active_name = get_active_profile()
        valid = [
            q for q in results
            if not q.get("is_exhausted") and q.get("min_gemini_quota", 0) > 0
        ]
        if not valid:
            self.btn_auto_best_hdr.setText("Auto-Best: Depleted")
            self.btn_auto_best_hdr.setEnabled(False)
            return

        valid.sort(key=lambda x: (x["min_gemini_quota"], x["avg_gemini_quota"]), reverse=True)
        best = valid[0]
        b_name = best["profile"]
        b_pct = best["min_gemini_quota"]

        if b_name == active_name:
            self.btn_auto_best_hdr.setText(f"Best: {b_name} ({b_pct:.0f}%) [Active]")
            self.btn_auto_best_hdr.setEnabled(False)
        else:
            self.btn_auto_best_hdr.setText(f"Switch to Best: {b_name} ({b_pct:.0f}%)")
            self.btn_auto_best_hdr.setEnabled(True)
            self._best_target = b_name

    def _on_auto_best_clicked(self):
        if hasattr(self, "_best_target") and self._best_target:
            self._on_profile_switched_from_tab(self._best_target)

    def _open_quick_switcher(self):
        dlg = QuickSwitcherModal(self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_profile:
            self._on_profile_switched_from_tab(dlg.selected_profile)

    def _on_profile_switched_from_tab(self, profile_name: str):
        try:
            switch_profile(profile_name, verbose=False)
            self._on_profile_changed_externally()
        except Exception as e:
            QMessageBox.critical(self, "Switch Error", f"Failed to switch profile: {e}")

    def _on_profile_changed_externally(self):
        self._update_header_profile_chip()
        self.tab_profiles.reload_profiles()
        self.tray.rebuild_menu()
        if self._cached_quotas:
            self._update_header_auto_best(self._cached_quotas)

    def _show_and_activate(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event: QCloseEvent):
        if self.tray.isVisible():
            self.hide()
            self.tray.showMessage(
                "agyswitch",
                "Application minimized to system tray. Right-click tray icon to restore or quit.",
                SystemTrayManager.MessageIcon.Information,
                2000,
            )
            event.ignore()
        else:
            event.accept()
