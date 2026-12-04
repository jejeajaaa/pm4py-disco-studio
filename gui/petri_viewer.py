"""F10: Interactive QGraphicsView Petri Net Viewer with Zoom, Pan, Fit, Tooltips, and PNG/SVG Export."""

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
    QVBoxLayout,
    QWidget,
)

from core.petri_vis import PetriGraphLayout, export_petri_image
from gui.style import COLORS, MONO_FONT_FAMILY, resolve_font_family


class _InteractiveGraphicsView(QGraphicsView):
    """Smooth pan-and-zoom QGraphicsView for Petri net diagrams."""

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
        clamped = max(0.18, min(4.5, factor))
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
        padded = rect.adjusted(-28, -24, 28, 24)
        self.resetTransform()
        self.fitInView(padded, Qt.AspectRatioMode.KeepAspectRatio)
        # Read effective horizontal scale
        eff = self.transform().m11()
        if eff > 1.35:
            self.set_zoom(1.15)
        else:
            self._zoom = max(0.18, min(4.5, eff))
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
    """Card widget wrapping interactive Petri net canvas, legend, zoom controls, and PNG/SVG export."""

    export_completed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setProperty("card", "true")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._layout_data: PetriGraphLayout | None = None
        self._default_slug = "petri_net"

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        # Top toolbar: Title + Legend + Zoom + Export
        bar = QHBoxLayout()
        bar.setSpacing(8)

        self.lbl_heading = QLabel("Visualisasi Petri Net")
        self.lbl_heading.setProperty("role", "sectionTitle")
        bar.addWidget(self.lbl_heading)

        self.lbl_counts = QLabel("")
        self.lbl_counts.setProperty("role", "countPill")
        bar.addWidget(self.lbl_counts)

        bar.addStretch()

        # Visual legend inline
        legend = QLabel(
            f"<span style='color:#1FA971;font-weight:700'>●</span> <span style='color:{COLORS['text_secondary']}'>Initial</span> &nbsp;"
            f"<span style='color:#F07A1A;font-weight:700'>◎</span> <span style='color:{COLORS['text_secondary']}'>Final</span> &nbsp;"
            f"<span style='color:#232329;font-weight:700'>▭</span> <span style='color:{COLORS['text_secondary']}'>Transisi</span> &nbsp;"
            f"<span style='color:#232329;font-weight:700'>▮τ</span> <span style='color:{COLORS['text_secondary']}'>Silent</span>"
        )
        legend.setTextFormat(Qt.TextFormat.RichText)
        legend.setStyleSheet("font-size: 12px;")
        bar.addWidget(legend)
        bar.addSpacing(8)

        self.btn_zoom_out = QPushButton("−")
        self.btn_zoom_out.setFixedWidth(34)
        self.btn_zoom_out.setStyleSheet("padding: 0px;")
        self.btn_zoom_out.setToolTip("Perkecil tampilan (Zoom Out)")
        self.btn_zoom_out.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_zoom_out.clicked.connect(lambda: self.view.zoom_by(1.0 / 1.2))

        self.lbl_zoom = QLabel("100%")
        self.lbl_zoom.setProperty("role", "mono")
        self.lbl_zoom.setFixedWidth(48)
        self.lbl_zoom.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setFixedWidth(34)
        self.btn_zoom_in.setStyleSheet("padding: 0px;")
        self.btn_zoom_in.setToolTip("Perbesar tampilan (Zoom In)")
        self.btn_zoom_in.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_zoom_in.clicked.connect(lambda: self.view.zoom_by(1.2))

        self.btn_zoom_100 = QPushButton("100%")
        self.btn_zoom_100.setToolTip("Ukuran asli 100%")
        self.btn_zoom_100.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_zoom_100.clicked.connect(lambda: self.view.set_zoom(1.0))

        self.btn_fit = QPushButton("Fit")
        self.btn_fit.setToolTip("Sesuaikan seluruh Petri net ke layar (Fit to View)")
        self.btn_fit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fit.clicked.connect(self.fit_to_view)

        self.btn_export_svg = QPushButton("Ekspor SVG")
        self.btn_export_svg.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_svg.clicked.connect(lambda: self._export_dialog("svg"))

        self.btn_export_png = QPushButton("Ekspor PNG")
        self.btn_export_png.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_png.clicked.connect(lambda: self._export_dialog("png"))

        for w in (
            self.btn_zoom_out,
            self.lbl_zoom,
            self.btn_zoom_in,
            self.btn_zoom_100,
            self.btn_fit,
            self.btn_export_svg,
            self.btn_export_png,
        ):
            bar.addWidget(w)

        root.addLayout(bar)

        # Canvas border container
        canvas_frame = QFrame()
        canvas_frame.setStyleSheet(
            f"QFrame {{ background: #FFFFFF; border: 1px solid {COLORS['border']}; border-radius: 8px; }}"
        )
        cf_lay = QVBoxLayout(canvas_frame)
        cf_lay.setContentsMargins(2, 2, 2, 2)

        self.scene = QGraphicsScene(self)
        self.view = _InteractiveGraphicsView(self.scene, self)
        self.view.zoom_changed.connect(self._on_zoom_changed)
        cf_lay.addWidget(self.view)
        root.addWidget(canvas_frame, stretch=1)

        hint_row = QHBoxLayout()
        hint_row.setSpacing(12)
        self.lbl_marking_summary = QLabel("")
        self.lbl_marking_summary.setProperty("role", "muted")
        hint_lbl = QLabel("Scroll: zoom · Drag: geser · Hover elemen: detail")
        hint_lbl.setProperty("role", "metaMuted")
        hint_row.addWidget(self.lbl_marking_summary, stretch=1)
        hint_row.addWidget(hint_lbl)
        root.addLayout(hint_row)

        self._set_controls_enabled(False)

    def _set_controls_enabled(self, enabled: bool) -> None:
        for b in (
            self.btn_zoom_out,
            self.btn_zoom_in,
            self.btn_zoom_100,
            self.btn_fit,
            self.btn_export_svg,
            self.btn_export_png,
        ):
            b.setEnabled(enabled)

    def _on_zoom_changed(self, z: float) -> None:
        self.lbl_zoom.setText(f"{int(round(z * 100))}%")

    def clear_diagram(self) -> None:
        self._layout_data = None
        self.scene.clear()
        self.lbl_counts.setText("")
        self.lbl_marking_summary.setText("")
        self._set_controls_enabled(False)

    def set_petri_layout(
        self,
        layout: PetriGraphLayout,
        marking_summary: str = "",
        default_slug: str = "petri_net",
    ) -> None:
        """Populate interactive QGraphicsScene from PetriGraphLayout and auto-fit."""
        self._layout_data = layout
        self._default_slug = default_slug
        self.scene.clear()

        places_n = sum(1 for n in layout.nodes if n.kind == "place")
        vis_n = sum(1 for n in layout.nodes if n.kind == "transition")
        sil_n = sum(1 for n in layout.nodes if n.kind == "silent")
        self.lbl_counts.setText(
            f"{places_n} place · {vis_n} transisi · {sil_n} τ · {len(layout.edges)} arc"
        )
        self.lbl_marking_summary.setText(marking_summary)

        ui_ff = resolve_font_family()
        font_trans = QFont(ui_ff)
        font_trans.setPixelSize(11)
        font_trans.setWeight(QFont.Weight.DemiBold)

        font_tau = QFont(ui_ff)
        font_tau.setPixelSize(11)
        font_tau.setWeight(QFont.Weight.Bold)

        font_place = QFont(MONO_FONT_FAMILY)
        font_place.setPixelSize(10)
        font_place.setWeight(QFont.Weight.Medium)

        # Optional isolated elements divider
        if layout.isolated_banner_y is not None:
            by = layout.isolated_banner_y
            dash_pen = QPen(QColor("#E1E1E7"), 1.0, Qt.PenStyle.DashLine)
            self.scene.addLine(36.0, by, layout.width - 36.0, by, dash_pen)
            iso_txt = QGraphicsSimpleTextItem("Elemen terisolasi tanpa arc pada hasil discovery:")
            iso_txt.setFont(font_place)
            iso_txt.setBrush(QBrush(QColor(COLORS["danger"])))
            iso_txt.setPos(40.0, by - 18.0)
            self.scene.addItem(iso_txt)

        # 1. Draw Arcs
        for e in layout.edges:
            color = QColor("#5B63D3") if e.is_back_edge else QColor("#7A7A88")
            pen = QPen(
                color,
                1.45,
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
                w_item.setBrush(QBrush(QColor(COLORS["text_primary"])))
                br = w_item.boundingRect()
                w_item.setPos(e.label_pos[0] - br.width() / 2.0, e.label_pos[1] - br.height() / 2.0)
                self.scene.addItem(w_item)

        # 2. Draw Places & Transitions
        for n in layout.nodes:
            if n.kind == "place":
                r = n.width / 2.0
                if n.initial_tokens > 0:
                    fill_c = QColor("#ECFBF4")
                    stroke_c = QColor("#1FA971")
                    sw = 2.0
                elif n.final_tokens > 0:
                    fill_c = QColor("#FFF7EB")
                    stroke_c = QColor("#F07A1A")
                    sw = 2.0
                else:
                    fill_c = QColor("#FFFFFF")
                    stroke_c = QColor("#2B2B33")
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
                    inner.setPen(QPen(stroke_c, 1.3))
                    inner.setToolTip(n.tooltip)
                    self.scene.addItem(inner)

                if n.initial_tokens == 1:
                    tok = QGraphicsEllipseItem(n.x - 5.2, n.y - 5.2, 10.4, 10.4)
                    tok.setBrush(QBrush(QColor("#121214")))
                    tok.setPen(QPen(Qt.PenStyle.NoPen))
                    tok.setToolTip(n.tooltip)
                    self.scene.addItem(tok)
                elif n.initial_tokens > 1:
                    t_lbl = QGraphicsSimpleTextItem(str(n.initial_tokens))
                    t_lbl.setFont(font_tau)
                    t_lbl.setBrush(QBrush(QColor("#121214")))
                    br = t_lbl.boundingRect()
                    t_lbl.setPos(n.x - br.width() / 2.0, n.y - br.height() / 2.0)
                    t_lbl.setToolTip(n.tooltip)
                    self.scene.addItem(t_lbl)

                p_txt = QGraphicsSimpleTextItem(n.display_label)
                p_txt.setFont(font_place)
                lbl_col = (
                    QColor("#1FA971")
                    if n.initial_tokens > 0
                    else (QColor("#D9650C") if n.final_tokens > 0 else QColor("#6E6E7A"))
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
                box.setBrush(QBrush(QColor("#232329")))
                box.setPen(QPen(QColor("#121214"), 1.2))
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
                rect_path = QPainterPath()
                rect_path.addRoundedRect(
                    QRectF(n.x - n.width / 2.0, n.y - n.height / 2.0, n.width, n.height),
                    6.0,
                    6.0,
                )
                box = QGraphicsPathItem(rect_path)
                fill_c = QColor("#FFF5F6") if n.is_isolated else QColor("#F8F8FB")
                stroke_c = QColor("#E5384F") if n.is_isolated else QColor("#232329")
                box.setBrush(QBrush(fill_c))
                box.setPen(QPen(stroke_c, 1.5))
                box.setToolTip(n.tooltip)
                self.scene.addItem(box)

                disp = n.display_label if len(n.display_label) <= 28 else (n.display_label[:26] + "…")
                txt = QGraphicsSimpleTextItem(disp)
                txt.setFont(font_trans)
                txt.setBrush(QBrush(QColor("#121214")))
                br = txt.boundingRect()
                txt.setPos(n.x - br.width() / 2.0, n.y - br.height() / 2.0)
                txt.setToolTip(n.tooltip)
                self.scene.addItem(txt)

        self.scene.setSceneRect(0.0, 0.0, layout.width, layout.height)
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
            f"Ekspor Petri Net ke {ext.upper()}",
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
            QMessageBox.critical(self, "Gagal Mengekspor Gambar", str(exc))
