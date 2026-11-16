from __future__ import annotations

# Design system color tokens
COLOR_BG_BASE = "#0F172A"
COLOR_BG_SURFACE = "#1E293B"
COLOR_BG_ELEVATED = "#334155"
COLOR_BORDER = "#475569"
COLOR_BORDER_LIGHT = "#334155"
COLOR_ACCENT = "#22C55E"
COLOR_ACCENT_HOVER = "#16A34A"
COLOR_WARNING = "#F59E0B"
COLOR_DANGER = "#EF4444"
COLOR_DANGER_HOVER = "#DC2626"
COLOR_GEMINI = "#38BDF8"
COLOR_CLAUDE_GPT = "#C084FC"
COLOR_TEXT_MAIN = "#F8FAFC"
COLOR_TEXT_MUTED = "#94A3B8"
COLOR_TEXT_DIM = "#64748B"


def get_progress_bar_qss(percentage: float) -> str:
    """Generate dynamic QSS for a quota progress bar based on percentage."""
    if percentage > 40:
        color = COLOR_ACCENT
    elif percentage > 15:
        color = COLOR_WARNING
    else:
        color = COLOR_DANGER

    return f"""
    QProgressBar {{
        border: 1px solid {COLOR_BORDER_LIGHT};
        border-radius: 4px;
        background-color: #0B1120;
        text-align: center;
        color: {COLOR_TEXT_MAIN};
        font-family: "JetBrains Mono", "Fira Code", monospace;
        font-size: 11px;
        font-weight: bold;
        min-height: 18px;
        max-height: 18px;
    }}
    QProgressBar::chunk {{
        background-color: {color};
        border-radius: 3px;
    }}
    """


