"""How the window looks."""

from PySide6 import QtGui

LIGHT = {"page": "#f4f5f7", "card": "#ffffff", "ink": "#1f2733", "muted": "#667080",
         "line": "#cdd3dc", "grid": "#eef0f4", "on": "#2f6fde", "on ink": "#ffffff",
         "edit": "#f2a600", "edit ink": "#1f2733", "faint": "#a9b1bd", "hover": "#e8eefb",
         "marked": "#cfe0ff"}
DARK = {"page": "#171a1f", "card": "#21262d", "ink": "#e6e9ee", "muted": "#9aa4b2",
        "line": "#424a56", "grid": "#262c34", "on": "#4c8bf5", "on ink": "#ffffff",
        "edit": "#f2a600", "edit ink": "#1f2733", "faint": "#5b6472", "hover": "#2c3440",
        "marked": "#2c4a7c"}

SHEET = """
QWidget { color: %(ink)s; font-size: 13px; }
QMainWindow, QDialog, #strip, QDockWidget, #side { background: %(page)s; }
QMainWindow::separator { background: %(page)s; width: 6px; height: 6px; }
QMainWindow::separator:hover { background: %(line)s; }
QDockWidget { font-weight: 600; }
QDockWidget::title { background: %(page)s; padding: 6px 10px; }
#card { background: %(card)s; }
#graph { background: %(card)s; border: 1px solid %(line)s; border-radius: 8px; }
QToolButton, QPushButton {
    background: %(card)s; border: 1px solid %(line)s; border-radius: 6px; padding: 4px 10px; }
QToolButton:hover, QPushButton:hover { background: %(hover)s; border-color: %(faint)s; }
QToolButton:disabled, QPushButton:disabled { color: %(faint)s; background: %(page)s; }
QToolButton[state="on"], QPushButton:default {
    background: %(on)s; border-color: %(on)s; color: %(on ink)s; }
QToolButton[state="edit"] {
    background: %(edit)s; border-color: %(edit)s; color: %(edit ink)s; }
QToolButton[join="left"] { border-top-right-radius: 0; border-bottom-right-radius: 0; }
QToolButton[join="right"] { border-top-left-radius: 0; border-bottom-left-radius: 0;
    border-left: none; }
QToolButton#small { border: none; background: transparent; padding: 2px 6px; font-size: 12px;
    color: %(muted)s; }
QToolButton#small:hover { background: %(hover)s; color: %(ink)s; }
QToolButton#small:disabled { color: transparent; }
QLineEdit { background: %(card)s; border: 1px solid %(line)s; border-radius: 6px;
    padding: 4px 8px; selection-background-color: %(on)s; selection-color: %(on ink)s; }
QLineEdit:focus { border-color: %(on)s; }
QTableView, QListWidget, QScrollArea { background: %(card)s; border: 1px solid %(line)s;
    border-radius: 6px; alternate-background-color: %(grid)s; outline: none; }
QListWidget::item { padding: 4px 6px; border-radius: 4px; }
QListWidget::item:hover { background: %(hover)s; }
QListWidget::item:selected { background: %(marked)s; color: %(ink)s; }
QHeaderView, QTableCornerButton::section { background: %(card)s; }
QHeaderView::section { background: %(page)s; border: none; border-bottom: 1px solid %(line)s;
    padding: 4px 8px; font-weight: 600; }
QHeaderView::section:hover { background: %(hover)s; }
QScrollBar:vertical { background: transparent; width: 11px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 11px; margin: 0; }
QScrollBar::handle { background: %(line)s; border-radius: 4px; margin: 2px; }
QScrollBar::handle:vertical { min-height: 28px; }
QScrollBar::handle:horizontal { min-width: 28px; }
QScrollBar::handle:hover { background: %(faint)s; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QStatusBar { background: %(page)s; }
QStatusBar::item { border: none; }
QToolTip { background: %(card)s; color: %(ink)s; border: 1px solid %(line)s; padding: 4px; }
#popup { background: %(card)s; border: 1px solid %(faint)s; border-radius: 8px; }
#popup QListWidget { border: none; }
#tip { background: %(card)s; border: 1px solid %(faint)s; border-radius: 6px; padding: 4px 8px; }
#muted { color: %(muted)s; }
#scores { background: transparent; }
"""


def sheet(theme):
    return SHEET % theme


def palette(theme):
    """The same colours for what the sheet leaves to the system, such as check boxes.

    Without it, they would follow the dark or light mode of the computer.
    """
    role = QtGui.QPalette.ColorRole
    result = QtGui.QPalette()
    for name, roles in {
            "page": (role.Window, role.Button),
            "card": (role.Base, role.ToolTipBase),
            "grid": (role.AlternateBase,),
            "ink": (role.WindowText, role.Text, role.ButtonText, role.ToolTipText),
            "muted": (role.PlaceholderText,),
            "on": (role.Highlight, role.Accent),
            "on ink": (role.HighlightedText,)}.items():
        for each in roles:
            result.setColor(each, QtGui.QColor(theme[name]))
    return result
