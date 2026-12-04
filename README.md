# PM4Py Process Mining Studio — Proyek Kelompok Tahap 1 & Tahap 2

Aplikasi desktop **general-purpose Process Mining** berbasis **Python + PM4Py + PySide6** untuk:
- **Eksplorasi Event Log XES Umum (`F01`, `F02`, `F07`, `F08`)**: Impor berkas `.xes` / `.xes.gz`, pemetaan atribut fleksibel (`Case ID`, `Activity`, `Timestamp`), ringkasan metrik dasar, frekuensi aktivitas, varian alur trace, durasi per case (Hari / Jam / Menit), serta *Case Explorer* interaktif.
- **Process Discovery & Evaluasi Kualitas Model — Tahap 2 (`F09–F12` · Studi Kasus Exercise 11.10 *Sepsis Cases*)**: Penemuan model proses menggunakan **Alpha Miner** dan **Inductive Miner** via PM4Py, visualisasi **Petri net** interaktif (*place*, *transition*, *silent transition* `τ`, *arc*, *initial & final marking*) lengkap dengan *zoom / pan / fit* dan ekspor gambar **SVG / PNG**, pemeriksaan **Correctness (Soundness / Woflan)**, serta pengukuran **4 dimensi kualitas model** (*Fitness*, *Precision*, *Generalization*, *Simplicity*) beserta interpretasinya.
- **Analisis Latihan BPIC17 — Tahap 1 (`F03–F06`)**: Menjawab secara dinamis *Exercise 11.7 A–E*, *11.15*, *11.18*, dan *11.22* pada dataset *BPI Challenge 2017* lengkap dengan bukti event (*case evidence*) dan ekspor CSV bermetadata.

Seluruh discovery, pemeriksaan soundness, evaluasi kualitas model, dan analisis log dihitung langsung menggunakan fungsi resmi **PM4Py** dari berkas yang dimuat lewat GUI (**tanpa nilai jawaban atau nama aktivitas *hard-coded*** pada fitur umum).

---

## Ringkasan Fitur (`F01–F12`)

| Kode | Fitur | Halaman GUI |
|---|---|---|
| **F01 & F08** | Impor berkas `.xes` / `.xes.gz` (dialog & *drag-and-drop*), pemetaan kolom atribut (`case:concept:name`, `concept:name`, `time:timestamp`), ringkasan status log, validasi atribut, & pesan error informatif dengan pembersihan state otomatis | **Data** |
| **F02** | Statistik event log umum: jumlah case, event, aktivitas, varian trace, rentang waktu, rata-rata & median durasi (Hari / Jam / Menit), tabel frekuensi aktivitas, tabel varian, & tabel durasi per case | **Ringkasan** |
| **F09** | *Process Discovery* via GUI menggunakan **Alpha Miner** (`pm4py.discover_petri_net_alpha`) dan **Inductive Miner** (`pm4py.discover_petri_net_inductive`, baseline `noise_threshold=0.0`) pada log utuh atau *subset* berbasis case yang identik | **Discovery** |
| **F10** | Visualisasi Petri net di dalam aplikasi (*place*, *transition*, *silent* `τ`, *arc*, *initial marking* `●`, *final marking* `◎`), dilengkapi kontrol *Zoom In/Out*, *100%*, *Fit*, *drag pan*, *hover tooltip*, serta ekspor **SVG** dan **PNG** tanpa wajib instalasi eksternal | **Discovery** |
| **F11** | Pemeriksaan *Correctness / Soundness* menggunakan `pm4py.check_soundness(net, im, fm)` dengan pembacaan akurat pasangan `(bool, diagnostics)` menjadi status `Sound`, `Not Sound`, atau `N/A` beserta diagnostik Woflan | **Discovery** |
| **F12** | Pengukuran 4 dimensi kualitas model menggunakan fungsi evaluasi bawaan PM4Py (`fitness_token_based_replay` → `log_fitness`, `precision_token_based_replay`, `generalization_tbr`, `simplicity_petri_net`) dengan penanganan kegagalan `N/A` + alasan (bukan nilai `0`) | **Discovery** |
| **F03–F06** | Modul latihan *BPI Challenge 2017* (*Exercise 11.7 A–E*, *11.15*, *11.18*, *11.22*) yang tetap dipertahankan penuh dari Tahap 1 | **Soal BPIC17** |
| **F07** | *Case Explorer* umum dengan pencarian Case ID, tampilan atribut tambahan XES (`org:resource` / `org:group`), serta ekspor CSV bermetadata (evaluasi discovery Tahap 2 & jawaban/bukti Tahap 1) | **Kasus** & **Ekspor** |

