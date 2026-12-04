# Catatan Revisi Tahap 1 & Refaktor Arsitektur General-Purpose

Dokumen ini merangkum penyempurnaan aplikasi dari **Tahap 1** menuju **Tahap 2** sesuai prasyarat Bagian 2 *Instruksi Proyek Kelompok Tahap 2*.

---

## 1. Ringkasan Masukan & Penyempurnaan yang Dilakukan

| No | Aspek Evaluasi / Masukan Tahap 1 | Perubahan yang Diterapkan pada Kode | Bukti Uji Ulang |
|---|---|---|---|
| 1 | **Desain General-Purpose & Pemetaan Atribut XES** — Pada Tahap 1, validator di `core/loader.py` mengasumsikan skema atribut BPIC17 dan memunculkan peringatan spesifik soal BPIC17 (`11.15` & `11.18`) ketika membuka event log lain (misalnya *Sepsis Cases* yang memakai `org:group`, bukan `org:resource`). | Menambahkan komponen `AttributeMapping`, deteksi otomatis (`auto_detect_mapping`), serta fitur **Ubah pemetaan kolom** (`Case ID`, `Activity`, `Timestamp`) langsung di GUI halaman **Data** (`core/loader.py`, `gui/page_data.py`). Pemisahan bersih antara validasi XES umum dan catatan khusus BPIC17 (`bpic17_notes`). | `test_f08_custom_attribute_mapping_and_remap` lulus; impor *Sepsis Cases* (`1.050 case`, `15.214 event`, `16 aktivitas`, `26 org:group`) berjalan bersih tanpa peringatan palsu. |
| 2 | **Pencegahan Data Lama Tertinggal Saat Gagal Impor / Eksekusi** — Pada Tahap 1, apabila pengguna sudah memuat satu log lalu gagal membuka berkas kedua yang rusak, tampilan ringkasan log pertama masih terlihat di halaman lain. | Menambahkan mekanisme reset menyeluruh (`_clear_all_pages_on_failure` di `gui/main_window.py` dan `clear_active_result` di `gui/page_discovery.py`) sehingga kegagalan impor maupun kegagalan *discovery* selalu membersihkan state lama dan menampilkan pesan kesalahan yang informatif. | `test_invalid_xes_raises_clear_error` dan `test_gui_offscreen_smoke` memverifikasi `engine.log is None` setelah error impor. |
| 3 | **Fleksibilitas Analisis Umum (Varian Trace & Satuan Durasi Menit)** — Pada log klinis seperti IGD (*Sepsis Cases*), banyak case berdurasi puluhan menit sehingga satuan `Hari` saja kurang representatif; selain itu analisis umum membutuhkan ringkasan varian alur aktivitas. | Memperluas `core/overview.py` dan `gui/page_overview.py` dengan tab **Varian** (frekuensi urutan aktivitas unik) serta pilihan satuan durasi **Hari / Jam / Menit**, plus dukungan tampilan otomatis kolom `org:group` pada *Case Explorer* (`gui/table_models.py`). | Teruji pada *Sepsis Cases* (846 varian teridentifikasi otomatis) maupun *BPIC17* / log sintetis. |
| 4 | **Modularisasi & Kompatibilitas Fitur Tahap 1 (`F01–F07`)** — Seluruh soal latihan BPIC17 wajib tetap berfungsi dalam satu aplikasi desktop terintegrasi. | Mempertahankan seluruh modul `analyzer_11_7.py`, `analyzer_11_15_18.py`, dan `analyzer_11_22.py` pada halaman **Soal BPIC17** dengan pemberitahuan kontekstual otomatis apabila berkas aktif bukan BPIC17. | Seluruh 12 pengujian asli Tahap 1 (`tests/test_analyzers.py`) tetap lulus 100% tanpa perubahan perilaku jawaban. |
| 5 | **Reproduktibilitas Pengujian Otomatis (`pytest`) di Windows** — Menjalankan `pytest` tanpa konfigurasi rootdir berisiko menelusuri direktori induk `D:\` pada Windows. | Menambahkan `pyproject.toml` dengan `testpaths = ["tests"]` dan `pythonpath = ["."]`, serta memperbarui `requirements.txt` (`pulp[cbc]` untuk solver ILP Woflan PM4Py). | Eksekusi `.\.venv\Scripts\pytest.exe -v` langsung mengenali root proyek dan meluluskan **20/20 unit test**. |

---

## 2. Bukti Uji Ulang Otomatis (`pytest`)

Perintah verifikasi ulang untuk fitur Tahap 1 (`F01–F07`) dan fitur baru Tahap 2 (`F08–F12`):

```powershell
cd d:\SMT5\DATMIN\bpic17-analyzer
.\.venv\Scripts\pytest.exe -v
```

Hasil pengujian:
- `tests/test_analyzers.py` (**12/12 PASSED**): Memastikan seluruh perhitungan *Exercise 11.7 A–E*, *11.15*, *11.18*, *11.22*, *edge cases* resource kosong, *eventually follows*, reproduktibilitas reload XES, dan ekspor CSV Tahap 1 tetap akurat 100%.
- `tests/test_discovery_tahap2.py` (**8/8 PASSED**): Memastikan pemetaan atribut fleksibel (`F08`), konsistensi subset *Alpha Miner* & *Inductive Miner* (`F09`), ekspor visualisasi Petri net SVG/PNG (`F10`), pembacaan tuple `(bool, dict)` & batas waktu *Soundness* (`F11`), penanganan `N/A` pada metrik kualitas (`F12`), serta *smoke test* seluruh 6 halaman GUI desktop.
