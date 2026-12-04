"""About dialog showing exact Python, PM4Py, pandas, and PySide6 versions for reproducibility."""

from __future__ import annotations

import platform
import sys

import numpy as np
import pandas as pd
import pm4py
import PySide6
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFrame, QGridLayout, QLabel, QVBoxLayout

APP_VERSION = "2.0.0"


class AboutDialog(QDialog):
    """Dialog Tentang: menampilkan versi Python, PM4Py, dan dependency utama untuk reproduktibilitas."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tentang PM4Py Process Mining Studio")
        self.setFixedWidth(500)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 24, 24, 20)
        lay.setSpacing(14)

        title = QLabel("PM4Py Process Mining Studio")
        title.setProperty("role", "pageTitle")
        lay.addWidget(title)

        desc = QLabel(
            "Aplikasi desktop process mining general-purpose berbasis Python & PM4Py: "
            "eksplorasi XES umum, Process Discovery (Alpha Miner & Inductive Miner), pemeriksaan "
            "Soundness, evaluasi 4 dimensi kualitas model (Exercise 11.10 Sepsis), serta analisis "
            "latihan BPIC17 (Tahap 1)."
        )
        desc.setWordWrap(True)
        desc.setProperty("role", "pageDesc")
        lay.addWidget(desc)

        env_card = QFrame()
        env_card.setProperty("card", "true")
        env_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ec_lay = QVBoxLayout(env_card)
        ec_lay.setContentsMargins(16, 14, 16, 14)
        ec_lay.setSpacing(10)

        env_hdr = QLabel("Lingkungan & Reproduktibilitas")
        env_hdr.setProperty("role", "sectionTitle")
        ec_lay.addWidget(env_hdr)

        grid = QGridLayout()
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(6)
        rows = [
            ("Versi Aplikasi", APP_VERSION),
            ("Python", f"{sys.version.split()[0]} ({platform.architecture()[0]})"),
            ("PM4Py", getattr(pm4py, "__version__", "unknown")),
            ("Pandas", pd.__version__),
            ("NumPy", np.__version__),
            ("PySide6 (Qt)", PySide6.__version__),
            ("Sistem Operasi", f"{platform.system()} {platform.release()}"),
        ]
        for idx, (k, v) in enumerate(rows):
            kl = QLabel(k)
            kl.setProperty("role", "muted")
            vl = QLabel(v)
            vl.setProperty("role", "mono")
            vl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(kl, idx, 0)
            grid.addWidget(vl, idx, 1)
        ec_lay.addLayout(grid)
        lay.addWidget(env_card)

        team = QLabel("Proyek Kelompok Process Mining — Tahap 1 & Tahap 2")
        team.setProperty("role", "muted")
        team.setWordWrap(True)
        lay.addWidget(team)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)