---

## Struktur Folder

```text
bpic17-analyzer/
├── main.py                              # Entry point aplikasi desktop PySide6
├── run.bat                              # Peluncur cepat Windows
├── pyproject.toml                       # Konfigurasi proyek & pytest rootdir
├── requirements.txt                     # Daftar dependency Python (PM4Py, PySide6, PuLP CBC, dll.)
├── README.md                            # Petunjuk instalasi & penggunaan aplikasi
├── docs/
│   ├── REVISI_TAHAP_1.md                # Catatan revisi Tahap 1, perubahan general-purpose, & bukti uji ulang
│   └── DOKUMENTASI_TEKNIS_DAN_EKSPERIMEN_TAHAP_2.md  # Konfigurasi eksperimen Sepsis 11.10, hasil metrik, & panduan demo
├── core/                                # Komponen logika bisnis & PM4Py (terpisah dari GUI, dapat digunakan ulang)
│   ├── models.py                        # Struktur data EventLogData, AttributeMapping, DiscoveryModelResult, dll.
│   ├── loader.py                        # F01 & F08: Impor XES PM4Py, pemetaan kolom, urutan event deterministik
│   ├── overview.py                      # F02: Statistik umum, frekuensi aktivitas, varian trace, & durasi
│   ├── discovery.py                     # F09, F11, F12: Alpha & Inductive Miner, Soundness, & 4 metrik kualitas
│   ├── soundness_worker.py              # Subprocess worker terisolasi untuk pm4py.check_soundness (Woflan)
│   ├── petri_vis.py                     # F10: Sugiyama layout Petri net & ekspor gambar vektor SVG / PNG
│   ├── analyzer_11_7.py                 # F03: Exercise 11.7 A–E (BPIC17)
│   ├── analyzer_11_15_18.py             # F04 & F05: Exercise 11.15 & 11.18 (BPIC17)
│   ├── analyzer_11_22.py                # F06: Exercise 11.22 (BPIC17)
│   ├── engine.py                        # Orkestrator terpadu untuk log aktif, discovery, dan soal
│   └── exporter.py                      # Ekspor CSV bermetadata (Discovery Tahap 2 & Soal Tahap 1)
├── gui/                                 # Antarmuka grafis desktop PySide6
│   ├── style.py                         # Token warna, tipografi, & QSS terpusat
│   ├── icons.py                         # Ikon vektor SVG navigasi sidebar
│   ├── workers.py                       # Background QRunnable/QThreadPool worker (non-blocking UI)
│   ├── table_models.py                  # Tabel performa tinggi berbasis NumPy/Pandas
│   ├── petri_viewer.py                  # F10: Kanvas interaktif Petri net (zoom, pan, fit, tooltip, ekspor)
│   ├── page_data.py                     # Halaman Data — Impor XES & Pemetaan Atribut (F01 & F08)
│   ├── page_overview.py                 # Halaman Ringkasan — Statistik, Aktivitas, Varian & Durasi (F02)
│   ├── page_discovery.py                # Halaman Discovery & Evaluasi Kualitas Model (F09–F12)
│   ├── page_kasus.py                    # Halaman Kasus — Case Explorer Umum (F07)
│   ├── page_soal.py                     # Halaman Soal BPIC17 (F03–F06)
│   ├── page_ekspor.py                   # Halaman Ekspor CSV (F07 & F12)
│   ├── dialog_about.py                  # Dialog Tentang & versi lingkungan PM4Py
│   └── main_window.py                   # Jendela utama 6-halaman, status bar, & pintasan keyboard
└── tests/
    ├── synthetic_log.py                 # Generator log sintetis uji
    ├── synthetic_edge_cases.xes         # Berkas XES sintetis uji cepat
    ├── test_analyzers.py                # 12 unit test fitur Tahap 1
    └── test_discovery_tahap2.py         # 8 unit test fitur Tahap 2 (F08–F12 & GUI offscreen smoke test)
```

---

## Instalasi & Cara Menjalankan Aplikasi

