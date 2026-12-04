"""Authentic Fluxicon Disco 4.2.x Brushed-Silver Metallic Chrome + Cobalt Blue design system."""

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
    # Authentic Fluxicon Disco 4.2.x palette (from reference screenshots)
    "bg_window": "#E6E6E6",
    "bg_shell": "#EFEFEF",
    "bg_sidebar": "#E4E4E4",
    "bg_subtle": "#EBEBEB",
    "bg_hover": "#E2EAF4",
    "bg_active": "#3872B8",
    "bg_card": "#FFFFFF",
    "bg_canvas": "#FFFFFF",
    # Brushed-silver metallic chrome top bar & gray bottom bar
    "chrome_top": "#EAEAEA",
    "chrome_mid": "#D6D6D6",
    "chrome_bot": "#BEBEBE",
    "chrome_border": "#9E9E9E",
    "footer_top": "#7E7E7E",
    "footer_bot": "#6B6B6B",
    "version_bar": "#CCCCCC",
    # Cobalt blue & Disco accents
    "disco_blue": "#3872B8",
    "disco_blue_hover": "#2D5F9C",
    "disco_blue_light": "#D7E5F7",
    "disco_bar_fill": "#7399D0",
    "disco_orange": "#D97706",
    # Borders & text
    "border": "#D4D4D4",
    "border_strong": "#B4B4B4",
    "border_drop": "#9C9C9C",
    "text_primary": "#222222",
    "text_secondary": "#555555",
    "text_muted": "#7A7A7A",
    # Semantic
    "btn_primary_bg": "#3872B8",
    "btn_primary_hover": "#2D5F9C",
    "btn_primary_text": "#FFFFFF",
    "success": "#1E8751",
    "success_tint": "rgba(30, 135, 81, 0.14)",
    "danger": "#C8323B",
    "danger_tint": "rgba(200, 50, 59, 0.13)",
    "warning": "#C86A14",
    "warning_tint": "rgba(200, 106, 20, 0.14)",
    "info": "#3872B8",
    "info_tint": "rgba(56, 114, 184, 0.14)",
    "trace_highlight": "#FFF3BF",
    "scrollbar_handle": "#B2B2B2",
    "scrollbar_hover": "#8E8E8E",
    "shadow_rgba": "rgba(0, 0, 0, 18)",
}

FONT_CANDIDATES = ("Segoe UI", "Inter", "Segoe UI Variable Text")
MONO_FONT_FAMILY = "Cascadia Mono"


def resolve_font_family() -> str:
    available = set(QFontDatabase.families())
    for family in FONT_CANDIDATES:
        if family in available:
            return family
    return "Segoe UI"


def get_app_font() -> QFont:
    font = QFont(resolve_font_family())
    font.setPixelSize(12)
    font.setWeight(QFont.Weight.Normal)
    return font


def apply_card_shadow(widget: QWidget) -> None:
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(8)
    effect.setOffset(0, 1)
    effect.setColor(QColor(0, 0, 0, 16))
    widget.setGraphicsEffect(effect)


def wrap_empty_state(label: QLabel) -> QWidget:
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    label.setMinimumHeight(40)

    outer = QWidget()
    outer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    outer_lay = QVBoxLayout(outer)
    outer_lay.setContentsMargins(32, 56, 32, 32)
    outer_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

    card = QFrame()
    card.setProperty("emptyCard", "true")
    card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    card.setFixedWidth(520)
    card.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Maximum)
    c_lay = QVBoxLayout(card)
    c_lay.setContentsMargins(24, 20, 24, 20)
    c_lay.addWidget(label)
    outer_lay.addWidget(card)
    return outer


