from __future__ import annotations

import signal
import sys

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from agyswitch.gui.icons import get_app_icon
from agyswitch.gui.main_window import MainWindow


def run_gui() -> int:
    # Handle terminal Ctrl+C cleanly
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    app = QApplication(sys.argv)
    app.setApplicationName("agyswitch")
    app.setApplicationDisplayName("agyswitch")
    app.setOrganizationName("agyswitch")
    app.setDesktopFileName("agyswitch.desktop")
    app.setWindowIcon(get_app_icon())

    # Periodically allow Python interpreter to process signals like SIGINT
    timer = QTimer()
    timer.timeout.connect(lambda: None)
    timer.start(500)

    window = MainWindow()
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(run_gui())
