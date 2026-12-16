"""Inline SVG icons rendered via QtSvg matching Fluxicon Disco 4.2.x chrome & sidebars."""

from __future__ import annotations

import os
import tempfile

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from gui.style import COLORS

_SVG_PATHS: dict[str, str] = {
    "overview": (
        '<circle cx="8" cy="8" r="5.8"/>'
        '<ellipse cx="8" cy="8" rx="2.7" ry="5.8"/>'
        '<line x1="2.4" y1="8" x2="13.6" y2="8"/>'
        '<line x1="3.4" y1="5" x2="12.6" y2="5"/>'
        '<line x1="3.4" y1="11" x2="12.6" y2="11"/>'
    ),
    "activity": (
        '<rect x="2.2" y="3.5" width="11.6" height="9" rx="1.2"/>'
        '<polyline points="2.5 4.2 8 8.6 13.5 4.2"/>'
    ),
    "resource": (
        '<circle cx="5.8" cy="5.2" r="2.1"/>'
        '<path d="M2.2 12.8c0-2 1.6-3.3 3.6-3.3s3.6 1.3 3.6 3.3"/>'
        '<circle cx="11.2" cy="5.8" r="1.7"/>'
        '<path d="M9.6 9.8c1.6.2 3.2 1.3 3.2 3"/>'
    ),
    "variant": (
        '<polygon points="8 2.2 9.8 5.8 13.8 6.4 10.9 9.2 11.6 13.2 8 11.3 4.4 13.2 5.1 9.2 2.2 6.4 6.2 5.8"/>'
    ),
    "case": (
        '<rect x="2.2" y="4.8" width="11.6" height="8.2" rx="1.2"/>'
        '<path d="M5.6 4.8V3.5A1.2 1.2 0 0 1 6.8 2.3h2.4a1.2 1.2 0 0 1 1.2 1.2v1.3"/>'
        '<line x1="2.2" y1="8.2" x2="13.8" y2="8.2"/>'
    ),
    "discovery": (
        '<circle cx="3.2" cy="8" r="1.8"/>'
        '<rect x="6.5" y="2.5" width="3.2" height="3.2" rx="0.6"/>'
        '<rect x="6.5" y="10.3" width="3.2" height="3.2" rx="0.6"/>'
        '<circle cx="12.8" cy="8" r="1.8"/>'
        '<path d="M4.8 7.1L6.5 4.6"/>'
        '<path d="M4.8 8.9L6.5 11.4"/>'
        '<path d="M9.7 4.6L11.2 7.1"/>'
        '<path d="M9.7 11.4L11.2 8.9"/>'
    ),
    "ringkasan": (
        '<rect x="2.2" y="8.2" width="2.6" height="5.3" rx="0.4"/>'
        '<rect x="6.7" y="3.0" width="2.6" height="10.5" rx="0.4"/>'
        '<rect x="11.2" y="5.8" width="2.6" height="7.7" rx="0.4"/>'
    ),
    "kasus": (
        '<rect x="2.2" y="4.8" width="11.6" height="8.2" rx="1.2"/>'
        '<path d="M5.6 4.8V3.5A1.2 1.2 0 0 1 6.8 2.3h2.4a1.2 1.2 0 0 1 1.2 1.2v1.3"/>'
    ),
    "data": (
        '<path d="M2 4.5A1.5 1.5 0 0 1 3.5 3h2.5l1.3 1.5H12.5A1.5 1.5 0 0 1 14 6v5.5A1.5 1.5 0 0 1 12.5 13h-9A1.5 1.5 0 0 1 2 11.5v-7Z"/>'
    ),
    "open_folder": (
        '<path d="M2 4.5A1.5 1.5 0 0 1 3.5 3h2.5l1.3 1.5H12.5A1.5 1.5 0 0 1 14 6v5.5A1.5 1.5 0 0 1 12.5 13h-9A1.5 1.5 0 0 1 2 11.5v-7Z"/>'
    ),
    "soal": (
        '<polyline points="2.2 4.6 3.5 5.9 5.8 3.4"/>'
        '<line x1="8" y1="4.8" x2="13.8" y2="4.8"/>'
        '<polyline points="2.2 10.6 3.5 11.9 5.8 9.4"/>'
        '<line x1="8" y1="10.8" x2="13.8" y2="10.8"/>'
    ),
    "ekspor": (
        '<path d="M8 2.5v7.2"/>'
        '<polyline points="5 7.2 8 10.2 11 7.2"/>'
        '<path d="M2.5 11.2v1.3A1.5 1.5 0 0 0 4 14h8a1.5 1.5 0 0 0 1.5-1.5v-1.3"/>'
    ),
    "tentang": (
        '<circle cx="8" cy="8" r="5.8"/>'
        '<line x1="8" y1="7.4" x2="8" y2="11"/>'
        '<line x1="8" y1="5.1" x2="8.01" y2="5.1"/>'
    ),
    "reset": (
        '<path d="M3.2 8a4.8 4.8 0 1 0 1.3-3.3"/>'
        '<polyline points="3.2 2.6 3.2 5.4 6.0 5.4"/>'
    ),
    "filter": (
        '<polygon points="2.0 3.0 14.0 3.0 9.5 8.3 9.5 13.2 6.5 11.8 6.5 8.3"/>'
    ),
    "compare": (
        '<rect x="2.0" y="2.8" width="12.0" height="10.4" rx="1.1"/>'
        '<line x1="2.0" y1="6.2" x2="14.0" y2="6.2"/>'
        '<line x1="6.2" y1="2.8" x2="6.2" y2="13.2"/>'
        '<line x1="10.1" y1="2.8" x2="10.1" y2="13.2"/>'
    ),
}


