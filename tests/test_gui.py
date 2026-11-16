from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# Ensure Qt runs offscreen for testing
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtWidgets import QApplication

from agyswitch.gui.icons import get_app_icon, get_icon
from agyswitch.gui.main_window import MainWindow
from agyswitch.history import get_switch_history, record_switch


class TestGui(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_icons(self):
        icon = get_icon("users", "#22C55E", 20)
        self.assertFalse(icon.isNull())
        app_icon = get_app_icon()
        self.assertFalse(app_icon.isNull())

    def test_switch_history(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "switch_history.json"
            with patch("agyswitch.history.SWITCH_HISTORY_FILE", test_file):
                record_switch("test_prof", "test@example.com", source="unit_test")
                history = get_switch_history()
                self.assertEqual(len(history), 1)
                self.assertEqual(history[0]["profile"], "test_prof")
                self.assertEqual(history[0]["source"], "unit_test")

    def test_main_window_tabs(self):
        win = MainWindow()
        self.assertEqual(win.stack.count(), 2)
        for i in range(2):
            win._switch_tab(i)
            self.assertEqual(win.stack.currentIndex(), i)


if __name__ == "__main__":
    unittest.main()
