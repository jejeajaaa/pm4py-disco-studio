"""High-performance Qt table model backed by numpy arrays with instant vectorized search & sort."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QPen
from PySide6.QtWidgets import QHeaderView, QStyledItemDelegate, QTableView

from core.models import format_float_id, format_int_id
from gui.style import COLORS

MONO_HINTS = (
    "case id",
    "timestamp",
    "waktu",
    "mulai",
    "selesai",
    "resource",
    "offerid",
    "eventid",
)


class DataFrameTableModel(QAbstractTableModel):
    """Fast QAbstractTableModel using direct numpy column arrays + vectorized search & sort.

    Avoids QSortFilterProxyModel Python-per-row overhead so 31,509+ row tables switch,
    search, sort, and scroll in single-digit milliseconds.
    """

    def __init__(
        self,
        df: pd.DataFrame | None = None,
        highlight_rows: set[int] | None = None,
        float_decimals: int = 2,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._full_df = df.reset_index(drop=True) if df is not None else pd.DataFrame()
        self._view_df = self._full_df
        self._highlight_rows: set[int] = set(highlight_rows) if highlight_rows else set()
        self._float_decimals = float_decimals
        self._search_query = ""
        self._sort_col: int = -1
        self._sort_order: Qt.SortOrder = Qt.SortOrder.AscendingOrder

        self._mono_font = QFont("Cascadia Mono")
        self._mono_font.setPixelSize(12)
        self._mono_font.setStyleHint(QFont.StyleHint.Monospace)
        self._hl_brush = QBrush(QColor(COLORS["trace_highlight"]))
        self._muted_brush = QBrush(QColor(COLORS["text_muted"]))

        self._col_names: list[str] = []
        self._col_arrays: list[np.ndarray] = []
        self._is_numeric: list[bool] = []
        self._is_int: list[bool] = []
        self._is_dt: list[bool] = []
        self._is_mono: list[bool] = []
        self._col_max: list[float] = []
        self._show_bar: list[bool] = []
        self._rebuild_arrays()

    def _rebuild_arrays(self) -> None:
        df = self._view_df
        self._col_names = [str(c) for c in df.columns]
        self._col_arrays = []
        self._is_numeric = []
        self._is_int = []
        self._is_dt = []
        self._is_mono = []
        self._col_max = []
        self._show_bar = []
        for col in df.columns:
            ser = df[col]
            dtype = ser.dtype
            is_dt = isinstance(dtype, pd.DatetimeTZDtype) or pd.api.types.is_datetime64_any_dtype(dtype)
            is_int = pd.api.types.is_integer_dtype(dtype)
            is_num = (
                pd.api.types.is_numeric_dtype(dtype)
                and not pd.api.types.is_bool_dtype(dtype)
                and not is_dt
            )
            self._is_dt.append(is_dt)
            self._is_int.append(is_int)
            self._is_numeric.append(is_num)
            low = str(col).lower()
            self._is_mono.append(any(h in low for h in MONO_HINTS))

            # Enable Disco inline bar for frequency/duration/percentage numeric columns (not index/# or position)
            can_bar = is_num and low not in ("#", "posisi", "panjang trace") and len(ser) > 0
            self._show_bar.append(can_bar)
            if can_bar:
                try:
                    mx = float(np.nanmax(ser.to_numpy(dtype=np.float64, copy=False)))
                    self._col_max.append(mx if mx > 0 else 0.0)
                except Exception:
                    self._col_max.append(0.0)
            else:
                self._col_max.append(0.0)

            if is_dt:
                self._col_arrays.append(ser)
            else:
                self._col_arrays.append(ser.to_numpy(copy=False))

    def set_dataframe(
        self,
        df: pd.DataFrame | None,
        highlight_rows: set[int] | None = None,
        float_decimals: int | None = None,
    ) -> None:
        self.beginResetModel()
        self._full_df = df.reset_index(drop=True) if df is not None else pd.DataFrame()
        self._highlight_rows = set(highlight_rows) if highlight_rows else set()
        if float_decimals is not None:
            self._float_decimals = float_decimals
        self._search_query = ""
        self._sort_col = -1
        self._view_df = self._full_df
        self._rebuild_arrays()
        self.endResetModel()

    def set_search_text(self, text: str, search_cols: list[int] | None = None) -> None:
        """Vectorized case-insensitive substring filter (~5-10ms on 31,509 rows)."""
        q = text.strip().lower()
        if q == self._search_query:
            return
        self._search_query = q
        self.beginResetModel()
        if not q or self._full_df.empty:
            self._view_df = self._full_df
        else:
            df = self._full_df
            cols = (
                [df.columns[i] for i in search_cols if 0 <= i < len(df.columns)]
                if search_cols
                else list(df.columns)
            )
            mask = np.zeros(len(df), dtype=bool)
            for col in cols:
                ser = df[col]
                # Fast vectorized string match (skip pure floats if query has letters)
                if pd.api.types.is_numeric_dtype(ser.dtype) and any(ch.isalpha() for ch in q):
                    continue
                s = ser.astype(str).str.lower()
                mask |= s.str.contains(q, regex=False, na=False).to_numpy()
            self._view_df = df.loc[mask].reset_index(drop=True)

        if 0 <= self._sort_col < len(self._view_df.columns) and not self._view_df.empty:
            col_name = self._view_df.columns[self._sort_col]
            asc = self._sort_order == Qt.SortOrder.AscendingOrder
            self._view_df = self._view_df.sort_values(
                by=col_name, ascending=asc, kind="mergesort", na_position="last"
            ).reset_index(drop=True)

        self._rebuild_arrays()
        self.endResetModel()

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        """Native pandas/numpy mergesort (~6ms on 31,509 rows instead of Qt Python sort)."""
        if self._view_df.empty or column < 0 or column >= len(self._view_df.columns):
            return
        self._sort_col = column
        self._sort_order = order
        col_name = self._view_df.columns[column]
        asc = order == Qt.SortOrder.AscendingOrder
        self.layoutAboutToBeChanged.emit()
        self._view_df = self._view_df.sort_values(
            by=col_name, ascending=asc, kind="mergesort", na_position="last"
        ).reset_index(drop=True)
        self._rebuild_arrays()
        self.layoutChanged.emit()

    @property
    def dataframe(self) -> pd.DataFrame:
        return self._view_df

    @property
    def total_unfiltered_rows(self) -> int:
        return len(self._full_df)

    def get_cell_raw(self, row: int, col: int) -> Any:
        if 0 <= row < len(self._view_df) and 0 <= col < len(self._col_arrays):
            arr = self._col_arrays[col]
            return arr.iloc[row] if self._is_dt[col] else arr[row]
        return None

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._view_df)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._col_names)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self._col_names):
                return self._col_names[section]
            if orientation == Qt.Orientation.Vertical:
                return str(section + 1)
        elif role == Qt.ItemDataRole.TextAlignmentRole and orientation == Qt.Orientation.Horizontal:
            if 0 <= section < len(self._is_numeric) and self._is_numeric[section]:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row = index.row()
        col = index.column()

        if role == Qt.ItemDataRole.DisplayRole:
            arr = self._col_arrays[col]
            if self._is_dt[col]:
                val = arr.iloc[row]
                return "" if pd.isna(val) else val.strftime("%Y-%m-%d %H:%M:%S")
            val = arr[row]
            if val is None or (isinstance(val, float) and np.isnan(val)):
                return ""
            if self._is_int[col]:
                return format_int_id(int(val))
            if self._is_numeric[col]:
                return format_float_id(float(val), self._float_decimals)
            if val is pd.NA:
                return ""
            return str(val)

        if role == Qt.ItemDataRole.BackgroundRole:
            if self._highlight_rows and row in self._highlight_rows:
                return self._hl_brush
            return None

        if role == Qt.ItemDataRole.FontRole:
            if self._is_mono[col]:
                return self._mono_font
            return None

        if role == Qt.ItemDataRole.TextAlignmentRole:
            if self._is_numeric[col]:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        if role == Qt.ItemDataRole.ForegroundRole:
            if self._col_names[col] == "#":
                return self._muted_brush
            return None

        if role == Qt.ItemDataRole.UserRole:
            if 0 <= col < len(self._show_bar) and self._show_bar[col] and self._col_max[col] > 0:
                raw_v = self._col_arrays[col][row]
                if raw_v is not None and not pd.isna(raw_v):
                    return max(0.0, min(1.0, float(raw_v) / self._col_max[col]))
            return None

        return None


class _RowSeparatorDelegate(QStyledItemDelegate):
    """Fluxicon Disco table delegate rendering crisp medium-blue inline bars (#7399D0) + subtle row borders."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._pen = QPen(QColor("#E2E6EE"), 1)
        self._bar_brush = QBrush(QColor(115, 153, 208, 125))
        self._bar_brush_sel = QBrush(QColor(255, 255, 255, 85))

    def paint(self, painter, option, index) -> None:
        ratio = index.data(Qt.ItemDataRole.UserRole)
        if isinstance(ratio, float) and ratio > 0.005:
            painter.save()
            r = option.rect.adjusted(2, 4, -2, -4)
            bar_w = max(3, int(round(r.width() * ratio)))
            bar_rect = r.adjusted(r.width() - bar_w, 0, 0, 0)
            from PySide6.QtWidgets import QStyle
            is_sel = bool(option.state & QStyle.StateFlag.State_Selected)
            painter.setBrush(self._bar_brush_sel if is_sel else self._bar_brush)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRect(bar_rect)
            painter.restore()

        super().paint(painter, option, index)
        painter.save()
        painter.setPen(self._pen)
        r = option.rect
        painter.drawLine(r.left(), r.bottom(), r.right(), r.bottom())
        painter.restore()


def configure_fast_table(
    table: QTableView,
    model: DataFrameTableModel,
    row_height: int = 26,
    sample_rows: int = 40,
) -> None:
    """Size columns in O(sample_rows) (~1ms) instead of ResizeToContents O(all_rows)."""
    table.setShowGrid(False)
    table.setAlternatingRowColors(True)
    table.setWordWrap(False)
    if not isinstance(table.itemDelegate(), _RowSeparatorDelegate):
        table.setItemDelegate(_RowSeparatorDelegate(table))

    vh = table.verticalHeader()
    vh.setVisible(False)
    vh.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    vh.setDefaultSectionSize(row_height)

    hh = table.horizontalHeader()
    hh.setStretchLastSection(True)
    col_count = model.columnCount()
    if col_count == 0:
        return

    fm_body = table.fontMetrics()
    fm_mono = QFontMetrics(model._mono_font)
    n_sample = min(sample_rows, model.rowCount())

    for col in range(col_count):
        hh.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
        hdr_text = str(model.headerData(col, Qt.Orientation.Horizontal) or "")
        fm = fm_mono if model._is_mono[col] else fm_body
        max_px = fm_body.horizontalAdvance(hdr_text) + 36
        for r in range(n_sample):
            idx = model.index(r, col)
            txt = str(model.data(idx, Qt.ItemDataRole.DisplayRole) or "")
            if len(txt) > 60:
                txt = txt[:60]
            px = fm.horizontalAdvance(txt) + 28
            if px > max_px:
                max_px = px
        width = max(56, min(max_px, 340))
        if hdr_text == "#":
            width = 48
        table.setColumnWidth(col, width)


def format_trace_for_display(trace_df: pd.DataFrame, show_extra_attrs: bool = False) -> pd.DataFrame:
    """Format a case trace DataFrame with standard columns (#, Timestamp, Aktivitas, Lifecycle, Resource)."""
    if trace_df is None or trace_df.empty:
        return pd.DataFrame(columns=["#", "Timestamp", "Aktivitas", "Lifecycle", "Resource"])

    data: dict[str, Any] = {}
    if "_pos_in_case" in trace_df.columns:
        data["#"] = (trace_df["_pos_in_case"].to_numpy(dtype=np.int64) + 1)
    else:
        data["#"] = np.arange(1, len(trace_df) + 1, dtype=np.int64)

    ts_reset = trace_df["time:timestamp"].reset_index(drop=True)
    data["Timestamp"] = ts_reset
    data["Aktivitas"] = trace_df["concept:name"].to_numpy(copy=False)

    # Compute relative step duration (Fluxicon Disco trace timeline style)
    deltas: list[str] = []
    if len(ts_reset) > 0:
        ts_list = ts_reset.tolist()
        for i in range(len(ts_list)):
            if i == 0:
                deltas.append("start")
            else:
                sec = max(0.0, (ts_list[i] - ts_list[i - 1]).total_seconds())
                if sec < 60:
                    deltas.append(f"+{int(round(sec))} dtk")
                elif sec < 3600:
                    deltas.append(f"+{format_float_id(sec / 60.0, 1)} mnt")
                elif sec < 86400:
                    deltas.append(f"+{format_float_id(sec / 3600.0, 1)} jam")
                else:
                    deltas.append(f"+{format_float_id(sec / 86400.0, 1)} hari")
    data["Δ Waktu"] = deltas

    if "lifecycle:transition" in trace_df.columns:
        data["Lifecycle"] = trace_df["lifecycle:transition"].fillna("").to_numpy(copy=False)
    else:
        data["Lifecycle"] = ["-"] * len(trace_df)

    if "org:resource" in trace_df.columns:
        data["Resource"] = trace_df["org:resource"].fillna("").to_numpy(copy=False)
    elif "org:group" in trace_df.columns:
        data["Resource"] = trace_df["org:group"].fillna("").to_numpy(copy=False)
    else:
        data["Resource"] = ["-"] * len(trace_df)

    if show_extra_attrs:
        skip = {
            "case:concept:name",
            "concept:name",
            "time:timestamp",
            "lifecycle:transition",
            "org:resource",
            "_orig_idx",
            "_pos_in_case",
        }
        if "org:resource" not in trace_df.columns and "org:group" in trace_df.columns:
            skip.add("org:group")
        for col in trace_df.columns:
            if col in skip or str(col).startswith("_"):
                continue
            data[str(col)] = trace_df[col].fillna("").astype(str).to_numpy(copy=False)

    return pd.DataFrame(data)
