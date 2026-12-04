"""Central design tokens, typography resolver, card shadow helper, and QSS stylesheet."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

COLORS: dict[str, str] = {
    "bg_window": "#EBEBF1",
    "bg_shell": "#FFFFFF",
    "bg_sidebar": "#F8F8FA",
    "bg_subtle": "#F4F4F7",
    "bg_hover": "#F6F6F9",
    "bg_active": "#EDEDF1",
    "border": "#ECECF0",
    "border_strong": "#E1E1E7",
    "border_drop": "#D6D6DE",
    "text_primary": "#121214",
    "text_secondary": "#6E6E7A",
    "text_muted": "#9C9CA8",
    "btn_primary_bg": "#1B1B1E",
    "btn_primary_hover": "#2A2A2E",
    "btn_primary_text": "#FFFFFF",
    "success": "#1FA971",
    "success_tint": "rgba(31, 169, 113, 0.11)",
    "danger": "#E5384F",
    "danger_tint": "rgba(229, 56, 79, 0.10)",
    "warning": "#F07A1A",
    "warning_tint": "rgba(240, 122, 26, 0.12)",
    "info": "#4F5BD5",
    "info_tint": "rgba(79, 91, 213, 0.10)",
    "trace_highlight": "#FFF6CC",
    "scrollbar_handle": "#D9D9E0",
    "scrollbar_hover": "#C4C4CE",
    "shadow_rgba": "rgba(0, 0, 0, 10)",
}

FONT_CANDIDATES = ("Inter", "Segoe UI Variable Text", "Segoe UI")
MONO_FONT_FAMILY = "Cascadia Mono"


def resolve_font_family() -> str:
    """Return Inter if installed, else Segoe UI Variable Text, else Segoe UI."""
    available = set(QFontDatabase.families())
    for family in FONT_CANDIDATES:
        if family in available:
            return family
    return "Segoe UI"


def get_app_font() -> QFont:
    """Create the base application font (13px, weight 400)."""
    font = QFont(resolve_font_family())
    font.setPixelSize(13)
    font.setWeight(QFont.Weight.Normal)
    return font


def apply_card_shadow(widget: QWidget) -> None:
    """Apply subtle drop shadow to summary stat cards only."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(14)
    effect.setOffset(0, 1)
    effect.setColor(QColor(0, 0, 0, 10))
    widget.setGraphicsEffect(effect)


def wrap_empty_state(label: QLabel) -> QWidget:
    """Wrap an existing empty-state QLabel inside a centered, calm card container."""
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    label.setMinimumHeight(40)

    outer = QWidget()
    outer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    outer_lay = QVBoxLayout(outer)
    outer_lay.setContentsMargins(32, 48, 32, 32)
    outer_lay.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

    card = QFrame()
    card.setProperty("emptyCard", "true")
    card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    card.setFixedWidth(560)
    card.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Maximum)
    c_lay = QVBoxLayout(card)
    c_lay.setContentsMargins(24, 18, 24, 18)
    c_lay.addWidget(label)
    outer_lay.addWidget(card)
    outer_lay.addStretch()
    return outer