DARK_THEME_QSS = f"""
QMainWindow, QDialog {{
    background-color: {COLOR_BG_BASE};
    color: {COLOR_TEXT_MAIN};
    font-size: 13px;
}}

QWidget {{
    color: {COLOR_TEXT_MAIN};
    selection-background-color: {COLOR_BG_ELEVATED};
    selection-color: {COLOR_TEXT_MAIN};
}}

/* Header Bar & Frames */
QFrame#headerBar {{
    background-color: {COLOR_BG_SURFACE};
    border-bottom: 1px solid {COLOR_BORDER};
    padding: 6px 12px;
}}

QFrame#card {{
    background-color: {COLOR_BG_SURFACE};
    border: 1px solid {COLOR_BORDER};
    border-radius: 6px;
    padding: 12px;
}}

QFrame#cardSubtle {{
    background-color: #162032;
    border: 1px solid {COLOR_BORDER_LIGHT};
    border-radius: 6px;
    padding: 10px;
}}

/* Left Navigation Sidebar */
QFrame#navSidebar {{
    background-color: {COLOR_BG_SURFACE};
    border-right: 1px solid {COLOR_BORDER};
    min-width: 170px;
    max-width: 170px;
}}

QPushButton.navBtn {{
    background-color: transparent;
    border: none;
    border-radius: 6px;
    color: {COLOR_TEXT_MUTED};
    text-align: left;
    padding: 10px 14px;
    font-size: 13px;
    font-weight: 500;
}}

QPushButton.navBtn:hover {{
    background-color: {COLOR_BG_ELEVATED};
    color: {COLOR_TEXT_MAIN};
}}

QPushButton.navBtn:checked, QPushButton.navBtn.active {{
    background-color: {COLOR_BG_ELEVATED};
    color: {COLOR_TEXT_MAIN};
    border-left: 3px solid {COLOR_ACCENT};
    font-weight: bold;
}}

/* Buttons */
QPushButton {{
    background-color: {COLOR_BG_SURFACE};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    color: {COLOR_TEXT_MAIN};
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: {COLOR_BG_ELEVATED};
    border-color: {COLOR_TEXT_MUTED};
}}

QPushButton:pressed {{
    background-color: #273549;
}}

QPushButton:disabled {{
    background-color: #172133;
    border-color: #263345;
    color: {COLOR_TEXT_DIM};
}}

/* Primary CTA Button */
QPushButton#primaryBtn {{
    background-color: {COLOR_ACCENT};
    border: 1px solid {COLOR_ACCENT};
    color: #0F172A;
    font-weight: bold;
}}

QPushButton#primaryBtn:hover {{
    background-color: {COLOR_ACCENT_HOVER};
    border-color: {COLOR_ACCENT_HOVER};
    color: #000000;
}}

/* Danger Button */
QPushButton#dangerBtn {{
    background-color: transparent;
    border: 1px solid {COLOR_DANGER};
    color: {COLOR_DANGER};
}}

QPushButton#dangerBtn:hover {{
    background-color: {COLOR_DANGER};
    color: #FFFFFF;
}}

/* Header Action Pill */
QFrame#activeProfileChip {{
    background-color: #13271F;
    border: 1px solid {COLOR_ACCENT};
    border-radius: 14px;
    padding: 2px 10px;
}}

/* Input Controls */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {{
    background-color: #0B1120;
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    color: {COLOR_TEXT_MAIN};
    padding: 6px 10px;
    font-size: 12px;
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border-color: {COLOR_ACCENT};
}}

QComboBox::drop-down {{
    border: none;
    padding-right: 6px;
}}

/* Tables */
QTableWidget, QTableView {{
    background-color: {COLOR_BG_SURFACE};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    gridline-color: {COLOR_BORDER_LIGHT};
    color: {COLOR_TEXT_MAIN};
    font-size: 12px;
    selection-background-color: {COLOR_BG_ELEVATED};
    selection-color: {COLOR_TEXT_MAIN};
}}

QTableWidget::item {{
    padding: 6px 8px;
    border-bottom: 1px solid #243044;
}}

QHeaderView::section {{
    background-color: #151F30;
    color: {COLOR_TEXT_MUTED};
    font-size: 11px;
    font-weight: bold;
    padding: 6px 8px;
    border: none;
    border-right: 1px solid {COLOR_BORDER_LIGHT};
    border-bottom: 1px solid {COLOR_BORDER};
    text-transform: uppercase;
}}

/* Scrollbars */
QScrollBar:vertical {{
    background: {COLOR_BG_BASE};
    width: 8px;
    margin: 0;
}}

QScrollBar::handle:vertical {{
    background: {COLOR_BG_ELEVATED};
    min-height: 20px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: {COLOR_TEXT_MUTED};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
    background: none;
}}

QScrollBar:horizontal {{
    background: {COLOR_BG_BASE};
    height: 8px;
    margin: 0;
}}

QScrollBar::handle:horizontal {{
    background: {COLOR_BG_ELEVATED};
    min-width: 20px;
    border-radius: 4px;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
    background: none;
}}

/* Status & Labels */
QLabel#titleLabel {{
    font-size: 16px;
    font-weight: bold;
    color: {COLOR_TEXT_MAIN};
}}

QLabel#sectionHeader {{
    font-size: 13px;
    font-weight: bold;
    color: {COLOR_TEXT_MAIN};
    text-transform: uppercase;
    letter-spacing: 0.5px;
}}

QLabel#mutedLabel {{
    color: {COLOR_TEXT_MUTED};
    font-size: 12px;
}}

QLabel#codeLabel {{
    font-family: "JetBrains Mono", "Fira Code", monospace;
    font-size: 12px;
    color: {COLOR_TEXT_MAIN};
}}

/* Badges */
QLabel.badgeActive {{
    background-color: #143522;
    color: {COLOR_ACCENT};
    border: 1px solid {COLOR_ACCENT};
    border-radius: 3px;
    padding: 1px 6px;
    font-size: 10px;
    font-weight: bold;
}}

QLabel.badgeStandby {{
    background-color: #243044;
    color: {COLOR_TEXT_MUTED};
    border: 1px solid {COLOR_BORDER};
    border-radius: 3px;
    padding: 1px 6px;
    font-size: 10px;
    font-weight: bold;
}}

QLabel.badgeTier {{
    background-color: #382914;
    color: {COLOR_WARNING};
    border: 1px solid {COLOR_WARNING};
    border-radius: 3px;
    padding: 1px 6px;
    font-size: 10px;
    font-weight: bold;
}}

/* Status Bar */
QStatusBar {{
    background-color: #0B1120;
    border-top: 1px solid {COLOR_BORDER_LIGHT};
    color: {COLOR_TEXT_MUTED};
    font-size: 11px;
}}

QStatusBar QLabel {{
    color: {COLOR_TEXT_MUTED};
    font-size: 11px;
}}
"""
