"""F10: Standard Petri Net Interactive Canvas (Vector Legend + Click-to-Inspect + Smooth Multi-Segment Splines)."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QShowEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGraphicsEllipseItem,
    QGraphicsItem,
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
    QWidget,
)

from core.petri_vis import (
    PetriEdgeLayout,
    PetriGraphLayout,
    PetriNodeLayout,
    _disco_transition_colors,
    export_petri_image,
)
from gui.style import COLORS, MONO_FONT_FAMILY, resolve_font_family


_ROLE_NODE_ID = 0


class _LegendSwatch(QWidget):
    """Crisp custom-painted standard Petri net symbol swatch matching the canvas 1:1."""

    def __init__(self, kind: str, parent=None) -> None:
        super().__init__(parent)
        self._kind = kind
        self.setFixedSize(QSize(22, 16))

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cx, cy = 11.0, 8.0

        if self._kind == "place":
            p.setPen(QPen(QColor("#334155"), 1.5))
            p.setBrush(QBrush(QColor("#FFFFFF")))
            p.drawEllipse(QPointF(cx, cy), 6.2, 6.2)
            f = QFont(MONO_FONT_FAMILY)
            f.setPixelSize(8)
            f.setWeight(QFont.Weight.Bold)
            p.setFont(f)
            p.setPen(QColor("#334155"))
            p.drawText(QRectF(cx - 6, cy - 6, 12, 12), Qt.AlignmentFlag.AlignCenter, "p")

        elif self._kind == "initial":
            p.setPen(QPen(QColor("#15803D"), 1.7))
            p.setBrush(QBrush(QColor("#ECFDF5")))
            p.drawEllipse(QPointF(cx, cy), 6.2, 6.2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(QColor("#15803D")))
            p.drawEllipse(QPointF(cx, cy), 2.8, 2.8)

        elif self._kind == "final":
            p.setPen(QPen(QColor("#C2410C"), 1.7))
            p.setBrush(QBrush(QColor("#FFF7ED")))
            p.drawEllipse(QPointF(cx, cy), 6.2, 6.2)
            p.setPen(QPen(QColor("#C2410C"), 1.1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), 3.6, 3.6)

        elif self._kind == "transition":
            r = QRectF(3.0, 2.0, 16.0, 12.0)
            p.setPen(QPen(QColor("#1E3A8A"), 1.4))
            p.setBrush(QBrush(QColor("#FFFFFF")))
            p.drawRoundedRect(r, 1.5, 1.5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(QColor("#2563EB")))
            p.drawRect(QRectF(3.5, 2.5, 3.2, 11.0))

        elif self._kind == "silent":
            r = QRectF(6.0, 1.5, 10.0, 13.0)
            p.setPen(QPen(QColor("#0F172A"), 1.1))
            p.setBrush(QBrush(QColor("#1E293B")))
            p.drawRoundedRect(r, 1.5, 1.5)
            f = QFont(resolve_font_family())
            f.setPixelSize(9)
            f.setWeight(QFont.Weight.Bold)
            p.setFont(f)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, "τ")

        elif self._kind == "arc":
            col = QColor("#475569")
            p.setPen(QPen(col, 1.5))
            p.drawLine(QPointF(2.0, cy), QPointF(16.0, cy))
            p.setBrush(QBrush(col))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(QPolygonF([QPointF(20.0, cy), QPointF(14.5, cy - 3.2), QPointF(14.5, cy + 3.2)]))

        elif self._kind == "loop":
            col = QColor("#2563EB")
            p.setPen(QPen(col, 1.5, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(2.0, cy), QPointF(16.0, cy))
            p.setBrush(QBrush(col))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(QPolygonF([QPointF(20.0, cy), QPointF(14.5, cy - 3.2), QPointF(14.5, cy + 3.2)]))

        p.end()


def _make_legend_chip(kind: str, text: str, tooltip: str, text_color: str = "#334155") -> QWidget:
    chip = QWidget()
    chip.setToolTip(tooltip)
    lay = QHBoxLayout(chip)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    lay.addWidget(_LegendSwatch(kind, chip))
    lbl = QLabel(text)
    lbl.setStyleSheet(f"font-size: 10.5px; font-weight: 600; color: {text_color};")
    lay.addWidget(lbl)
    return chip


class _InteractiveGraphicsView(QGraphicsView):
    """Pure white interactive Petri net canvas with smooth zoom, hand pan, and click-to-inspect."""

    zoom_changed = Signal(float)
    node_clicked = Signal(str)
    canvas_clicked = Signal()

    def __init__(self, scene: QGraphicsScene, parent=None) -> None:
        super().__init__(scene, parent)
        self._zoom = 1.0
        self._press_pos: QPoint | None = None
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
        clamped = max(0.12, min(3.5, factor))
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
        padded = rect.adjusted(-36.0, -32.0, 36.0, 36.0)
        self.resetTransform()
        self.fitInView(padded, Qt.AspectRatioMode.KeepAspectRatio)
        eff = self.transform().m11()
        if eff > 1.25:
            self.set_zoom(1.10)
            self.centerOn(padded.center())
        else:
            self._zoom = max(0.12, min(3.5, eff))
            self.zoom_changed.emit(self._zoom)

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta == 0:
            super().wheelEvent(event)
            return
        factor = 1.14 if delta > 0 else (1.0 / 1.14)
        self.zoom_by(factor)
        event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and self._press_pos is not None:
            moved = (event.position().toPoint() - self._press_pos).manhattanLength()
            self._press_pos = None
            if moved <= 5:
                hit_nid: str | None = None
                for it in self.items(event.position().toPoint()):
                    val = it.data(_ROLE_NODE_ID)
                    if isinstance(val, str) and val:
                        hit_nid = val
                        break
                if hit_nid:
                    self.node_clicked.emit(hit_nid)
                else:
                    self.canvas_clicked.emit()


class PetriNetViewer(QFrame):
    """Standard Petri Net Map Canvas with Visual Legend, Click-to-Inspect Highlight, Zoom/Fit, and SVG/PNG Export."""

    export_completed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._layout_data: PetriGraphLayout | None = None
        self._default_slug = "petri_net"
        self._base_marking_summary = ""
        self._needs_initial_fit = False

        # Interactive highlight registries
        self._node_map: dict[str, PetriNodeLayout] = {}
        self._node_items: dict[str, list[QGraphicsItem]] = {}
        self._edge_entries: list[
            tuple[PetriEdgeLayout, QGraphicsPathItem, QGraphicsPolygonItem | None, list[QGraphicsItem]]
        ] = []
        self._selected_nid: str | None = None
        self._halo_item: QGraphicsItem | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- 1. Top Slim Zoom & Actions Bar ----
        top_bar = QFrame()
        top_bar.setObjectName("discoSubHeader")
        top_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        top_bar.setFixedHeight(36)
        bar = QHBoxLayout(top_bar)
        bar.setContentsMargins(10, 0, 10, 0)
        bar.setSpacing(6)

        lbl_z = QLabel("Zoom:")
        lbl_z.setProperty("role", "muted")
        bar.addWidget(lbl_z)

        self.sld_zoom = QSlider(Qt.Orientation.Horizontal)
        self.sld_zoom.setRange(12, 300)
        self.sld_zoom.setValue(100)
        self.sld_zoom.setFixedWidth(96)
        self.sld_zoom.valueChanged.connect(self._on_slider_zoom)
        bar.addWidget(self.sld_zoom)

        self.lbl_zoom = QLabel("100%")
        self.lbl_zoom.setProperty("role", "mono")
        self.lbl_zoom.setFixedWidth(36)
        bar.addWidget(self.lbl_zoom)

        self.btn_fit = QPushButton("Fit")
        self.btn_fit.setStyleSheet("padding: 0px 8px; min-height: 24px; max-height: 24px;")
        self.btn_fit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fit.clicked.connect(self.fit_to_view)
        bar.addWidget(self.btn_fit)

        bar.addSpacing(4)
        self.lbl_heading = QLabel("Petri Net")
        self.lbl_heading.setProperty("role", "sectionTitle")
        bar.addWidget(self.lbl_heading)

        self.lbl_counts = QLabel("")
        self.lbl_counts.setProperty("role", "countPill")
        self.lbl_counts.setVisible(False)
        bar.addWidget(self.lbl_counts)

        bar.addStretch()

        self.btn_legend = QPushButton("Legenda")
        self.btn_legend.setCheckable(True)
        self.btn_legend.setChecked(True)
        self.btn_legend.setStyleSheet("padding: 0px 8px; min-height: 24px; max-height: 24px;")
        self.btn_legend.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_legend.setToolTip("Tampilkan atau sembunyikan panduan simbol standar Petri net")
        self.btn_legend.toggled.connect(self._on_toggle_legend)
        bar.addWidget(self.btn_legend)

        self.btn_export_svg = QPushButton("Export SVG")
        self.btn_export_svg.setStyleSheet("padding: 0px 8px; min-height: 24px; max-height: 24px;")
        self.btn_export_svg.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_svg.clicked.connect(lambda: self._export_dialog("svg"))

        self.btn_export_png = QPushButton("Export PNG")
        self.btn_export_png.setStyleSheet("padding: 0px 8px; min-height: 24px; max-height: 24px;")
        self.btn_export_png.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export_png.clicked.connect(lambda: self._export_dialog("png"))

        bar.addWidget(self.btn_export_svg)
        bar.addWidget(self.btn_export_png)
        root.addWidget(top_bar)

        # ---- 2. Standard Petri Net Visual Legend Bar (Always crisp & unmistakable!) ----
        self.legend_bar = QFrame()
        self.legend_bar.setStyleSheet(
            "QFrame { background: #F8FAFC; border-bottom: 1px solid #D8DFE8; }"
        )
        self.legend_bar.setFixedHeight(30)
        leg_lay = QHBoxLayout(self.legend_bar)
        leg_lay.setContentsMargins(10, 0, 10, 0)
        leg_lay.setSpacing(10)

        leg_lay.addWidget(
            _make_legend_chip(
                "place",
                "Place (State)",
                "Lingkaran = Place (kondisi/penampung token di antara aktivitas)",
                "#334155",
            )
        )
        leg_lay.addWidget(
            _make_legend_chip(
                "initial",
                "Initial",
                "Lingkaran hijau bertitik = Initial Marking (token awal proses)",
                "#15803D",
            )
        )
        leg_lay.addWidget(
            _make_legend_chip(
                "final",
                "Final",
                "Lingkaran ganda oranye = Final Marking (target akhir proses)",
                "#C2410C",
            )
        )
        leg_lay.addWidget(
            _make_legend_chip(
                "transition",
                "Transition (Aktivitas)",
                "Persegi panjang = Transition / aktivitas klinis beserta jumlah event",
                "#0F172A",
            )
        )
        leg_lay.addWidget(
            _make_legend_chip(
                "silent",
                "Silent τ",
                "Kotak gelap τ = Silent Transition (skip, split/join paralel, atau redo-loop)",
                "#1E293B",
            )
        )
        leg_lay.addWidget(
            _make_legend_chip(
                "arc",
                "Arc",
                "Panah solid = alur normal Place → Transition atau Transition → Place",
                "#475569",
            )
        )
        leg_lay.addWidget(
            _make_legend_chip(
                "loop",
                "Loop",
                "Panah biru putus-putus = alur pengulangan (redo-loop / back-arc)",
                "#2563EB",
            )
        )
        leg_lay.addStretch()
        root.addWidget(self.legend_bar)

        # ---- 3. Pure White Interactive Map Canvas ----
        self.scene = QGraphicsScene(self)
        self.view = _InteractiveGraphicsView(self.scene, self)
        self.view.zoom_changed.connect(self._on_zoom_changed)
        self.view.node_clicked.connect(self._on_node_clicked)
        self.view.canvas_clicked.connect(self.clear_highlight)
        root.addWidget(self.view, stretch=1)

        # ---- 4. Bottom Marking & Interactive Inspector Strip ----
        foot_bar = QFrame()
        foot_bar.setStyleSheet("QFrame { background: #F1F5F9; border-top: 1px solid #CBD5E1; }")
        foot_bar.setFixedHeight(28)
        hint_row = QHBoxLayout(foot_bar)
        hint_row.setContentsMargins(12, 0, 12, 0)
        hint_row.setSpacing(10)

        self.lbl_marking_summary = QLabel("Belum ada model aktif")
        self.lbl_marking_summary.setStyleSheet("font-size: 11px; color: #334155;")

        self.btn_clear_hl = QPushButton("Reset Sorotan")
        self.btn_clear_hl.setStyleSheet("padding: 0px 8px; min-height: 20px; max-height: 20px; font-size: 10.5px;")
        self.btn_clear_hl.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear_hl.setVisible(False)
        self.btn_clear_hl.clicked.connect(self.clear_highlight)

        self.lbl_tip_hint = QLabel("Klik node untuk menyorot alur masuk/keluar · Scroll untuk zoom")
        self.lbl_tip_hint.setStyleSheet("font-size: 10.5px; color: #64748B;")

        hint_row.addWidget(self.lbl_marking_summary, stretch=1)
        hint_row.addWidget(self.btn_clear_hl)
        hint_row.addWidget(self.lbl_tip_hint)
        root.addWidget(foot_bar)

        self._set_controls_enabled(False)

    def _on_toggle_legend(self, checked: bool) -> None:
        self.legend_bar.setVisible(checked)

    def _set_controls_enabled(self, enabled: bool) -> None:
        for w in (self.sld_zoom, self.btn_fit, self.btn_export_svg, self.btn_export_png):
            w.setEnabled(enabled)

    def _on_slider_zoom(self, val: int) -> None:
        self.view.set_zoom(val / 100.0)

    def _on_zoom_changed(self, z: float) -> None:
        pct = int(round(z * 100))
        self.lbl_zoom.setText(f"{pct}%")
        self.sld_zoom.blockSignals(True)
        self.sld_zoom.setValue(max(12, min(300, pct)))
        self.sld_zoom.blockSignals(False)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._needs_initial_fit and self._layout_data is not None:
            self._needs_initial_fit = False
            QTimer.singleShot(0, self.fit_to_view)

    def clear_diagram(self) -> None:
        self._layout_data = None
        self._node_map.clear()
        self._node_items.clear()
        self._edge_entries.clear()
        self._selected_nid = None
        self._halo_item = None
        self.scene.clear()
        self.lbl_counts.setText("")
        self.lbl_counts.setVisible(False)
        self.lbl_heading.setText("Petri Net")
        self._base_marking_summary = "Pilih algoritma di panel kanan lalu klik Jalankan Discovery & Evaluasi"
        self.lbl_marking_summary.setText(self._base_marking_summary)
        self.btn_clear_hl.setVisible(False)
        self.lbl_tip_hint.setVisible(True)
        self._set_controls_enabled(False)

    def set_petri_layout(
        self,
        layout: PetriGraphLayout,
        marking_summary: str = "",
        default_slug: str = "petri_net",
    ) -> None:
        self._layout_data = layout
        self._default_slug = default_slug
        self._base_marking_summary = marking_summary
        self._node_map.clear()
        self._node_items.clear()
        self._edge_entries.clear()
        self._selected_nid = None
        self._halo_item = None
        self.scene.clear()

        places_n = sum(1 for n in layout.nodes if n.kind == "place")
        vis_n = sum(1 for n in layout.nodes if n.kind == "transition")
        sil_n = sum(1 for n in layout.nodes if n.kind == "silent")
        self.lbl_counts.setText(f"{places_n} place · {vis_n} trans · {sil_n} τ · {len(layout.edges)} arc")
        self.lbl_counts.setVisible(True)
        self.lbl_marking_summary.setText(marking_summary)
        self.btn_clear_hl.setVisible(False)
        self.lbl_tip_hint.setVisible(True)

        ui_ff = resolve_font_family()
        font_trans = QFont(ui_ff)
        font_trans.setPixelSize(11)
        font_trans.setWeight(QFont.Weight.Bold)

        font_freq = QFont(MONO_FONT_FAMILY)
        font_freq.setPixelSize(10)
        font_freq.setWeight(QFont.Weight.Medium)

        font_tau = QFont(ui_ff)
        font_tau.setPixelSize(12)
        font_tau.setWeight(QFont.Weight.Bold)

        font_place_in = QFont(MONO_FONT_FAMILY)
        font_place_in.setPixelSize(10)
        font_place_in.setWeight(QFont.Weight.DemiBold)

        font_place_pill = QFont(MONO_FONT_FAMILY)
        font_place_pill.setPixelSize(9)
        font_place_pill.setWeight(QFont.Weight.Bold)

        font_banner = QFont(ui_ff)
        font_banner.setPixelSize(11)
        font_banner.setWeight(QFont.Weight.DemiBold)

        # Isolated banner if present
        if layout.isolated_banner_y is not None:
            by = layout.isolated_banner_y
            dash_pen = QPen(QColor("#FCA5A5"), 1.2, Qt.PenStyle.DashLine)
            line_item = self.scene.addLine(36.0, by, layout.width - 36.0, by, dash_pen)
            line_item.setZValue(1.0)
            iso_txt = QGraphicsSimpleTextItem(
                "Elemen Terisolasi (0 arc masuk & 0 arc keluar — penyebab struktur Not Sound):"
            )
            iso_txt.setFont(font_banner)
            iso_txt.setBrush(QBrush(QColor("#B91C1C")))
            iso_txt.setPos(40.0, by - 19.0)
            iso_txt.setZValue(2.0)
            self.scene.addItem(iso_txt)

        # 1. Routed multi-segment Bezier arcs (Z = 2)
        for e in layout.edges:
            color = QColor("#2563EB") if e.is_back_edge else QColor("#475569")
            pen = QPen(
                color,
                1.5,
                Qt.PenStyle.DashLine if e.is_back_edge else Qt.PenStyle.SolidLine,
            )
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            segs = e.segments if e.segments else [(e.p0, e.c1, e.c2, e.p3)]
            path = QPainterPath(QPointF(segs[0][0][0], segs[0][0][1]))
            for _a, c1, c2, b in segs:
                path.cubicTo(
                    QPointF(c1[0], c1[1]),
                    QPointF(c2[0], c2[1]),
                    QPointF(b[0], b[1]),
                )
            p_item = QGraphicsPathItem(path)
            p_item.setPen(pen)
            p_item.setToolTip(e.tooltip)
            p_item.setZValue(2.0)
            self.scene.addItem(p_item)

            arr_item: QGraphicsPolygonItem | None = None
            if e.arrow_pts:
                poly = QPolygonF([QPointF(px, py) for px, py in e.arrow_pts])
                arr_item = QGraphicsPolygonItem(poly)
                arr_item.setPen(QPen(color, 0.8))
                arr_item.setBrush(QBrush(color))
                arr_item.setToolTip(e.tooltip)
                arr_item.setZValue(2.5)
                self.scene.addItem(arr_item)

            extra_items: list[QGraphicsItem] = []
            if e.weight > 1:
                bg_path = QPainterPath()
                bg_path.addRoundedRect(
                    QRectF(e.label_pos[0] - 9.0, e.label_pos[1] - 7.5, 18.0, 14.0),
                    3.0,
                    3.0,
                )
                w_bg = QGraphicsPathItem(bg_path)
                w_bg.setBrush(QBrush(QColor("#FFFFFF")))
                w_bg.setPen(QPen(QColor("#CBD5E1"), 0.8))
                w_bg.setZValue(3.0)
                self.scene.addItem(w_bg)
                extra_items.append(w_bg)

                w_item = QGraphicsSimpleTextItem(str(e.weight))
                w_item.setFont(font_place_in)
                w_item.setBrush(QBrush(QColor("#0F172A")))
                br = w_item.boundingRect()
                w_item.setPos(e.label_pos[0] - br.width() / 2.0, e.label_pos[1] - br.height() / 2.0)
                w_item.setZValue(3.5)
                self.scene.addItem(w_item)
                extra_items.append(w_item)

            self._edge_entries.append((e, p_item, arr_item, extra_items))

        # 2. Standard Petri Net Nodes (Places, Visible Transitions, Silent τ) (Z = 10)
        for n in layout.nodes:
            self._node_map[n.node_id] = n
            created: list[QGraphicsItem] = []

            def _reg(item: QGraphicsItem, z: float = 10.0) -> None:
                item.setData(_ROLE_NODE_ID, n.node_id)
                item.setToolTip(n.tooltip)
                item.setZValue(z)
                item.setCursor(Qt.CursorShape.PointingHandCursor)
                self.scene.addItem(item)
                created.append(item)

            if n.kind == "place":
                r = n.width / 2.0
                if n.initial_tokens > 0:
                    fill_c = QColor("#ECFDF5")
                    stroke_c = QColor("#15803D")
                    sw = 2.3
                elif n.final_tokens > 0:
                    fill_c = QColor("#FFF7ED")
                    stroke_c = QColor("#C2410C")
                    sw = 2.3
                else:
                    fill_c = QColor("#FFFFFF")
                    stroke_c = QColor("#334155")
                    sw = 1.8

                circ = QGraphicsEllipseItem(n.x - r, n.y - r, n.width, n.height)
                circ.setBrush(QBrush(fill_c))
                circ.setPen(QPen(stroke_c, sw))
                _reg(circ, 10.0)

                if n.final_tokens > 0:
                    ir = r - 4.8
                    inner = QGraphicsEllipseItem(n.x - ir, n.y - ir, ir * 2.0, ir * 2.0)
                    inner.setBrush(QBrush(Qt.GlobalColor.transparent))
                    inner.setPen(QPen(stroke_c, 1.4))
                    _reg(inner, 10.2)

                if n.initial_tokens == 1:
                    tok = QGraphicsEllipseItem(n.x - 5.8, n.y - 5.8, 11.6, 11.6)
                    tok.setBrush(QBrush(QColor("#15803D")))
                    tok.setPen(QPen(Qt.PenStyle.NoPen))
                    _reg(tok, 10.4)
                elif n.initial_tokens > 1:
                    t_lbl = QGraphicsSimpleTextItem(str(n.initial_tokens))
                    t_lbl.setFont(font_tau)
                    t_lbl.setBrush(QBrush(QColor("#15803D")))
                    br = t_lbl.boundingRect()
                    t_lbl.setPos(n.x - br.width() / 2.0, n.y - br.height() / 2.0)
                    _reg(t_lbl, 10.4)

                if n.initial_tokens > 0 or n.final_tokens > 0:
                    pill_txt = f"{n.display_label} ({n.sub_label})" if n.sub_label else n.display_label
                    p_txt = QGraphicsSimpleTextItem(pill_txt)
                    p_txt.setFont(font_place_pill)
                    br = p_txt.boundingRect()
                    pw = max(56.0, br.width() + 12.0)
                    ph = 16.0
                    py = n.y + r + 5.0

                    pill_bg = QColor("#DCFCE7") if n.initial_tokens > 0 else QColor("#FFEDD5")
                    pill_bd = QColor("#86EFAC") if n.initial_tokens > 0 else QColor("#FDBA74")
                    pill_fg = QColor("#166534") if n.initial_tokens > 0 else QColor("#9A3412")

                    pill_path = QPainterPath()
                    pill_path.addRoundedRect(QRectF(n.x - pw / 2.0, py, pw, ph), 8.0, 8.0)
                    pill_item = QGraphicsPathItem(pill_path)
                    pill_item.setBrush(QBrush(pill_bg))
                    pill_item.setPen(QPen(pill_bd, 0.9))
                    _reg(pill_item, 10.1)

                    p_txt.setBrush(QBrush(pill_fg))
                    p_txt.setPos(n.x - br.width() / 2.0, py + (ph - br.height()) / 2.0)
                    _reg(p_txt, 10.5)
                else:
                    # Place ID centered INSIDE circle for crystal-clear textbook legibility
                    f_id = QFont(MONO_FONT_FAMILY)
                    f_id.setPixelSize(9 if len(n.display_label) >= 4 else 10)
                    f_id.setWeight(QFont.Weight.DemiBold)
                    p_txt = QGraphicsSimpleTextItem(n.display_label)
                    p_txt.setFont(f_id)
                    p_txt.setBrush(QBrush(QColor("#334155")))
                    br = p_txt.boundingRect()
                    p_txt.setPos(n.x - br.width() / 2.0, n.y - br.height() / 2.0)
                    _reg(p_txt, 10.5)

            elif n.kind == "silent":
                fill_c = QColor("#1E3A8A") if n.is_redo_loop else QColor("#1E293B")
                stroke_c = QColor("#1D4ED8") if n.is_redo_loop else QColor("#0F172A")
                rect_path = QPainterPath()
                rect_path.addRoundedRect(
                    QRectF(n.x - n.width / 2.0, n.y - n.height / 2.0, n.width, n.height),
                    2.0,
                    2.0,
                )
                box = QGraphicsPathItem(rect_path)
                box.setBrush(QBrush(fill_c))
                box.setPen(QPen(stroke_c, 1.3))
                _reg(box, 10.0)

                tau = QGraphicsSimpleTextItem("τ")
                tau.setFont(font_tau)
                tau.setBrush(QBrush(QColor("#FFFFFF")))
                br = tau.boundingRect()
                tau.setPos(n.x - br.width() / 2.0, n.y - br.height() / 2.0)
                _reg(tau, 10.5)

            else:
                fill_hex, stroke_hex, txt_hex, accent_hex = _disco_transition_colors(
                    n.heat_ratio, n.is_isolated
                )
                rx = n.x - n.width / 2.0
                ry = n.y - n.height / 2.0
                rect_path = QPainterPath()
                rect_path.addRoundedRect(QRectF(rx, ry, n.width, n.height), 2.5, 2.5)
                box = QGraphicsPathItem(rect_path)
                box.setBrush(QBrush(QColor(fill_hex)))
                pen_box = QPen(
                    QColor(stroke_hex),
                    1.7,
                    Qt.PenStyle.DashLine if n.is_isolated else Qt.PenStyle.SolidLine,
                )
                box.setPen(pen_box)
                _reg(box, 10.0)

                # Left frequency accent bar
                acc_path = QPainterPath()
                acc_path.addRoundedRect(QRectF(rx + 0.9, ry + 0.9, 4.5, n.height - 1.8), 1.0, 1.0)
                acc_item = QGraphicsPathItem(acc_path)
                acc_item.setBrush(QBrush(QColor(accent_hex)))
                acc_item.setPen(QPen(Qt.PenStyle.NoPen))
                _reg(acc_item, 10.2)

                disp = n.display_label if len(n.display_label) <= 28 else (n.display_label[:26] + "…")
                txt = QGraphicsSimpleTextItem(disp)
                txt.setFont(font_trans)
                txt.setBrush(QBrush(QColor(txt_hex)))
                br = txt.boundingRect()
                cx_txt = n.x + 2.0

                if n.sub_label:
                    txt.setPos(cx_txt - br.width() / 2.0, n.y - br.height() - 0.5)
                    sub_txt = f"{n.sub_label} · Terisolasi" if n.is_isolated else n.sub_label
                    sub_item = QGraphicsSimpleTextItem(sub_txt)
                    sub_item.setFont(font_freq)
                    sub_item.setBrush(QBrush(QColor("#B91C1C" if n.is_isolated else "#475569")))
                    sbr = sub_item.boundingRect()
                    sub_item.setPos(cx_txt - sbr.width() / 2.0, n.y + 1.5)
                    _reg(sub_item, 10.5)
                else:
                    txt.setPos(cx_txt - br.width() / 2.0, n.y - br.height() / 2.0)

                _reg(txt, 10.5)

            self._node_items[n.node_id] = created

        bounds = self.scene.itemsBoundingRect().adjusted(-28.0, -24.0, 28.0, 28.0)
        self.scene.setSceneRect(bounds)
        self._set_controls_enabled(True)
        self._needs_initial_fit = not self.isVisible()
        self.fit_to_view()
        # Re-fit after Qt settles stacked widget / scrollbar geometry so nothing is ever clipped
        QTimer.singleShot(0, self.fit_to_view)

    def _on_node_clicked(self, nid: str) -> None:
        if nid == self._selected_nid:
            self.clear_highlight()
            return
        node = self._node_map.get(nid)
        if node is None:
            return
        self._selected_nid = nid

        # Remove old selection halo if any
        if self._halo_item is not None:
            self.scene.removeItem(self._halo_item)
            self._halo_item = None

        # Draw crisp selection focus halo behind selected node
        if node.kind == "place":
            r = node.width / 2.0 + 5.0
            halo = QGraphicsEllipseItem(node.x - r, node.y - r, r * 2.0, r * 2.0)
            halo.setBrush(QBrush(QColor(37, 99, 235, 28)))
            halo.setPen(QPen(QColor("#2563EB"), 2.0, Qt.PenStyle.DashLine))
            halo.setZValue(9.0)
            self.scene.addItem(halo)
            self._halo_item = halo
        else:
            pad = 5.0
            hp = QPainterPath()
            hp.addRoundedRect(
                QRectF(
                    node.x - node.width / 2.0 - pad,
                    node.y - node.height / 2.0 - pad,
                    node.width + pad * 2.0,
                    node.height + pad * 2.0,
                ),
                5.0,
                5.0,
            )
            halo_p = QGraphicsPathItem(hp)
            halo_p.setBrush(QBrush(QColor(37, 99, 235, 24)))
            halo_p.setPen(QPen(QColor("#2563EB"), 2.0, Qt.PenStyle.DashLine))
            halo_p.setZValue(9.0)
            self.scene.addItem(halo_p)
            self._halo_item = halo_p

        # Highlight incident incoming (emerald) & outgoing (cobalt) arcs; dim unrelated elements
        neighbors: set[str] = {nid}
        in_names: list[str] = []
        out_names: list[str] = []

        def _fmt_ref(other_id: str) -> str:
            on = self._node_map.get(other_id)
            if on is None:
                return other_id
            return on.display_label if on.kind != "silent" else f"τ({on.role_summary.split()[0]})"

        for e, p_item, arr_item, extra_items in self._edge_entries:
            is_in = e.target_id == nid
            is_out = e.source_id == nid
            if is_in or is_out:
                if is_in:
                    neighbors.add(e.source_id)
                    in_names.append(_fmt_ref(e.source_id))
                if is_out:
                    neighbors.add(e.target_id)
                    out_names.append(_fmt_ref(e.target_id))
                hl_col = QColor("#15803D") if (is_in and not is_out) else QColor("#2563EB")
                pen = QPen(
                    hl_col,
                    2.4,
                    Qt.PenStyle.DashLine if e.is_back_edge else Qt.PenStyle.SolidLine,
                )
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p_item.setPen(pen)
                p_item.setOpacity(1.0)
                p_item.setZValue(6.0)
                if arr_item is not None:
                    arr_item.setPen(QPen(hl_col, 1.0))
                    arr_item.setBrush(QBrush(hl_col))
                    arr_item.setOpacity(1.0)
                    arr_item.setZValue(6.5)
                for ex in extra_items:
                    ex.setOpacity(1.0)
            else:
                base_col = QColor("#2563EB") if e.is_back_edge else QColor("#475569")
                pen = QPen(
                    base_col,
                    1.3,
                    Qt.PenStyle.DashLine if e.is_back_edge else Qt.PenStyle.SolidLine,
                )
                p_item.setPen(pen)
                p_item.setOpacity(0.16)
                p_item.setZValue(2.0)
                if arr_item is not None:
                    arr_item.setPen(QPen(base_col, 0.8))
                    arr_item.setBrush(QBrush(base_col))
                    arr_item.setOpacity(0.16)
                    arr_item.setZValue(2.5)
                for ex in extra_items:
                    ex.setOpacity(0.16)

        for other_id, items in self._node_items.items():
            op = 1.0 if other_id in neighbors else 0.35
            for it in items:
                it.setOpacity(op)

        # Update inspector strip with plain-Indonesian explanation
        kind_tag = (
            "Place"
            if node.kind == "place"
            else ("Silent Transition τ" if node.kind == "silent" else "Transition")
        )
        in_str = ", ".join(in_names[:4]) + (f" (+{len(in_names) - 4})" if len(in_names) > 4 else "")
        out_str = ", ".join(out_names[:4]) + (f" (+{len(out_names) - 4})" if len(out_names) > 4 else "")
        lbl_core = node.display_label if node.kind != "silent" else node.role_summary
        self.lbl_marking_summary.setText(
            f"[{kind_tag}] {lbl_core}  ·  Masuk: {in_str or '—'}  →  Keluar: {out_str or '—'}"
        )
        self.btn_clear_hl.setVisible(True)
        self.lbl_tip_hint.setVisible(False)

    def clear_highlight(self) -> None:
        if self._halo_item is not None:
            self.scene.removeItem(self._halo_item)
            self._halo_item = None
        if self._selected_nid is None:
            return
        self._selected_nid = None

        for e, p_item, arr_item, extra_items in self._edge_entries:
            base_col = QColor("#2563EB") if e.is_back_edge else QColor("#475569")
            pen = QPen(
                base_col,
                1.5,
                Qt.PenStyle.DashLine if e.is_back_edge else Qt.PenStyle.SolidLine,
            )
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p_item.setPen(pen)
            p_item.setOpacity(1.0)
            p_item.setZValue(2.0)
            if arr_item is not None:
                arr_item.setPen(QPen(base_col, 0.8))
                arr_item.setBrush(QBrush(base_col))
                arr_item.setOpacity(1.0)
                arr_item.setZValue(2.5)
            for ex in extra_items:
                ex.setOpacity(1.0)

        for items in self._node_items.values():
            for it in items:
                it.setOpacity(1.0)

        self.lbl_marking_summary.setText(self._base_marking_summary)
        self.btn_clear_hl.setVisible(False)
        self.lbl_tip_hint.setVisible(True)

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
