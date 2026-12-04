"""F10: Authentic Fluxicon Disco Map Canvas (Pure White Canvas + Top Zoom Slider Bar + Heatmap Petri Net)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGraphicsEllipseItem,
    QGraphicsPathItem,
    QGraphicsPolygonItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from core.petri_vis import PetriGraphLayout, _disco_transition_colors, export_petri_image
from gui.style import COLORS, MONO_FONT_FAMILY, resolve_font_family


class _InteractiveGraphicsView(QGraphicsView):
    """Pure white Fluxicon Disco Map QGraphicsView with smooth zoom & hand pan."""

    zoom_changed = Signal(float)

    def __init__(self, scene: QGraphicsScene, parent=None) -> None:
        super().__init__(scene, parent)
        self._zoom = 1.0
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.SmartViewportUpdate)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setBackgroundBrush(QBrush(QColor("#FFFFFF")))

    @property
    def current_zoom(self) -> float:
        return self._zoom

    def set_zoom(self, factor: float) -> None:
        clamped = max(0.18, min(3.5, factor))
        self.resetTransform()
        self.scale(clamped, clamped)
        self._zoom = clamped
        self.zoom_changed.emit(self._zoom)

    def zoom_by(self, mult: float) -> None:
        self.set_zoom(self._zoom * mult)

    def fit_diagram(self) -> None:
        rect = self.scene().itemsBoundingRect()
        if rect.isEmpty():
            self.set_zoom(1.0)
            return
        padded = rect.adjusted(-32, -28, 32, 28)
        self.resetTransform()
        self.fitInView(padded, Qt.AspectRatioMode.KeepAspectRatio)
        eff = self.transform().m11()
        if eff > 1.35:
            self.set_zoom(1.15)
        else:
            self._zoom = max(0.18, min(3.5, eff))
            self.zoom_changed.emit(self._zoom)

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta == 0:
            super().wheelEvent(event)
            return
        factor = 1.14 if delta > 0 else (1.0 / 1.14)
        self.zoom_by(factor)
        event.accept()


class PetriNetViewer(QFrame):
    """Fluxicon Disco 'Map' Canvas matching reference screenshot 6 (Top Zoom Slider + Pure White Map)."""

    export_completed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._layout_data: PetriGraphLayout | None = None
        self._default_slug = "petri_net"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- Top Slim Zoom Slider Bar (exact Screenshot 6!) ----
        top_bar = QFrame()
        top_bar.setObjectName("discoSubHeader")
        top_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        top_bar.setFixedHeight(36)
        bar = QHBoxLayout(top_bar)
        bar.setContentsMargins(12, 0, 12, 0)
        bar.setSpacing(8)

        lbl_z = QLabel("Zoom:")
        lbl_z.setProperty("role", "muted")
        bar.addWidget(lbl_z)

        self.sld_zoom = QSlider(Qt.Orientation.Horizontal)
        self.sld_zoom.setRange(20, 300)
        self.sld_zoom.setValue(100)
        self.sld_zoom.setFixedWidth(160)
        self.sld_zoom.valueChanged.connect(self._on_slider_zoom)
        bar.addWidget(self.sld_zoom)

        self.lbl_zoom = QLabel("100%")
        self.lbl_zoom.setProperty("role", "mono")
        self.lbl_zoom.setFixedWidth(42)
        bar.addWidget(self.lbl_zoom)

        self.btn_fit = QPushButton("Fit")
        self.btn_fit.setStyleSheet("padding: 0px 10px; min-height: 24px; max-height: 24px;")
        self.btn_fit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fit.clicked.connect(self.fit_to_view)
        bar.addWidget(self.btn_fit)

        bar.addSpacing(8)
        self.lbl_heading = QLabel("Petri Net")
        self.lbl_heading.setProperty("role", "sectionTitle")
        bar.addWidget(self.lbl_heading)

        self.lbl_counts = QLabel("")
        self.lbl_counts.setProperty("role", "countPill")
        self.lbl_counts.setVisible(False)
        bar.addWidget(self.lbl_counts)

        bar.addStretch()

        self.btn_export_svg = QPushButton("Export SVG")
        self.btn_export_svg.setStyleSheet("padding: 0px 10px; min-height: 24px; max-height: 24px;")
        self.btn_export_svg.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_svg.clicked.connect(lambda: self._export_dialog("svg"))

        self.btn_export_png = QPushButton("Export PNG")
        self.btn_export_png.setStyleSheet("padding: 0px 10px; min-height: 24px; max-height: 24px;")
        self.btn_export_png.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_png.clicked.connect(lambda: self._export_dialog("png"))

        bar.addWidget(self.btn_export_svg)
        bar.addWidget(self.btn_export_png)
        root.addWidget(top_bar)

        # ---- Pure White Map Canvas ----
        self.scene = QGraphicsScene(self)
        self.view = _InteractiveGraphicsView(self.scene, self)
        self.view.zoom_changed.connect(self._on_zoom_changed)
        root.addWidget(self.view, stretch=1)

        # ---- Subtle Marking Legend Bar ----
        foot_bar = QFrame()
        foot_bar.setStyleSheet("QFrame { background: #F4F4F4; border-top: 1px solid #C8C8C8; }")
        foot_bar.setFixedHeight(26)
        hint_row = QHBoxLayout(foot_bar)
        hint_row.setContentsMargins(12, 0, 12, 0)
        hint_row.setSpacing(12)

        self.lbl_marking_summary = QLabel("Belum ada model aktif")
        self.lbl_marking_summary.setProperty("role", "muted")

        legend = QLabel(
            "<span style='color:#1E8751;font-weight:700'>●</span> Initial  "
            "<span style='color:#C86A14;font-weight:700'>◎</span> Final  "
            "<span style='color:#0D5293;font-weight:700'>■</span> Transition (Freq)  "
            "<span style='color:#222222;font-weight:700'>▮τ</span> Silent"
        )
        legend.setTextFormat(Qt.TextFormat.RichText)
        legend.setStyleSheet("font-size: 11px; color: #555555;")

        hint_row.addWidget(self.lbl_marking_summary, stretch=1)
        hint_row.addWidget(legend)
        root.addWidget(foot_bar)

        self._set_controls_enabled(False)

    def _set_controls_enabled(self, enabled: bool) -> None:
        for w in (self.sld_zoom, self.btn_fit, self.btn_export_svg, self.btn_export_png):
            w.setEnabled(enabled)

    def _on_slider_zoom(self, val: int) -> None:
        self.view.set_zoom(val / 100.0)

    def _on_zoom_changed(self, z: float) -> None:
        pct = int(round(z * 100))
        self.lbl_zoom.setText(f"{pct}%")
        self.sld_zoom.blockSignals(True)
        self.sld_zoom.setValue(max(20, min(300, pct)))
        self.sld_zoom.blockSignals(False)

    def clear_diagram(self) -> None:
        self._layout_data = None
        self.scene.clear()
        self.lbl_counts.setText("")
        self.lbl_counts.setVisible(False)
        self.lbl_heading.setText("Petri Net")
        self.lbl_marking_summary.setText("Pilih algoritma di panel Detail lalu klik Run Discovery")
        self._set_controls_enabled(False)

    def set_petri_layout(
        self,
        layout: PetriGraphLayout,
        marking_summary: str = "",
        default_slug: str = "petri_net",
    ) -> None:
        self._layout_data = layout
        self._default_slug = default_slug
        self.scene.clear()

        places_n = sum(1 for n in layout.nodes if n.kind == "place")
        vis_n = sum(1 for n in layout.nodes if n.kind == "transition")
        sil_n = sum(1 for n in layout.nodes if n.kind == "silent")
        self.lbl_counts.setText(f"{places_n} place · {vis_n} trans · {sil_n} τ · {len(layout.edges)} arc")
        self.lbl_counts.setVisible(True)
        self.lbl_marking_summary.setText(marking_summary)

        ui_ff = resolve_font_family()
        font_trans = QFont(ui_ff)
        font_trans.setPixelSize(11)
        font_trans.setWeight(QFont.Weight.DemiBold)

        font_freq = QFont(MONO_FONT_FAMILY)
        font_freq.setPixelSize(10)
        font_freq.setWeight(QFont.Weight.Medium)

        font_tau = QFont(ui_ff)
        font_tau.setPixelSize(11)
        font_tau.setWeight(QFont.Weight.Bold)

        font_place = QFont(MONO_FONT_FAMILY)
        font_place.setPixelSize(10)
        font_place.setWeight(QFont.Weight.DemiBold)

        if layout.isolated_banner_y is not None:
            by = layout.isolated_banner_y
            dash_pen = QPen(QColor("#C8C8C8"), 1.1, Qt.PenStyle.DashLine)
            self.scene.addLine(36.0, by, layout.width - 36.0, by, dash_pen)
            iso_txt = QGraphicsSimpleTextItem("Elemen terisolasi tanpa arc pada hasil discovery:")
            iso_txt.setFont(font_place)
            iso_txt.setBrush(QBrush(QColor(COLORS["danger"])))
            iso_txt.setPos(40.0, by - 17.0)
            self.scene.addItem(iso_txt)

        # 1. Arcs
        for e in layout.edges:
            color = QColor("#3872B8") if e.is_back_edge else QColor("#585858")
            pen = QPen(
                color,
                1.5,
                Qt.PenStyle.DashLine if e.is_back_edge else Qt.PenStyle.SolidLine,
            )
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            path = QPainterPath(QPointF(e.p0[0], e.p0[1]))
            path.cubicTo(
                QPointF(e.c1[0], e.c1[1]),
                QPointF(e.c2[0], e.c2[1]),
                QPointF(e.p3[0], e.p3[1]),
            )
            p_item = QGraphicsPathItem(path)
            p_item.setPen(pen)
            p_item.setToolTip(e.tooltip)
            self.scene.addItem(p_item)

            if e.arrow_pts:
                poly = QPolygonF([QPointF(px, py) for px, py in e.arrow_pts])
                arr_item = QGraphicsPolygonItem(poly)
                arr_item.setPen(QPen(color, 1.0))
                arr_item.setBrush(QBrush(color))
                arr_item.setToolTip(e.tooltip)
                self.scene.addItem(arr_item)

            if e.weight > 1:
                w_item = QGraphicsSimpleTextItem(str(e.weight))
                w_item.setFont(font_place)
                w_item.setBrush(QBrush(QColor("#222222")))
                br = w_item.boundingRect()
                w_item.setPos(e.label_pos[0] - br.width() / 2.0, e.label_pos[1] - br.height() / 2.0)
                self.scene.addItem(w_item)

        # 2. Places & Disco Deep-Blue Heatmap Transitions
        for n in layout.nodes:
            if n.kind == "place":
                r = n.width / 2.0
                if n.initial_tokens > 0:
                    fill_c = QColor("#E9F7EF")
                    stroke_c = QColor("#1E8751")
                    sw = 2.2
                elif n.final_tokens > 0:
                    fill_c = QColor("#FFF3E5")
                    stroke_c = QColor("#C86A14")
                    sw = 2.2
                else:
                    fill_c = QColor("#FFFFFF")
                    stroke_c = QColor("#4A4A4A")
                    sw = 1.6

                circ = QGraphicsEllipseItem(n.x - r, n.y - r, n.width, n.height)
                circ.setBrush(QBrush(fill_c))
                circ.setPen(QPen(stroke_c, sw))
                circ.setToolTip(n.tooltip)
                self.scene.addItem(circ)

                if n.final_tokens > 0:
                    ir = r - 4.5
                    inner = QGraphicsEllipseItem(n.x - ir, n.y - ir, ir * 2.0, ir * 2.0)
                    inner.setBrush(QBrush(Qt.GlobalColor.transparent))
                    inner.setPen(QPen(stroke_c, 1.4))
                    inner.setToolTip(n.tooltip)
                    self.scene.addItem(inner)

                if n.initial_tokens == 1:
                    tok = QGraphicsEllipseItem(n.x - 5.2, n.y - 5.2, 10.4, 10.4)
                    tok.setBrush(QBrush(QColor("#1E8751")))
                    tok.setPen(QPen(Qt.PenStyle.NoPen))
                    tok.setToolTip(n.tooltip)
                    self.scene.addItem(tok)
                elif n.initial_tokens > 1:
                    t_lbl = QGraphicsSimpleTextItem(str(n.initial_tokens))
                    t_lbl.setFont(font_tau)
                    t_lbl.setBrush(QBrush(QColor("#1E8751")))
                    br = t_lbl.boundingRect()
                    t_lbl.setPos(n.x - br.width() / 2.0, n.y - br.height() / 2.0)
                    t_lbl.setToolTip(n.tooltip)
                    self.scene.addItem(t_lbl)

                p_txt = QGraphicsSimpleTextItem(n.display_label)
                p_txt.setFont(font_place)
                lbl_col = (
                    QColor("#1E8751")
                    if n.initial_tokens > 0
                    else (QColor("#B45A0E") if n.final_tokens > 0 else QColor("#666666"))
                )
                p_txt.setBrush(QBrush(lbl_col))
                br = p_txt.boundingRect()
                p_txt.setPos(n.x - br.width() / 2.0, n.y + r + 3.0)
                p_txt.setToolTip(n.tooltip)
                self.scene.addItem(p_txt)

            elif n.kind == "silent":
                rect_path = QPainterPath()
                rect_path.addRoundedRect(
                    QRectF(n.x - n.width / 2.0, n.y - n.height / 2.0, n.width, n.height),
                    3.0,
                    3.0,
                )
                box = QGraphicsPathItem(rect_path)
                box.setBrush(QBrush(QColor("#2E2E2E")))
                box.setPen(QPen(QColor("#141414"), 1.2))
                box.setToolTip(n.tooltip)
                self.scene.addItem(box)

                tau = QGraphicsSimpleTextItem("τ")
                tau.setFont(font_tau)
                tau.setBrush(QBrush(QColor("#FFFFFF")))
                br = tau.boundingRect()
                tau.setPos(n.x - br.width() / 2.0, n.y - br.height() / 2.0)
                tau.setToolTip(n.tooltip)
                self.scene.addItem(tau)

            else:
                fill_hex, stroke_hex, txt_hex, sub_hex = _disco_transition_colors(
                    n.heat_ratio, n.is_isolated
                )
                rect_path = QPainterPath()
                rect_path.addRoundedRect(
                    QRectF(n.x - n.width / 2.0, n.y - n.height / 2.0, n.width, n.height),
                    4.0,
                    4.0,
                )
                box = QGraphicsPathItem(rect_path)
                box.setBrush(QBrush(QColor(fill_hex)))
                box.setPen(QPen(QColor(stroke_hex), 1.5))
                box.setToolTip(n.tooltip)
                self.scene.addItem(box)

                disp = n.display_label if len(n.display_label) <= 28 else (n.display_label[:26] + "…")
                txt = QGraphicsSimpleTextItem(disp)
                txt.setFont(font_trans)
                txt.setBrush(QBrush(QColor(txt_hex)))
                br = txt.boundingRect()

                if n.sub_label:
                    txt.setPos(n.x - br.width() / 2.0, n.y - br.height() - 0.5)
                    sub_item = QGraphicsSimpleTextItem(n.sub_label)
                    sub_item.setFont(font_freq)
                    sub_item.setBrush(QBrush(QColor(sub_hex)))
                    sbr = sub_item.boundingRect()
                    sub_item.setPos(n.x - sbr.width() / 2.0, n.y + 1.5)
                    sub_item.setToolTip(n.tooltip)
                    self.scene.addItem(sub_item)
                else:
                    txt.setPos(n.x - br.width() / 2.0, n.y - br.height() / 2.0)

                txt.setToolTip(n.tooltip)
                self.scene.addItem(txt)

        self.scene.setSceneRect(-16.0, -16.0, layout.width + 32.0, layout.height + 32.0)
        self._set_controls_enabled(True)
        self.fit_to_view()

    def fit_to_view(self) -> None:
        if self._layout_data is not None:
            self.view.fit_diagram()

    def _export_dialog(self, fmt: str) -> None:
        if self._layout_data is None:
            return
        ext = "svg" if fmt == "svg" else "png"
        filt = "SVG Vector Image (*.svg)" if ext == "svg" else "PNG Image (*.png)"
        default_name = f"{self._default_slug}.{ext}"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            f"Export Petri Net ({ext.upper()})",
            default_name,
            filt,
        )
        if not out_path:
            return
        if not out_path.lower().endswith(f".{ext}"):
            out_path = f"{out_path}.{ext}"
        try:
            saved = export_petri_image(self._layout_data, out_path)
            self.export_completed.emit(saved)
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", str(exc))