Membutuhkan **Python 3.11+** (diuji pada Python 3.13 & PM4Py `2.7.23.15`).

```powershell
# 1. Masuk ke direktori proyek
cd bpic17-analyzer

# 2. Buat virtual environment (bila belum ada)
python -m venv .venv

# 3. Aktifkan virtual environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# 4. Pasang seluruh dependency (termasuk PM4Py, PySide6, dan PuLP CBC solver)
pip install -r requirements.txt

# 5. Jalankan aplikasi desktop
python main.py
```

Atau klik ganda berkas `run.bat` pada Windows setelah `.venv` terpasang.

---

## Alur Penggunaan Studi Kasus Tahap 2 (*Sepsis Cases — Exercise 11.10*)

1. Buka halaman **Data** (`Ctrl+1`), klik **Pilih berkas XES…**, lalu pilih `Sepsis Cases - Event Log.xes` (atau `.xes.gz`). Periksa jumlah case (`1.050`), event (`15.214`), aktivitas (`16`), varian (`846`), serta pemetaan atribut (`case:concept:name`, `concept:name`, `time:timestamp`).
2. Buka halaman **Ringkasan** (`Ctrl+2`) untuk meninjau daftar 16 aktivitas klinis, varian alur pasien, dan durasi per case (dapat diubah satuannya ke Hari / Jam / Menit).
3. Buka halaman **Discovery** (`Ctrl+3`):
   - Pilih **Alpha Miner**, pastikan cakupan `Seluruh Log (Utama)`, lalu klik **Jalankan Discovery & Evaluasi**. Amati struktur Petri net, *initial/final marking*, tombol **Zoom / Fit / Ekspor PNG / Ekspor SVG**, hasil *Soundness* (`Not Sound`), serta keempat metrik kualitas model.
   - Pilih **Inductive Miner** (`noise_threshold = 0.00`), klik **Jalankan Discovery & Evaluasi**, lalu amati Petri net blok paralel, *marking*, hasil *Soundness*, serta keempat metrik kualitas model.
   - *(Opsional — Eksperimen Subset Berbasis Case)*: Ubah cakupan ke `Subset Case (Identik)` (mis. `10 case`) pada kedua algoritma untuk memperlihatkan perbandingan verifikasi Woflan `Sound` secara langsung ketika ruang keadaan (*reachability graph*) masih terbatas.
4. Gunakan halaman **Ekspor** (`Ctrl+6` / `Ctrl+E`) atau tombol **Ekspor Metrik CSV** untuk menyimpan tabel hasil eksperimen bermetadata.

---

## Filter Event Log Umum (Disco-style)

Gunakan tombol **Filter** di bar atas atau pintasan `Ctrl+F` untuk menyusun satu atau lebih kondisi dari atribut XES dan atribut case. Filter mendukung pencocokan teks, kesetaraan, nilai angka, tanggal/waktu, nilai kosong, jumlah event, serta durasi case. Kondisi digabungkan dengan **AND**; untuk rentang tanggal atau angka, tambahkan kondisi batas bawah dan batas atas.

Filter yang aktif memperbarui halaman **Statistics** dan **Cases**, lalu membatasi data yang dipakai halaman **Discovery**. Cakupan filter ditampilkan pada tombol Filter dan label hasil discovery. Tombol **Reset** mengembalikan seluruh case. Soal BPIC17 tetap dihitung terhadap log aktif sesuai definisi latihan.

Halaman **Statistics** menyajikan navigasi Overview / Activity / Resource / Other Attribute, grafik frekuensi, ringkasan metrik, dan tabel Cases / Variants. Pada **Map**, zoom dapat diatur dengan slider dan aktivitas dapat dicari. **Cases** menyediakan tampilan trace Graph atau Table dengan kartu event, timestamp, resource/grup, dan jeda antar-event.

## Menjalankan Pengujian Otomatis (`pytest`)

```powershell
.\.venv\Scripts\pytest.exe -v
```

Seluruh **20 pengujian otomatis** (12 pengujian Tahap 1 + 8 pengujian Tahap 2) memverifikasi kebenaran pemetaan XES, *discovery*, tata letak & ekspor *Petri net*, pembacaan tuple *soundness*, penanganan `N/A` pada metrik kualitas, dan integrasi GUI.
