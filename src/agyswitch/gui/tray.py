from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from agyswitch.gui.icons import get_app_icon, get_icon
from agyswitch.gui.style import COLOR_ACCENT, COLOR_TEXT_MAIN
from agyswitch.runner import switch_profile
from agyswitch.vault import get_active_profile, list_profiles


class SystemTrayManager(QSystemTrayIcon):
    request_show_window = pyqtSignal()
    request_refresh = pyqtSignal()
    request_auto_best = pyqtSignal()
    profile_switched = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(get_app_icon(), parent)
        self.setToolTip("agyswitch - Antigravity Profile & Quota Manager")
        self.menu = QMenu()
        self.setContextMenu(self.menu)
        self.activated.connect(self._on_activated)
        self.rebuild_menu()

    def rebuild_menu(self, quotas_data: list[dict] | None = None):
        self.menu.clear()

        active_name = get_active_profile()
        profiles = list_profiles()

        # Header title
        title_action = QAction(f"agyswitch: {active_name or 'No Active Profile'}", self)
        title_action.setEnabled(False)
        self.menu.addAction(title_action)

        self.menu.addSeparator()

        # Quick Profile Switcher Submenu
        profiles_menu = self.menu.addMenu("Switch Profile")
        for p in profiles:
            is_active = (p.name == active_name)
            prefix = "[ACTIVE] " if is_active else ""
            action = QAction(f"{prefix}{p.name} ({p.email})", self)
            action.setCheckable(True)
            action.setChecked(is_active)
            if not is_active:
                action.triggered.connect(lambda _, name=p.name: self._switch_profile(name))
            profiles_menu.addAction(action)

        # Auto-Best action
        best_action = QAction("Switch to Auto-Best", self)
        best_action.setIcon(get_icon("zap", COLOR_ACCENT, 14))
        best_action.triggered.connect(self.request_auto_best.emit)
        self.menu.addAction(best_action)

        # Refresh quotas action
        refresh_action = QAction("Refresh Quotas", self)
        refresh_action.setIcon(get_icon("refresh", COLOR_TEXT_MAIN, 14))
        refresh_action.triggered.connect(self.request_refresh.emit)
        self.menu.addAction(refresh_action)

        self.menu.addSeparator()

        # Open Window
        open_action = QAction("Open Window", self)
        open_action.triggered.connect(self.request_show_window.emit)
        self.menu.addAction(open_action)

        # Exit
        quit_action = QAction("Quit agyswitch", self)
        quit_action.triggered.connect(lambda: self.parent().close() if self.parent() else None)
        self.menu.addAction(quit_action)

    def _switch_profile(self, name: str):
        try:
            switch_profile(name, verbose=False)
            self.rebuild_menu()
            self.profile_switched.emit(name)
            self.showMessage(
                "agyswitch",
                f"Switched active profile to: {name}",
                QSystemTrayIcon.MessageIcon.Information,
                2000,
            )
        except Exception as e:
            self.showMessage(
                "agyswitch Error",
                f"Could not switch profile: {e}",
                QSystemTrayIcon.MessageIcon.Critical,
                3000,
            )

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.request_show_window.emit()

    def notify_low_quota(self, profile: str, model: str, pct: float):
        self.showMessage(
            "Low Quota Warning",
            f"Profile '{profile}' for {model} is at {pct:.0f}% capacity.",
            QSystemTrayIcon.MessageIcon.Warning,
            4000,
        )