def _render_svg_pixmap(name: str, color: str, size: int = 16, dpr: int = 2) -> QPixmap:
    inner = _SVG_PATHS.get(name, _SVG_PATHS["data"])
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 16 16" fill="none" stroke="{color}" stroke-width="1.5" '
        f'stroke-linecap="round" stroke-linejoin="round">{inner}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px_size = size * dpr
    pm = QPixmap(px_size, px_size)
    pm.setDevicePixelRatio(float(dpr))
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pm


def make_nav_icon(name: str, size: int = 16, dark_bar: bool = False) -> QIcon:
    """Create a stateful QIcon for Disco silver bar, dark footer bar, or cobalt-selected sidebar items."""
    icon = QIcon()
    if dark_bar:
        normal_pm = _render_svg_pixmap(name, "#F2F2F2", size=size)
        active_pm = _render_svg_pixmap(name, "#FFFFFF", size=size)
    else:
        normal_pm = _render_svg_pixmap(name, "#4A4A4A", size=size)
        active_pm = _render_svg_pixmap(name, "#FFFFFF", size=size)
    icon.addPixmap(normal_pm, QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(active_pm, QIcon.Mode.Normal, QIcon.State.On)
    icon.addPixmap(active_pm, QIcon.Mode.Active, QIcon.State.On)
    icon.addPixmap(normal_pm, QIcon.Mode.Active, QIcon.State.Off)
    return icon


def make_mono_icon(name: str, color: str = "#4A4A4A", size: int = 16) -> QIcon:
    return QIcon(_render_svg_pixmap(name, color, size=size))


_CHECKMARK_PATH: str | None = None


def get_checkbox_check_icon_url() -> str:
    global _CHECKMARK_PATH
    if _CHECKMARK_PATH and os.path.isfile(_CHECKMARK_PATH):
        return _CHECKMARK_PATH.replace("\\", "/")

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12" '
        f'fill="none" stroke="{COLORS["btn_primary_text"]}" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="2.2 6.3 4.8 8.9 9.8 3.3"/></svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(24, 24)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, 24, 24))
    painter.end()

    out_path = os.path.join(tempfile.gettempdir(), "pm4py_disco_check_v3.png")
    pm.save(out_path, "PNG")
    _CHECKMARK_PATH = out_path
    return out_path.replace("\\", "/")
