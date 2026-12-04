"""Entry point for the PM4Py Process Mining Studio desktop application (Tahap 1 & Tahap 2)."""

from __future__ import annotations

import os
import sys


def _ensure_std_streams() -> None:
    """Prevent 'NoneType' object has no attribute 'write' under pythonw.exe / --noconsole."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


_ensure_std_streams()

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from gui.icons import get_checkbox_check_icon_url
from gui.main_window import MainWindow
from gui.style import COLORS, build_stylesheet, get_app_font, resolve_font_family


def build_light_palette() -> QPalette:
    """Force consistent light palette so checkboxes and native controls stay legible on Dark-Mode Windows."""
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(COLORS["bg_window"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(COLORS["text_primary"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(COLORS["bg_shell"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(COLORS["bg_subtle"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(COLORS["text_primary"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(COLORS["bg_shell"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(COLORS["text_primary"]))
    pal.setColor(QPalette.ColorRole.Mid, QColor(COLORS["scrollbar_hover"]))
    pal.setColor(QPalette.ColorRole.Dark, QColor(COLORS["text_secondary"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(COLORS["bg_active"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(COLORS["text_primary"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(COLORS["text_muted"]))
    return pal


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("PM4Py Process Mining Studio")
    app.setStyle("Fusion")
    font_family = resolve_font_family()
    app.setFont(get_app_font())
    app.setPalette(build_light_palette())
    app.setStyleSheet(build_stylesheet(font_family, check_icon_url=get_checkbox_check_icon_url()))

    window = MainWindow()
    window.showMaximized()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
