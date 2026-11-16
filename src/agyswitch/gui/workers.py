from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal

from agyswitch.auth import login_flow
from agyswitch.quota import fetch_all_quotas
from agyswitch.vault import list_profiles


class QuotaWorker(QThread):
    quotas_ready = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

    def run(self):
        try:
            profiles = list_profiles()
            if not profiles:
                self.quotas_ready.emit([])
                return
            results = fetch_all_quotas(profiles)
            self.quotas_ready.emit(results)
        except Exception as e:
            self.error.emit(str(e))


class LoginWorker(QThread):
    login_finished = pyqtSignal(object)
    login_failed = pyqtSignal(str)

    def __init__(self, profile_name: str, open_browser: bool = True, port: int | None = None, parent=None):
        super().__init__(parent)
        self.profile_name = profile_name
        self.open_browser = open_browser
        self.port = port

    def run(self):
        try:
            profile = login_flow(
                profile_name=self.profile_name,
                open_browser=self.open_browser,
                port=self.port,
                timeout_seconds=300,
            )
            self.login_finished.emit(profile)
        except Exception as e:
            self.login_failed.emit(str(e))