def build_stylesheet(font_family: str | None = None, check_icon_url: str = "") -> str:
    """Generate the authentic Fluxicon Disco 4.2.x brushed-silver & cobalt-blue Qt stylesheet."""
    ff = font_family or "Segoe UI"
    c = COLORS
    checked_img_rule = f'image: url("{check_icon_url}");' if check_icon_url else ""
    return f"""
QWidget {{
    font-family: "{ff}", "Segoe UI", sans-serif;
    font-size: 12px;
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
    background-color: #EFEFEF;
    color: #1E1E1E;
    border: 1px solid #888888;
    border-radius: 4px;
    padding: 5px 8px;
    font-size: 11.5px;
}}

/* ---- AUTHENTIC FLUXICON DISCO BRUSHED-SILVER TOP HEADER BAR ---- */
QFrame#discoHeader {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 {c['chrome_top']}, stop:0.55 {c['chrome_mid']}, stop:1 {c['chrome_bot']});
    border-bottom: 1px solid {c['chrome_border']};
}}

QLabel#discoBrand {{
    color: #7D7D7D;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: -0.3px;
    background: transparent;
}}

QLabel#discoDatasetPill {{
    color: #2A2A2A;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #FFFFFF, stop:1 #EFEFEF);
    border: 1px solid #8E8E8E;
    border-radius: 3px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 500;
}}

QPushButton[discoTab="true"] {{
    background: transparent;
    border: 1px solid transparent;
    border-bottom: none;
    border-top-left-radius: 3px;
    border-top-right-radius: 3px;
    padding: 0px 18px;
    min-height: 36px;
    max-height: 36px;
    color: #424242;
    font-size: 13px;
    font-weight: 500;
}}

QPushButton[discoTab="true"]:hover {{
    background-color: rgba(255, 255, 255, 0.38);
    color: #1A1A1A;
}}

QPushButton[discoTab="true"]:checked {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #FAFAFA, stop:1 #F0F0F0);
    border: 1px solid #9A9A9A;
    border-bottom: 1px solid #F0F0F0;
    color: #1F1F1F;
    font-weight: 600;
}}

QPushButton[chromeIconBtn="true"] {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 4px 8px;
    min-height: 30px;
    max-height: 32px;
    color: #3D3D3D;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton[chromeIconBtn="true"]:hover {{
    background: rgba(255, 255, 255, 0.45);
    border: 1px solid #A4A4A4;
}}

/* ---- FLUXICON DISCO BOTTOM GRAY ACTION BAR & VERSION STRIP ---- */
QFrame#discoBottomBar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 {c['footer_top']}, stop:1 {c['footer_bot']});
    border-top: 1px solid #595959;
}}

QPushButton[footerBtn="true"] {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 2px 10px;
    min-height: 34px;
    max-height: 36px;
    color: #F2F2F2;
    font-size: 11px;
    font-weight: 500;
}}

QPushButton[footerBtn="true"]:hover {{
    background: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(255, 255, 255, 0.22);
}}

QPushButton[footerBtn="true"]:disabled {{
    color: #A8A8A8;
}}

QFrame#discoVersionStrip {{
    background-color: {c['version_bar']};
    border-top: 1px solid #A8A8A8;
}}

QFrame#discoVersionStrip QLabel {{
    color: #555555;
    font-size: 11px;
}}

/* ---- WORKSPACE PANELS & DISCO SUB-BARS ---- */
QFrame#appShell, QWidget#contentArea, QStackedWidget#pageStack {{
    background-color: {c['bg_shell']};
    border: none;
}}

QFrame#discoSubHeader {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #F3F3F3, stop:1 #E4E4E4);
    border-bottom: 1px solid #B8B8B8;
}}

QFrame#discoInspector {{
    background-color: #E2E2E2;
    border-left: 1px solid #B2B2B2;
}}

QFrame#discoLeftSidebar {{
    background-color: #E4E4E4;
    border-right: 1px solid #B8B8B8;
}}

QFrame#inspectorSectionHdr {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #F2F2F2, stop:1 #DFDFDF);
    border-top: 1px solid #BDBDBD;
    border-bottom: 1px solid #BDBDBD;
}}

QLabel[role="inspectorHeading"] {{
    color: #3A3A3A;
    font-size: 11.5px;
    font-weight: 700;
    background: transparent;
}}

/* Disco Left Navigation List Item (Statistics views / Variants / Cases) */
QPushButton[discoListItem="true"] {{
    background-color: #FFFFFF;
    border: none;
    border-bottom: 1px solid #D8D8D8;
    border-radius: 0px;
    padding: 8px 12px;
    min-height: 46px;
    max-height: 52px;
    text-align: left;
    color: #2A2A2A;
    font-size: 12.5px;
    font-weight: 600;
}}

QPushButton[discoListItem="true"]:hover {{
    background-color: #EDF3FA;
}}

QPushButton[discoListItem="true"]:checked {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #4380C8, stop:1 {c['disco_blue']});
    color: #FFFFFF;
    border-bottom: 1px solid #2A5B94;
}}

/* Disco Dark Pill Selector (e.g., Case duration / Frequency / Graph | Table) */
QPushButton[discoPill="true"] {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #DEDEDE, stop:1 #C9C9C9);
    border: 1px solid #A8A8A8;
    border-radius: 11px;
    padding: 2px 12px;
    min-height: 22px;
    max-height: 24px;
    color: #3A3A3A;
    font-size: 11px;
    font-weight: 600;
    text-align: left;
}}

QPushButton[discoPill="true"]:hover {{
    background: #D6D6D6;
}}

QPushButton[discoPill="true"]:checked {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #4A4A4A, stop:1 #2B2B2B);
    border: 1px solid #1E1E1E;
    color: #FFFFFF;
}}

/* Disco Dark Segmented Switch (Graph | Table, Cases | Variants, All | First | Last) */
QPushButton[discoSeg="left"], QPushButton[discoSeg="middle"], QPushButton[discoSeg="right"] {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #F6F6F6, stop:1 #DCDCDC);
    border: 1px solid #9E9E9E;
    padding: 2px 14px;
    min-height: 24px;
    max-height: 25px;
    color: #333333;
    font-size: 11.5px;
    font-weight: 600;
}}

QPushButton[discoSeg="left"] {{
    border-top-left-radius: 4px;
    border-bottom-left-radius: 4px;
}}

QPushButton[discoSeg="middle"] {{
    border-left: none;
    border-radius: 0px;
}}

QPushButton[discoSeg="right"] {{
    border-left: none;
    border-top-right-radius: 4px;
    border-bottom-right-radius: 4px;
}}

QPushButton[discoSeg="left"]:checked, QPushButton[discoSeg="middle"]:checked, QPushButton[discoSeg="right"]:checked {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #4C4C4C, stop:1 #2F2F2F);
    border-color: #242424;
    color: #FFFFFF;
}}

/* ---- STANDARD BUTTONS ---- */
QPushButton {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #FAFAFA, stop:1 #E3E3E3);
    border: 1px solid #A8A8A8;
    border-radius: 4px;
    padding: 0px 12px;
    min-height: 28px;
    max-height: 32px;
    color: {c['text_primary']};
    font-size: 12px;
    font-weight: 600;
}}

QPushButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #FFFFFF, stop:1 #ECECEC);
    border-color: #888888;
}}

QPushButton:pressed {{
    background: #D8D8D8;
}}

QPushButton:disabled {{
    background: #EAEAEA;
    border-color: #CCCCCC;
    color: #9A9A9A;
}}

QPushButton[primary="true"], QPushButton[discoAccent="true"] {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #4A88D0, stop:1 {c['disco_blue']});
    border: 1px solid #26538A;
    color: #FFFFFF;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton[primary="true"]:hover, QPushButton[discoAccent="true"]:hover {{
    background: {c['disco_blue_hover']};
}}

QPushButton[link="true"] {{
    background: transparent;
    border: none;
    border-radius: 3px;
    padding: 2px 6px;
    min-height: 20px;
    max-height: 24px;
    color: {c['disco_blue']};
    font-size: 11.5px;
    font-weight: 600;
    text-decoration: underline;
}}

/* ---- LEGACY SEGMENTED TRACK ---- */
QFrame#segTrack {{
    background-color: #D4D4D4;
    border: 1px solid #A8A8A8;
    border-radius: 5px;
}}

QPushButton[segment="left"], QPushButton[segment="middle"], QPushButton[segment="right"] {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 0px 10px;
    min-height: 26px;
    max-height: 26px;
    color: #444444;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton[segment="left"]:checked, QPushButton[segment="middle"]:checked, QPushButton[segment="right"]:checked {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #4C4C4C, stop:1 #2F2F2F);
    border: 1px solid #222222;
    color: #FFFFFF;
}}

/* ---- INPUTS & SLIDERS (DISCO METALLIC KNOB SLIDERS!) ---- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: #FFFFFF;
    border: 1px solid #A8A8A8;
    border-radius: 4px;
    padding: 0px 8px;
    min-height: 26px;
    max-height: 28px;
    font-size: 12px;
    color: {c['text_primary']};
}}

QLineEdit[discoSearch="true"] {{
    border-radius: 12px;
    padding: 0px 12px;
    background-color: #FFFFFF;
    border: 1px solid #B0B0B0;
}}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {c['disco_blue']};
}}

QSlider::groove:horizontal {{
    border: 1px solid #9A9A9A;
    height: 4px;
    background: #C4C4C4;
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #F4F4F4, stop:1 #B8B8B8);
    border: 1px solid #6E6E6E;
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 7px;
}}

QSlider::groove:vertical {{
    border: 1px solid #9A9A9A;
    width: 4px;
    background: #C4C4C4;
    border-radius: 2px;
}}

QSlider::handle:vertical {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #F4F4F4, stop:1 #B8B8B8);
    border: 1px solid #6E6E6E;
    height: 14px;
    width: 14px;
    margin: 0 -6px;
    border-radius: 7px;
}}

QTextEdit {{
    background-color: #FFFFFF;
    border: 1px solid #B4B4B4;
    border-radius: 4px;
    padding: 6px 8px;
    font-family: "{MONO_FONT_FAMILY}", "Consolas", monospace;
    font-size: 11.5px;
    color: {c['text_primary']};
}}

/* ---- TYPOGRAPHY ROLES ---- */
QLabel[role="pageTitle"] {{
    font-size: 16px;
    font-weight: 700;
    color: {c['text_primary']};
}}

QLabel[role="pageDesc"] {{
    font-size: 12px;
    color: {c['text_secondary']};
}}

QLabel[role="sectionTitle"] {{
    font-size: 12px;
    font-weight: 700;
    color: {c['text_primary']};
}}

QLabel[role="muted"] {{
    color: {c['text_secondary']};
    font-size: 11.5px;
}}

QLabel[role="metaMuted"] {{
    color: {c['text_muted']};
    font-size: 11px;
}}

QLabel[role="answerValue"], QLabel[role="metricValue"] {{
    font-size: 18px;
    font-weight: 700;
    color: {c['text_primary']};
}}

QLabel[role="mono"] {{
    font-family: "{MONO_FONT_FAMILY}", "Consolas", monospace;
    font-size: 11.5px;
}}

QLabel[role="kpiKey"] {{
    color: #5C5C5C;
    font-size: 11px;
    background: transparent;
}}

QLabel[role="kpiVal"] {{
    color: #1F1F1F;
    font-size: 13px;
    font-weight: 600;
    background: transparent;
}}

QLabel[role="error"] {{
    color: {c['danger']};
    background-color: {c['danger_tint']};
    border: 1px solid {c['danger']};
    border-radius: 4px;
    padding: 8px 10px;
    font-size: 12px;
    font-weight: 600;
}}

QLabel[role="warning"] {{
    color: {c['warning']};
    background-color: {c['warning_tint']};
    border: 1px solid #D4A373;
    border-radius: 4px;
    padding: 7px 10px;
    font-size: 11.5px;
}}

QLabel[role="explorationBadge"] {{
    color: {c['warning']};
    background-color: {c['warning_tint']};
    border: 1px solid rgba(200, 106, 20, 0.4);
    border-radius: 4px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 700;
}}

QLabel[role="subsetBadge"] {{
    color: {c['disco_blue']};
    background-color: {c['info_tint']};
    border: 1px solid rgba(56, 114, 184, 0.4);
    border-radius: 4px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 700;
}}

QLabel[role="statusSound"] {{
    color: #FFFFFF;
    background-color: {c['success']};
    border-radius: 4px;
    padding: 2px 9px;
    font-size: 11.5px;
    font-weight: 700;
}}

QLabel[role="statusNotSound"] {{
    color: #FFFFFF;
    background-color: {c['danger']};
    border-radius: 4px;
    padding: 2px 9px;
    font-size: 11.5px;
    font-weight: 700;
}}

QLabel[role="statusNA"] {{
    color: #FFFFFF;
    background-color: {c['warning']};
    border-radius: 4px;
    padding: 2px 9px;
    font-size: 11.5px;
    font-weight: 700;
}}

QLabel[role="countPill"] {{
    color: #333333;
    background-color: #DCDCDC;
    border: 1px solid #B5B5B5;
    border-radius: 4px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 600;
}}

QLabel[role="notesBox"] {{
    background-color: #F7F7F7;
    border: 1px solid #C8C8C8;
    border-radius: 4px;
    padding: 7px 9px;
    font-size: 11.5px;
    color: #3A3A3A;
}}

QLabel[role="feedbackSuccess"] {{
    color: {c['success']};
    background-color: {c['success_tint']};
    border: 1px solid rgba(30, 135, 81, 0.35);
    border-radius: 4px;
    padding: 9px 12px;
    font-size: 12px;
    font-weight: 600;
}}

QLabel[role="feedbackError"] {{
    color: {c['danger']};
    background-color: {c['danger_tint']};
    border: 1px solid rgba(200, 50, 59, 0.35);
    border-radius: 4px;
    padding: 9px 12px;
    font-size: 12px;
    font-weight: 600;
}}

/* ---- CARDS & SURFACES ---- */
QFrame[card="true"], QFrame[tableCard="true"] {{
    background-color: #FFFFFF;
    border: 1px solid #BFBFBF;
    border-radius: 4px;
}}

QFrame[emptyCard="true"] {{
    background-color: #FFFFFF;
    border: 1px solid #B4B4B4;
    border-top: 3px solid {c['disco_blue']};
    border-radius: 5px;
}}

QFrame[surface="true"], QWidget[surface="true"] {{
    background-color: {c['bg_shell']};
}}

QFrame#dropZone {{
    background-color: #F9F9F9;
    border: 2px dashed #A8A8A8;
    border-radius: 6px;
}}

QFrame#dropZone[dragActive="true"] {{
    border: 2px dashed {c['disco_blue']};
    background-color: #EDF4FC;
}}

QFrame#paramPanel {{
    background-color: #F2F2F2;
    border: 1px solid #C0C0C0;
    border-radius: 4px;
}}

QFrame[divider="h"] {{
    background-color: #D2D2D2;
    max-height: 1px;
    min-height: 1px;
}}

QFrame[questionCard="true"] {{
    background-color: #FFFFFF;
    border: 1px solid #D0D0D0;
    border-radius: 4px;
}}

QFrame[questionCard="true"]:hover {{
    background-color: #EDF3FA;
}}

QFrame[questionCard="true"][selected="true"] {{
    background-color: {c['disco_blue_light']};
    border: 1px solid {c['disco_blue']};
}}

QFrame[questionCard="true"] QLabel {{
    background: transparent;
}}

/* ---- TABLES (AUTHENTIC FLUXICON DISCO TABLE CHROME) ---- */
QTableView {{
    background-color: #FFFFFF;
    alternate-background-color: #F4F6FA;
    border: none;
    gridline-color: transparent;
    selection-background-color: {c['disco_blue']};
    selection-color: #FFFFFF;
    outline: none;
}}

QTableView::item {{
    padding: 0px 8px;
}}

QTableView::item:selected {{
    background-color: {c['disco_blue']};
    color: #FFFFFF;
}}

QHeaderView {{
    background-color: transparent;
    border: none;
}}

QHeaderView::section {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #F4F4F4, stop:1 #D8D8D8);
    color: #333333;
    font-size: 11.5px;
    font-weight: 600;
    padding: 5px 8px;
    border: none;
    border-bottom: 1px solid #A8A8A8;
    border-right: 1px solid #C2C2C2;
}}

QSplitter::handle {{
    background-color: #BDBDBD;
}}

QSplitter::handle:horizontal {{
    width: 2px;
}}

QSplitter::handle:vertical {{
    height: 2px;
}}

QProgressBar {{
    border: 1px solid #A8A8A8;
    background-color: #E2E2E2;
    border-radius: 3px;
    max-height: 7px;
    min-height: 7px;
    text-align: center;
}}

QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #2E64A4, stop:1 #5B92D6);
    border-radius: 2px;
}}

QCheckBox {{
    spacing: 7px;
    font-size: 12px;
    color: {c['text_primary']};
}}

QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 3px;
}}

QCheckBox::indicator:unchecked {{
    border: 1px solid #969696;
    background-color: #FFFFFF;
}}

QCheckBox::indicator:checked {{
    border: 1px solid {c['disco_blue']};
    background-color: {c['disco_blue']};
    {checked_img_rule}
}}
"""


STYLESHEET = build_stylesheet()