def build_stylesheet(font_family: str | None = None, check_icon_url: str = "") -> str:
    """Generate the unified Qt stylesheet using the single-source COLORS tokens."""
    ff = font_family or "Segoe UI"
    c = COLORS
    checked_img_rule = f'image: url("{check_icon_url}");' if check_icon_url else ""
    return f"""
QWidget {{
    font-family: "{ff}", "Segoe UI", sans-serif;
    font-size: 13px;
    font-weight: 400;
    color: {c['text_primary']};
}}

QMainWindow, QWidget#centralRoot {{
    background-color: {c['bg_window']};
}}

QDialog {{
    background-color: {c['bg_shell']};
}}

QToolTip {{
    background-color: {c['btn_primary_bg']};
    color: {c['btn_primary_text']};
    border: none;
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 12px;
}}

/* App shell & sidebar */
QFrame#appShell {{
    background-color: {c['bg_shell']};
    border: none;
    border-radius: 0px;
}}

QFrame#sidebar {{
    background-color: {c['bg_sidebar']};
    border: none;
    border-right: 1px solid {c['border']};
    border-radius: 0px;
}}

QLabel#appTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {c['text_primary']};
    background: transparent;
}}

QWidget#contentArea {{
    background-color: {c['bg_shell']};
    border-radius: 0px;
}}

QStackedWidget#pageStack {{
    background-color: {c['bg_shell']};
}}

QPushButton[navItem="true"] {{
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0px 10px;
    min-height: 36px;
    max-height: 36px;
    text-align: left;
    color: {c['text_secondary']};
    font-size: 13px;
    font-weight: 500;
}}

QPushButton[navItem="true"]:hover {{
    background-color: {c['bg_hover']};
    color: {c['text_primary']};
}}

QPushButton[navItem="true"]:checked {{
    background-color: {c['bg_active']};
    color: {c['text_primary']};
    font-weight: 500;
}}

/* Secondary (default) & primary buttons */
QPushButton {{
    background-color: {c['bg_shell']};
    border: 1px solid {c['border_strong']};
    border-radius: 8px;
    padding: 0px 14px;
    min-height: 34px;
    max-height: 36px;
    color: {c['text_primary']};
    font-size: 13px;
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: {c['bg_hover']};
    border-color: {c['border_strong']};
}}

QPushButton:pressed {{
    background-color: {c['bg_active']};
}}

QPushButton:disabled {{
    background-color: {c['bg_subtle']};
    border-color: {c['border']};
    color: {c['text_muted']};
}}

QPushButton[primary="true"] {{
    background-color: {c['btn_primary_bg']};
    border: 1px solid {c['btn_primary_bg']};
    color: {c['btn_primary_text']};
    font-size: 13px;
    font-weight: 500;
}}

QPushButton[primary="true"]:hover {{
    background-color: {c['btn_primary_hover']};
    border-color: {c['btn_primary_hover']};
}}

QPushButton[primary="true"]:pressed {{
    background-color: {c['btn_primary_bg']};
}}

QPushButton[primary="true"]:disabled {{
    background-color: {c['bg_subtle']};
    border-color: {c['border']};
    color: {c['text_muted']};
}}

QPushButton[link="true"] {{
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 2px 6px;
    min-height: 22px;
    max-height: 26px;
    color: {c['text_secondary']};
    font-size: 12px;
    font-weight: 500;
    text-decoration: underline;
}}

QPushButton[link="true"]:hover {{
    color: {c['text_primary']};
    background-color: {c['bg_hover']};
}}

QPushButton[link="true"]:disabled {{
    background: transparent;
    color: {c['text_muted']};
}}

/* Segmented control */
QFrame#segTrack {{
    background-color: {c['bg_subtle']};
    border: none;
    border-radius: 8px;
}}

QPushButton[segment="left"], QPushButton[segment="middle"], QPushButton[segment="right"] {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 0px 12px;
    min-height: 30px;
    max-height: 30px;
    color: {c['text_secondary']};
    font-size: 13px;
    font-weight: 500;
}}

QPushButton[segment="left"]:hover, QPushButton[segment="middle"]:hover, QPushButton[segment="right"]:hover {{
    color: {c['text_primary']};
}}

QPushButton[segment="left"]:checked, QPushButton[segment="middle"]:checked, QPushButton[segment="right"]:checked {{
    background-color: {c['bg_shell']};
    border: 1px solid {c['border']};
    color: {c['text_primary']};
    font-weight: 500;
}}

/* Inputs */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: {c['bg_subtle']};
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 0px 10px;
    min-height: 34px;
    max-height: 34px;
    font-size: 13px;
    color: {c['text_primary']};
}}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {c['border_strong']};
    background-color: {c['bg_shell']};
}}

QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
    color: {c['text_muted']};
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QComboBox QAbstractItemView {{
    background-color: {c['bg_shell']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    padding: 4px;
    selection-background-color: {c['bg_hover']};
    selection-color: {c['text_primary']};
    outline: none;
}}

QComboBox QAbstractItemView::item {{
    min-height: 28px;
    padding: 4px 8px;
    border-radius: 6px;
}}

QComboBox QAbstractItemView::item:hover {{
    background-color: {c['bg_hover']};
}}

QTextEdit {{
    background-color: {c['bg_subtle']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    padding: 8px 10px;
    font-family: "{MONO_FONT_FAMILY}", "Consolas", monospace;
    font-size: 12px;
    color: {c['text_primary']};
}}

/* Typography helpers */
QLabel[role="pageTitle"] {{
    font-size: 22px;
    font-weight: 600;
    color: {c['text_primary']};
}}

QLabel[role="pageDesc"] {{
    font-size: 13px;
    font-weight: 400;
    color: {c['text_secondary']};
}}

QLabel[role="sectionTitle"] {{
    font-size: 13px;
    font-weight: 600;
    color: {c['text_primary']};
}}

QLabel[role="muted"] {{
    color: {c['text_secondary']};
    font-size: 12px;
    font-weight: 400;
}}

QLabel[role="metaMuted"] {{
    color: {c['text_muted']};
    font-size: 12px;
    font-weight: 400;
}}

QLabel[role="answerValue"] {{
    font-size: 24px;
    font-weight: 600;
    color: {c['text_primary']};
}}

QLabel[role="metricValue"] {{
    font-size: 24px;
    font-weight: 600;
    color: {c['text_primary']};
}}

QLabel[role="mono"] {{
    font-family: "{MONO_FONT_FAMILY}", "Consolas", monospace;
    font-size: 13px;
}}

QLabel[role="error"] {{
    color: {c['danger']};
    background-color: {c['danger_tint']};
    border: 1px solid {c['danger']};
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 13px;
}}

QLabel[role="warning"] {{
    color: {c['warning']};
    background-color: {c['warning_tint']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 12px;
}}

QLabel[role="explorationBadge"] {{
    color: {c['warning']};
    background-color: {c['warning_tint']};
    border: none;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 12px;
    font-weight: 600;
}}

QLabel[role="subsetBadge"] {{
    color: {c['info']};
    background-color: {c['info_tint']};
    border: none;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 12px;
    font-weight: 600;
}}

QLabel[role="statusSound"] {{
    color: {c['success']};
    background-color: {c['success_tint']};
    border: none;
    border-radius: 6px;
    padding: 3px 10px;
    font-size: 13px;
    font-weight: 600;
}}

QLabel[role="statusNotSound"] {{
    color: {c['danger']};
    background-color: {c['danger_tint']};
    border: none;
    border-radius: 6px;
    padding: 3px 10px;
    font-size: 13px;
    font-weight: 600;
}}

QLabel[role="statusNA"] {{
    color: {c['warning']};
    background-color: {c['warning_tint']};
    border: none;
    border-radius: 6px;
    padding: 3px 10px;
    font-size: 13px;
    font-weight: 600;
}}

QLabel[role="countPill"] {{
    color: {c['text_secondary']};
    background-color: {c['bg_subtle']};
    border: none;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 12px;
    font-weight: 600;
}}

QLabel[role="notesBox"] {{
    background-color: {c['bg_subtle']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 12px;
    color: {c['text_secondary']};
}}

QLabel[role="feedbackSuccess"] {{
    color: {c['success']};
    background-color: {c['success_tint']};
    border: none;
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 12px;
    font-weight: 500;
}}

QLabel[role="feedbackError"] {{
    color: {c['danger']};
    background-color: {c['danger_tint']};
    border: none;
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 12px;
    font-weight: 500;
}}

/* Cards & surfaces */
QFrame[card="true"] {{
    background-color: {c['bg_shell']};
    border: 1px solid {c['border']};
    border-radius: 12px;
}}

QFrame[tableCard="true"] {{
    background-color: {c['bg_shell']};
    border: 1px solid {c['border']};
    border-radius: 12px;
}}

QFrame[emptyCard="true"] {{
    background-color: {c['bg_subtle']};
    border: 1px solid {c['border']};
    border-radius: 12px;
}}

QFrame[surface="true"], QWidget[surface="true"] {{
    background-color: {c['bg_shell']};
}}

QFrame#dropZone {{
    background-color: {c['bg_subtle']};
    border: 1.5px dashed {c['border_drop']};
    border-radius: 12px;
}}

QFrame#dropZone[dragActive="true"] {{
    border: 1.5px dashed {c['info']};
}}

QFrame#paramPanel {{
    background-color: {c['bg_subtle']};
    border: 1px solid {c['border']};
    border-radius: 8px;
}}

QFrame[divider="h"] {{
    background-color: {c['border']};
    max-height: 1px;
    min-height: 1px;
}}

QFrame[divider="v"] {{
    background-color: {c['border']};
    max-width: 1px;
    min-width: 1px;
}}

/* Question cards in Soal left list */
QFrame[questionCard="true"] {{
    background-color: {c['bg_shell']};
    border: 1px solid {c['border']};
    border-radius: 10px;
}}

QFrame[questionCard="true"]:hover {{
    background-color: {c['bg_hover']};
}}

QFrame[questionCard="true"][selected="true"] {{
    background-color: {c['bg_active']};
    border: 1px solid {c['border_strong']};
}}

QFrame[questionCard="true"] QLabel {{
    background: transparent;
}}

/* Tables */
QTableView {{
    background-color: {c['bg_shell']};
    border: none;
    gridline-color: transparent;
    selection-background-color: {c['bg_active']};
    selection-color: {c['text_primary']};
    outline: none;
}}

QTableView::item {{
    padding: 0px 10px;
}}

QTableView::item:hover {{
    background-color: {c['bg_hover']};
}}

QTableView::item:selected {{
    background-color: {c['bg_active']};
    color: {c['text_primary']};
}}

QHeaderView {{
    background-color: transparent;
    border: none;
}}

QHeaderView::section {{
    background-color: {c['bg_subtle']};
    color: {c['text_muted']};
    font-size: 12px;
    font-weight: 500;
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid {c['border']};
}}

QHeaderView::section:first {{
    border-top-left-radius: 8px;
    border-bottom-left-radius: 8px;
}}

QHeaderView::section:last {{
    border-top-right-radius: 8px;
    border-bottom-right-radius: 8px;
}}

QHeaderView::section:only-one {{
    border-radius: 8px;
}}

QTableCornerButton::section {{
    background-color: transparent;
    border: none;
}}

/* Splitter */
QSplitter::handle {{
    background-color: {c['border']};
}}

QSplitter::handle:horizontal {{
    width: 1px;
}}

QSplitter::handle:vertical {{
    height: 1px;
}}

/* Scrollbars */
QScrollArea {{
    background: transparent;
    border: none;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px 0px;
}}

QScrollBar::handle:vertical {{
    background: {c['scrollbar_handle']};
    min-height: 28px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: {c['scrollbar_hover']};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 0px 2px;
}}

QScrollBar::handle:horizontal {{
    background: {c['scrollbar_handle']};
    min-width: 28px;
    border-radius: 4px;
}}

QScrollBar::handle:horizontal:hover {{
    background: {c['scrollbar_hover']};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
}}

/* Status bar */
QWidget#statusBar {{
    background-color: {c['bg_shell']};
    border-top: 1px solid {c['border']};
    border-radius: 0px;
}}

QProgressBar {{
    border: none;
    background-color: {c['bg_subtle']};
    border-radius: 3px;
    max-height: 6px;
    min-height: 6px;
    text-align: center;
}}

QProgressBar::chunk {{
    background-color: {c['btn_primary_bg']};
    border-radius: 3px;
}}

QCheckBox {{
    spacing: 8px;
    font-size: 13px;
    color: {c['text_primary']};
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
}}

QCheckBox::indicator:unchecked {{
    border: 1px solid {c['scrollbar_hover']};
    background-color: {c['bg_shell']};
}}

QCheckBox::indicator:unchecked:hover {{
    border-color: {c['text_secondary']};
}}

QCheckBox::indicator:checked {{
    border: 1px solid {c['btn_primary_bg']};
    background-color: {c['btn_primary_bg']};
    {checked_img_rule}
}}

QCheckBox::indicator:checked:hover {{
    border-color: {c['btn_primary_hover']};
    background-color: {c['btn_primary_hover']};
}}
"""


STYLESHEET = build_stylesheet()
