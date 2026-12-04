"""Inline SVG line icons rendered via QtSvg for sidebar navigation."""

from __future__ import annotations

import os
import tempfile

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from gui.style import COLORS

_SVG_PATHS: dict[str, str] = {
    "data": (
        '<path d="M2 4.5A1.5 1.5 0 0 1 3.5 3h2.6a1.5 1.5 0 0 1 1.15.54l.6.72c.29.35.72.54 1.17.54H12.5'
        'A1.5 1.5 0 0 1 14 6.3v5.2A1.5 1.5 0 0 1 12.5 13h-9A1.5 1.5 0 0 1 2 11.5v-7Z"/>'
    ),
    "ringkasan": (
        '<line x1="3.5" y1="13" x2="3.5" y2="8.5"/>'
        '<line x1="8" y1="13" x2="8" y2="3.5"/>'
        '<line x1="12.5" y1="13" x2="12.5" y2="6.5"/>'
    ),
    "discovery": (
        '<circle cx="3.2" cy="8" r="1.8"/>'
        '<rect x="6.5" y="2.5" width="3.2" height="3.2" rx="0.7"/>'
        '<rect x="6.5" y="10.3" width="3.2" height="3.2" rx="0.7"/>'
        '<circle cx="12.8" cy="8" r="1.8"/>'
        '<path d="M4.8 7.1L6.5 4.6"/>'
        '<path d="M4.8 8.9L6.5 11.4"/>'
        '<path d="M9.7 4.6L11.2 7.1"/>'
        '<path d="M9.7 11.4L11.2 8.9"/>'
    ),
    "soal": (
        '<polyline points="2.2 4.6 3.5 5.9 5.8 3.4"/>'
        '<line x1="8" y1="4.8" x2="13.8" y2="4.8"/>'
        '<polyline points="2.2 10.6 3.5 11.9 5.8 9.4"/>'
        '<line x1="8" y1="10.8" x2="13.8" y2="10.8"/>'
    ),
    "kasus": (
        '<circle cx="7.2" cy="7.2" r="4.5"/>'
        '<line x1="10.6" y1="10.6" x2="13.8" y2="13.8"/>'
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
}


def _render_svg_pixmap(name: str, color: str, size: int = 16, dpr: int = 2) -> QPixmap:
    inner = _SVG_PATHS[name]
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


def make_nav_icon(name: str, size: int = 16) -> QIcon:
    """Create a stateful QIcon (normal=text_secondary, active/checked=text_primary)."""
    icon = QIcon()
    normal_pm = _render_svg_pixmap(name, COLORS["text_secondary"], size=size)
    active_pm = _render_svg_pixmap(name, COLORS["text_primary"], size=size)
    icon.addPixmap(normal_pm, QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(active_pm, QIcon.Mode.Normal, QIcon.State.On)
    icon.addPixmap(active_pm, QIcon.Mode.Active, QIcon.State.On)
    icon.addPixmap(normal_pm, QIcon.Mode.Active, QIcon.State.Off)
    return icon


_CHECKMARK_PATH: str | None = None


def get_checkbox_check_icon_url() -> str:
    """Render a crisp white SVG checkmark PNG to temp dir once and return QSS-safe path."""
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

    out_path = os.path.join(tempfile.gettempdir(), "bpic17_checkbox_check_v1.png")
    pm.save(out_path, "PNG")
    _CHECKMARK_PATH = out_path
    return out_path.replace("\\", "/")

