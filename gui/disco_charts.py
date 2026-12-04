"""Native QPainter Fluxicon Disco charts: Glossy Black Histogram/Pareto/Timeline + Vertical Case Flowchart."""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np
import pandas as pd
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from core.models import format_float_id, format_int_id


class DiscoBlackChartWidget(QWidget):
    """Fluxicon Disco glossy black rounded chart supporting Histogram, Pareto+Cumulative, and Timeline Area."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(188)
        self.setMaximumHeight(220)
        self.setMouseTracking(True)

        self._mode: str = "histogram"  # "histogram" | "pareto" | "timeline"
        self._x_label: str = ""
        self._y_label: str = ""
        self._labels: list[str] = []
        self._values: list[float] = []
        self._cum_pcts: list[float] = []
        self._highlight_band: tuple[float, float] | None = None  # normalized [0..1, 0..1] for Cases red band
        self._hover_idx: int = -1

    def set_histogram(
        self,
        labels: Sequence[str],
        values: Sequence[float],
        x_label: str = "",
        y_label: str = "Number of cases",
    ) -> None:
        self._mode = "histogram"
        self._labels = [str(x) for x in labels]
        self._values = [float(v) for v in values]
        self._cum_pcts = []
        self._highlight_band = None
        self._x_label = x_label
        self._y_label = y_label
        self._hover_idx = -1
        self.update()

    def set_pareto(
        self,
        labels: Sequence[str],
        values: Sequence[float],
        x_label: str = "Activities",
        y_label: str = "Frequency",
    ) -> None:
        self._mode = "pareto"
        self._labels = [str(x) for x in labels]
        self._values = [float(v) for v in values]
        total = sum(self._values)
        running = 0.0
        self._cum_pcts = []
        for v in self._values:
            running += v
            self._cum_pcts.append((running / total * 100.0) if total > 0 else 0.0)
        self._highlight_band = None
        self._x_label = x_label
        self._y_label = y_label
        self._hover_idx = -1
        self.update()

    def set_timeline_area(
        self,
        labels: Sequence[str],
        values: Sequence[float],
        highlight_band: tuple[float, float] | None = None,
        x_label: str = "",
        y_label: str = "",
    ) -> None:
        self._mode = "timeline"
        self._labels = [str(x) for x in labels]
        self._values = [float(v) for v in values]
        self._cum_pcts = []
        self._highlight_band = highlight_band
        self._x_label = x_label
        self._y_label = y_label
        self._hover_idx = -1
        self.update()

    def _plot_rect(self) -> QRectF:
        left = 32.0 if self._y_label else 14.0
        bottom = 24.0 if self._x_label else 12.0
        return QRectF(left, 14.0, max(20.0, self.width() - left - 18.0), max(20.0, self.height() - 14.0 - bottom))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self._values:
            return
        pr = self._plot_rect()
        px = event.position().x()
        if pr.left() <= px <= pr.right():
            n = len(self._values)
            idx = int((px - pr.left()) / max(1.0, pr.width()) * n)
            idx = max(0, min(n - 1, idx))
            if idx != self._hover_idx:
                self._hover_idx = idx
                self.update()
        else:
            if self._hover_idx != -1:
                self._hover_idx = -1
                self.update()

    def leaveEvent(self, event) -> None:
        if self._hover_idx != -1:
            self._hover_idx = -1
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        w, h = float(self.width()), float(self.height())

        # 1. Glossy black rounded container (signature Fluxicon Disco chart frame)
        bg_grad = QLinearGradient(0, 0, 0, h)
        bg_grad.setColorAt(0.0, QColor("#242424"))
        bg_grad.setColorAt(0.18, QColor("#141414"))
        bg_grad.setColorAt(1.0, QColor("#070707"))
        bg_path = QPainterPath()
        bg_path.addRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 8.0, 8.0)
        painter.fillPath(bg_path, QBrush(bg_grad))
        painter.setPen(QPen(QColor("#3A3A3A"), 1.0))
        painter.drawPath(bg_path)

        pr = self._plot_rect()

        # Subtle axis lines
        axis_pen = QPen(QColor("#525252"), 1.0)
        painter.setPen(axis_pen)
        painter.drawLine(QPointF(pr.left(), pr.top()), QPointF(pr.left(), pr.bottom()))
        painter.drawLine(QPointF(pr.left(), pr.bottom()), QPointF(pr.right(), pr.bottom()))

        # Axis captions
        lbl_font = QFont("Segoe UI")
        lbl_font.setPixelSize(10)
        painter.setFont(lbl_font)
        painter.setPen(QColor("#A8A8A8"))
        if self._x_label:
            painter.drawText(
                QRectF(pr.left(), pr.bottom() + 4.0, pr.width(), 16.0),
                Qt.AlignmentFlag.AlignCenter,
                self._x_label,
            )
        if self._y_label:
            painter.save()
            painter.translate(14.0, pr.center().y())
            painter.rotate(-90.0)
            painter.drawText(
                QRectF(-pr.height() / 2.0, -8.0, pr.height(), 16.0),
                Qt.AlignmentFlag.AlignCenter,
                self._y_label,
            )
            painter.restore()

        if not self._values:
            painter.setPen(QColor("#808080"))
            painter.drawText(pr, Qt.AlignmentFlag.AlignCenter, "Belum ada data")
            painter.end()
            return

        n = len(self._values)
        max_v = max(self._values) if max(self._values) > 0 else 1.0

        # 2. Draw Mode-Specific Series
        if self._mode == "timeline":
            # Smooth blue area chart (Disco 'Active cases over time')
            area_grad = QLinearGradient(0, pr.top(), 0, pr.bottom())
            area_grad.setColorAt(0.0, QColor("#3D7AC4"))
            area_grad.setColorAt(0.65, QColor("#214B82"))
            area_grad.setColorAt(1.0, QColor("#0F2747"))

            poly = QPolygonF()
            poly.append(QPointF(pr.left(), pr.bottom()))
            pts: list[QPointF] = []
            for i, v in enumerate(self._values):
                x = pr.left() + (i / max(1, n - 1)) * pr.width() if n > 1 else pr.center().x()
                y = pr.bottom() - (v / max_v) * (pr.height() - 6.0)
                pt = QPointF(x, y)
                pts.append(pt)
                poly.append(pt)
            poly.append(QPointF(pr.right(), pr.bottom()))

            painter.setBrush(QBrush(area_grad))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(poly)

            # Crisp top contour line
            if len(pts) >= 2:
                contour = QPainterPath(pts[0])
                for pt in pts[1:]:
                    contour.lineTo(pt)
                painter.setPen(QPen(QColor("#5C9CE6"), 1.5))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(contour)

            # Optional red highlight band for currently selected Case (Screenshot 1 & 7!)
            if self._highlight_band is not None:
                b0, b1 = self._highlight_band
                x0 = pr.left() + max(0.0, min(1.0, b0)) * pr.width()
                x1 = pr.left() + max(0.0, min(1.0, b1)) * pr.width()
                if x1 - x0 < 5.0:
                    x1 = min(pr.right(), x0 + 5.0)
                band_rect = QRectF(x0, pr.top(), x1 - x0, pr.height())
                painter.fillRect(band_rect, QColor(215, 42, 42, 95))
                painter.setPen(QPen(QColor(235, 75, 75, 200), 1.2))
                painter.drawLine(QPointF(x0, pr.top()), QPointF(x0, pr.bottom()))
                painter.drawLine(QPointF(x1, pr.top()), QPointF(x1, pr.bottom()))

        else:
            # Blue gradient bars (Histogram or Pareto)
            bar_w = pr.width() / max(1, n)
            bar_grad = QLinearGradient(0, pr.top(), 0, pr.bottom())
            bar_grad.setColorAt(0.0, QColor("#4A8AD4"))
            bar_grad.setColorAt(1.0, QColor("#1F4980"))

            bar_scale = 0.42 if self._mode == "pareto" else 0.94
            for i, v in enumerate(self._values):
                bx = pr.left() + i * bar_w
                bh = (v / max_v) * (pr.height() * bar_scale)
                gap = 1.0 if bar_w > 4.0 else 0.0
                r = QRectF(bx + gap * 0.5, pr.bottom() - bh, max(1.0, bar_w - gap), bh)
                if i == self._hover_idx:
                    painter.fillRect(r, QColor("#67A8F0"))
                else:
                    painter.fillRect(r, bar_grad)

            # Yellow cumulative Pareto curve (Screenshots 3, 4, 5!)
            if self._mode == "pareto" and self._cum_pcts:
                curve_pts: list[QPointF] = []
                grid_pen = QPen(QColor(255, 255, 255, 26), 1.0)
                for i, pct in enumerate(self._cum_pcts):
                    cx = pr.left() + (i + 0.5) * bar_w
                    cy = pr.bottom() - (pct / 100.0) * (pr.height() - 10.0)
                    curve_pts.append(QPointF(cx, cy))
                    if n <= 32:
                        painter.setPen(grid_pen)
                        painter.drawLine(QPointF(cx, cy), QPointF(cx, pr.bottom()))

                if len(curve_pts) >= 2:
                    c_path = QPainterPath(curve_pts[0])
                    for pt in curve_pts[1:]:
                        c_path.lineTo(pt)
                    painter.setPen(QPen(QColor("#DFC478"), 1.6))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawPath(c_path)

                painter.setBrush(QBrush(QColor("#F3DDA0")))
                painter.setPen(QPen(QColor("#202020"), 0.8))
                for i, pt in enumerate(curve_pts):
                    rad = 3.6 if i == self._hover_idx else 2.2
                    painter.drawEllipse(pt, rad, rad)

        # 3. Interactive Disco-style light gray callout tooltip on hover
        if 0 <= self._hover_idx < n:
            lbl = self._labels[self._hover_idx]
            val = self._values[self._hover_idx]
            val_str = format_int_id(int(round(val))) if abs(val - round(val)) < 1e-6 else format_float_id(val, 2)
            lines = [lbl, f"Value: {val_str}"]
            if self._mode == "pareto" and self._hover_idx < len(self._cum_pcts):
                lines.append(f"Cumulative: {format_float_id(self._cum_pcts[self._hover_idx], 2)}%")
            tip_text = "\n".join(lines)

            tip_font = QFont("Segoe UI")
            tip_font.setPixelSize(11)
            painter.setFont(tip_font)
            fm = painter.fontMetrics()
            tw = max(fm.horizontalAdvance(ln) for ln in lines) + 16
            th = len(lines) * (fm.height() + 2) + 10

            cx = pr.left() + (self._hover_idx + 0.5) * (pr.width() / max(1, n))
            tx = max(pr.left() + 4, min(pr.right() - tw - 4, cx - tw / 2.0))
            ty = pr.top() + 8.0
            tip_rect = QRectF(tx, ty, tw, th)
            painter.setBrush(QBrush(QColor(238, 238, 238, 238)))
            painter.setPen(QPen(QColor("#888888"), 1.0))
            painter.drawRoundedRect(tip_rect, 4.0, 4.0)
            painter.setPen(QColor("#1A1A1A"))
            painter.drawText(
                tip_rect.adjusted(8, 4, -8, -4),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                tip_text,
            )

        painter.end()


def _format_step_duration(seconds: float) -> str:
    sec = max(0.0, float(seconds))
    if sec < 1.0:
        return "instant"
    if sec < 60.0:
        return f"{int(round(sec))} secs"
    if sec < 3600.0:
        mins = int(sec // 60)
        rem_s = int(round(sec % 60))
        return f"{mins} mins" if rem_s == 0 else f"{mins} mins, {rem_s} secs"
    if sec < 86400.0:
        hrs = int(sec // 3600)
        mins = int(round((sec % 3600) / 60))
        return f"{hrs} hours, {mins} mins" if mins > 0 else f"{hrs} hours"
    days = int(sec // 86400)
    hrs = int(round((sec % 86400) / 3600))
    return f"{days} days, {hrs} hours" if hrs > 0 else f"{days} days"


class _CaseFlowCanvas(QWidget):
    """Vertical step-by-step Fluxicon Disco Case Graph (numbered blue badge + rounded beige card + arrows)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._events: list[dict] = []
        self._highlight_rows: set[int] = set()
        self.setMinimumWidth(460)

    def set_trace(self, trace_df: pd.DataFrame, highlight_rows: set[int] | None = None) -> None:
        self._highlight_rows = set(highlight_rows) if highlight_rows else set()
        self._events = []
        if trace_df is not None and not trace_df.empty:
            has_res = "org:resource" in trace_df.columns
            has_grp = "org:group" in trace_df.columns
            has_lc = "lifecycle:transition" in trace_df.columns
            ts_list = trace_df["time:timestamp"].tolist()
            act_list = trace_df["concept:name"].astype(str).tolist()
            res_list = (
                trace_df["org:resource"].fillna("").astype(str).tolist()
                if has_res
                else (trace_df["org:group"].fillna("").astype(str).tolist() if has_grp else [""] * len(trace_df))
            )
            lc_list = trace_df["lifecycle:transition"].fillna("").astype(str).tolist() if has_lc else [""] * len(trace_df)

            for i in range(len(trace_df)):
                ts_val = ts_list[i]
                ts_str = ts_val.strftime("%d.%m.%Y %H:%M:%S") if not pd.isna(ts_val) else "—"
                gap_str = ""
                if i > 0 and not pd.isna(ts_val) and not pd.isna(ts_list[i - 1]):
                    gap_str = _format_step_duration((ts_val - ts_list[i - 1]).total_seconds())
                self._events.append(
                    {
                        "num": i + 1,
                        "activity": act_list[i],
                        "timestamp": ts_str,
                        "resource": res_list[i].strip(),
                        "lifecycle": lc_list[i].strip(),
                        "gap_from_prev": gap_str,
                        "highlighted": i in self._highlight_rows,
                    }
                )

        # Compute needed vertical height (cap very long traces gracefully at 120 rendered steps + notice)
        shown = min(len(self._events), 120)
        card_h = 68
        gap_h = 44
        total_h = max(240, 24 + shown * card_h + max(0, shown - 1) * gap_h + (44 if len(self._events) > 120 else 20))
        self.setMinimumHeight(total_h)
        self.resize(self.width(), total_h)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.fillRect(self.rect(), QColor("#FFFFFF"))

        if not self._events:
            painter.setPen(QColor("#7A7A7A"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Pilih case untuk melihat grafik alur event")
            painter.end()
            return

        w = float(self.width())
        card_w = min(460.0, max(280.0, w - 96.0))
        card_h = 68.0
        gap_h = 44.0
        cx = w / 2.0
        card_x = cx - card_w / 2.0
        y = 20.0

        f_title = QFont("Segoe UI")
        f_title.setPixelSize(13)
        f_title.setWeight(QFont.Weight.DemiBold)

        f_sub = QFont("Segoe UI")
        f_sub.setPixelSize(11)

        f_badge = QFont("Segoe UI")
        f_badge.setPixelSize(11)
        f_badge.setWeight(QFont.Weight.Bold)

        shown = min(len(self._events), 120)
        for idx in range(shown):
            ev = self._events[idx]

            # Connecting arrow from previous card + light blue duration pill (Screenshot 1!)
            if idx > 0:
                y_prev_bot = y - gap_h
                arrow_pen = QPen(QColor("#6E6E6E"), 2.2)
                painter.setPen(arrow_pen)
                painter.drawLine(QPointF(cx, y_prev_bot), QPointF(cx, y - 6.0))

                # Arrowhead
                poly = QPolygonF(
                    [
                        QPointF(cx, y),
                        QPointF(cx - 5.5, y - 9.0),
                        QPointF(cx + 5.5, y - 9.0),
                    ]
                )
                painter.setBrush(QBrush(QColor("#5C5C5C")))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawPolygon(poly)

                if ev["gap_from_prev"]:
                    painter.setFont(f_sub)
                    fm = painter.fontMetrics()
                    pill_txt = ev["gap_from_prev"]
                    pw = fm.horizontalAdvance(pill_txt) + 18.0
                    ph = 20.0
                    px = cx + 12.0
                    py = y_prev_bot + (gap_h - ph) / 2.0 - 2.0
                    painter.setBrush(QBrush(QColor("#CBD8EB")))
                    painter.setPen(QPen(QColor("#A9BBD6"), 1.0))
                    painter.drawRoundedRect(QRectF(px, py, pw, ph), 9.0, 9.0)
                    painter.setPen(QColor("#2F486B"))
                    painter.drawText(QRectF(px, py, pw, ph), Qt.AlignmentFlag.AlignCenter, pill_txt)

            # Numbered steel-blue left badge [ 1 ] (exact Fluxicon Disco style!)
            badge_w = 24.0
            badge_h = 24.0
            badge_rect = QRectF(card_x - badge_w - 6.0, y + 10.0, badge_w, badge_h)
            painter.setBrush(QBrush(QColor("#3C658C")))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(badge_rect, 4.0, 4.0)
            painter.setFont(f_badge)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, str(ev["num"]))

            # Warm light-beige rounded activity card (or soft yellow if highlighted by BPIC17 trigger)
            card_rect = QRectF(card_x, y, card_w, card_h)
            c_grad = QLinearGradient(0, y, 0, y + card_h)
            if ev["highlighted"]:
                c_grad.setColorAt(0.0, QColor("#FFF9D6"))
                c_grad.setColorAt(1.0, QColor("#FDEFA8"))
                border_c = QColor("#C69A1A")
            else:
                c_grad.setColorAt(0.0, QColor("#ECEBE5"))
                c_grad.setColorAt(1.0, QColor("#DFDDD5"))
                border_c = QColor("#8F8E87")

            painter.setBrush(QBrush(c_grad))
            painter.setPen(QPen(border_c, 1.2))
            painter.drawRoundedRect(card_rect, 5.0, 5.0)

            # Text lines inside card
            painter.setFont(f_title)
            painter.setPen(QColor("#222222"))
            painter.drawText(
                QRectF(card_x + 12.0, y + 7.0, card_w - 24.0, 20.0),
                Qt.AlignmentFlag.AlignCenter,
                ev["activity"],
            )

            res_part = f" by {ev['resource']}" if ev["resource"] else ""
            line2 = f"at {ev['timestamp']}{res_part}"
            painter.setFont(f_sub)
            painter.setPen(QColor("#4E4E4E"))
            painter.drawText(
                QRectF(card_x + 12.0, y + 29.0, card_w - 24.0, 16.0),
                Qt.AlignmentFlag.AlignCenter,
                line2,
            )

            lc_part = f"lifecycle: {ev['lifecycle']}" if ev["lifecycle"] else "event recorded"
            painter.setPen(QColor("#6E6E6E"))
            painter.drawText(
                QRectF(card_x + 12.0, y + 46.0, card_w - 24.0, 15.0),
                Qt.AlignmentFlag.AlignCenter,
                lc_part,
            )

            y += card_h + gap_h

        if len(self._events) > shown:
            painter.setFont(f_sub)
            painter.setPen(QColor("#666666"))
            painter.drawText(
                QRectF(20.0, y - gap_h + 12.0, w - 40.0, 24.0),
                Qt.AlignmentFlag.AlignCenter,
                f"… +{len(self._events) - shown} event lainnya (buka tab 'Table' untuk melihat seluruh baris)",
            )

        painter.end()


class DiscoCaseFlowView(QScrollArea):
    """Scrollable container hosting the Fluxicon Disco vertical step-by-step case graph."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("QScrollArea { background: #FFFFFF; border: none; }")
        self._canvas = _CaseFlowCanvas(self)
        self.setWidget(self._canvas)

    def set_trace(self, trace_df: pd.DataFrame, highlight_rows: set[int] | None = None) -> None:
        self._canvas.set_trace(trace_df, highlight_rows=highlight_rows)
        self.verticalScrollBar().setValue(0)
