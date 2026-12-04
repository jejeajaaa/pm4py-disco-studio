# Dokumentasi Teknis, Konfigurasi Eksperimen, dan Interpretasi Hasil — Tahap 2

**Studi Kasus:** *Exercise 11.10* (*Fundamentals of Business Process Management*, Dumas dkk.) — **Sepsis Cases Event Log**

---

## 1. Lingkungan & Konfigurasi Eksperimen

| Parameter Lingkungan / Protokol | Nilai Konfigurasi |
|---|---|
| **Dataset Wajib** | `Sepsis Cases - Event Log.xes` (4TU.ResearchData, `doi:10.4121/uuid:915d2bfb-7e84-49ad-a286-dc35f063a460`) |
| **Jumlah Case / Event / Aktivitas** | **1.050 case** · **15.214 event** · **16 aktivitas unik** · **846 varian trace** |
| **Pemetaan Atribut Utama** | Case ID = `case:concept:name` · Activity = `concept:name` · Timestamp = `time:timestamp` (UTC) |
| **Atribut Organisasi Terdeteksi** | `org:group` (26 grup/departemen klinis unik); `lifecycle:transition` (`complete`) |
| **Kebijakan Preprocessing & Urutan** | Konsisten & identik pada kedua algoritma: pengurutan stabil `mergesort` berdasarkan `time:timestamp` (UTC) dengan *tie-break* posisi asli pada berkas XES |
| **Versi PM4Py** | `2.7.23.15` |
| **Versi Python & GUI** | Python `3.13.7` (64-bit) · PySide6 (Qt6) · Pandas · PuLP + CBC ILP Solver |
| **Parameter Baseline Algoritma** | **Alpha Miner:** pengaturan default (`pm4py.discover_petri_net_alpha(log)`)<br>**Inductive Miner:** `noise_threshold = 0.0` (`pm4py.discover_petri_net_inductive(log, noise_threshold=0.0)`) |

---

## 2. Hasil Eksperimen Utama — Seluruh *Sepsis Log* (1.050 Case, 15.214 Event)

Seluruh angka di bawah berasal langsung dari pemrosesan **PM4Py `2.7.23.15`** melalui aplikasi desktop:

| Aspek / Metrik Evaluasi | Fungsi PM4Py | Alpha Miner (Default) | Inductive Miner (`noise_threshold = 0.0`) |
|---|---|---|---|
| **Case / Event Dievaluasi** | — | 1.050 case / 15.214 event | 1.050 case / 15.214 event |
| **Waktu Discovery Murni** *(tanpa impor & render)* | `discover_petri_net_*` | **0,0256 detik** | **0,4152 detik** |
| **Struktur Petri Net** | — | 6 *place*, 16 *transition* (16 berlabel, 0 silent `τ`), 34 *arc* | 39 *place*, 50 *transition* (16 berlabel, 34 silent `τ`), 116 *arc* |
| **Initial Marking → Final Marking** | — | `[start:1]` → `[end:1]` | `[source:1]` → `[sink:1]` |
| **Correctness · Soundness** | `pm4py.check_soundness(net, im, fm)` | **Not Sound** *(0,0017 dtk)*<br>Diagnostik Woflan: `Petri Net is a not a worflow net.` | **N/A** *(batas waktu Woflan terlampaui)*<br>Penyebab: *state-space explosion* pada *reachability graph* model paralel (39 place, 50 transition) |
| **Fitness (`log_fitness`)** | `pm4py.fitness_token_based_replay` | **0,2659** *(0,265890)*<br>`avg_trace = 0,2940`, `fit_traces = 0,0%` | **1,0000** *(1,000000)*<br>`avg_trace = 1,0000`, `fit_traces = 100,0%` |
| **Precision** | `pm4py.precision_token_based_replay` | **0,4426** *(0,442642)* | **0,2576** *(0,257621)* |
| **Generalization** | `pm4py.generalization_tbr` | **0,9132** *(0,913179)* | **0,9025** *(0,902453)* |
| **Simplicity** | `pm4py.simplicity_petri_net` | **0,4783** *(0,478261)* | **0,6224** *(0,622378)* |

### Catatan Kendala Teknis pada *Full Sepsis Log* & Eksperimen Pengganti Subset Berbasis Case (Sesuai Bagian 3 Poin 3)

Pada **Inductive Miner (`noise_threshold = 0.0`)** atas seluruh *Sepsis Log* (1.050 case, 846 varian unik), keempat metrik kualitas (**Fitness, Precision, Generalization, Simplicity**) berhasil dihitung penuh oleh PM4Py. Namun, pemanggilan `pm4py.check_soundness(net, im, fm)` menjalankan algoritma **Woflan** yang pada tahap verifikasi *liveness* (`step_11`) membangun *reachability graph* eksplisit. Karena model *Inductive Miner* pada log klinis Sepsis memiliki blok konkurensi paralel besar (39 *place*, 50 *transition*, 34 transisi *silent* `τ`), ruang keadaan *marking* meledak secara kombinatorial (*state-space explosion*) sehingga melebihi batas waktu komputasi wajar dan dilaporkan secara jujur sebagai **`N/A`** beserta penyebabnya (tidak diganti dengan `0` ataupun klaim manual).

Sebagai verifikasi pelengkap sesuai **Protokol Eksperimen Bagian 3 Poin 3**, dilakukan pula eksperimen pada **Subset Berbasis Case yang Identik** (`10 case pertama`, 126 event, 13 aktivitas, urutan event identik pada kedua algoritma):

| Aspek / Metrik Evaluasi | Alpha Miner — Subset 10 Case Identik | Inductive Miner (`0.0`) — Subset 10 Case Identik |
|---|---|---|
| **Waktu Discovery Murni** | 0,0124 detik | 0,0220 detik |
| **Struktur Petri Net** | 8 *place*, 13 *transition* (0 `τ`), 20 *arc* | 17 *place*, 26 *transition* (13 berlabel, 13 `τ`), 56 *arc* |
| **Correctness · Soundness** | **Not Sound** (`Petri Net is a not a worflow net.`) | **Sound** *(0,2159 dtk)* — `Petri Net is a workflow net; Every place is covered by s-components; No dead tasks; All tasks are live.` |
| **Fitness (`log_fitness`)** | **0,7174** | **1,0000** (`100%` trace fitting) |
| **Precision** | **0,1270** | **0,2007** |
| **Generalization** | **0,5359** | **0,5707** |
| **Simplicity** | **1,0000** | **0,6232** |

---

## 3. Interpretasi Hasil Soundness & Empat Dimensi Kualitas Model (*Exercise 11.10*)

### A. Evaluasi Model **Alpha Miner** pada *Sepsis Log*
1. **Correctness / Soundness (`Not Sound`)**:
   - Alpha Miner hanya mengandalkan matriks relasi *footprint* langsung (*direct succession*, *causality*, *parallel*, *choice*) tanpa penanganan *short loops* (panjang 1 atau 2), perulangan klinis berulang (misalnya pemeriksaan lab `Leucocytes` dan `CRP` berulang kali), maupun ketergantungan non-lokal.
   - Akibatnya, Petri net yang dihasilkan **bukan merupakan Workflow Net yang valid**: aktivitas `Admission IC` terisolasi sama sekali tanpa *arc* masuk maupun keluar, beberapa transisi (`Release C/D/E`, `Admission NC`, `LacticAcid`) tidak memiliki jalur dari `start`, serta terdapat potensi *deadlock* dan token tertinggal sebelum mencapai `end`.
   - Catatan teknis PM4Py: `pm4py.check_soundness` mengembalikan tuple `(False, {...})`; aplikasi mengekstrak elemen Boolean `res[0]` secara eksplisit sehingga tidak keliru membaca tuple tidak-kosong sebagai `True`.
2. **Fitness (`0,2659`)**:
   - Sangat rendah (`0%` trace dapat diputar ulang secara utuh tanpa penalti). Saat *token-based replay* dijalankan, mayoritas event klinis pasien memerlukan penyisipan *missing tokens* dan menyisakan *remaining tokens* karena struktur graf terputus dan gagal memodelkan pengulangan tes laboratorium.
3. **Precision (`0,4426`)**:
   - Tergolong rendah–moderat; beberapa transisi tanpa prasyarat *place* masuk selalu berstatus *enabled* setiap saat (termasuk dari awal proses), sehingga model mengizinkan urutan eksekusi sembarang yang tidak sesuai alur klinis nyata.
4. **Generalization (`0,9132`)**:
   - Bernilai tinggi semata-mata karena jumlah transisi sedikit (16 transisi untuk 15.214 event), sehingga setiap transisi memiliki frekuensi kunjungan tinggi saat *replay*. Namun nilai generalisasi tinggi pada model yang **Not Sound** dan ber-*fitness* **0,2659** tidak menjadikan model tersebut layak pakai.
5. **Simplicity (`0,4783`)**:
   - Meskipun jumlah *place* hanya 6, banyak transisi terhubung langsung secara padat ke `start` dan `end` (rata-rata derajat *arc* per node tinggi), sehingga metrik *inverse arc degree* menghasilkan nilai kesederhanaan struktural yang relatif rendah (`0,4783`).

### B. Evaluasi Model **Inductive Miner (`noise_threshold = 0.0`)** pada *Sepsis Log*
1. **Correctness / Soundness (`N/A` pada Full Log akibat batas waktu Woflan; terverifikasi `Sound` pada Subset Case)**:
   - Secara teoretis dan konstruktif, *Inductive Miner* menemukan *Process Tree* berstruktur blok (*sequence*, *XOR-choice*, *AND-parallel*, *redo-loop*) lalu menerjemahkannya ke Petri net yang selalu dijamin *sound* (*block-structured workflow net*).
   - Pada *Full Log* (1.050 case), tingginya variasi alur pasien IGD (846 varian dari 1.050 pasien!) menyebabkan `noise_threshold = 0.0` membangun blok paralel dan transisi *skip* (`τ`) besar (39 *place*, 50 *transition*) yang membuat enumerasi *reachability graph* Woflan mengalami *state-space explosion* (`N/A`). Ketika diuji pada subset case, Woflan mengonfirmasi status **`Sound`** dalam `0,22` detik.
2. **Fitness (`1,0000`)**:
   - Sempurna (`100%` dari 1.050 case dapat di-*replay* tanpa satu pun token hilang atau tersisa), sesuai jaminan matematis *Inductive Miner* tanpa filter *noise* (`noise_threshold = 0.0`) yang mempertahankan *replay fitness* sempurna terhadap seluruh jejak di log.
3. **Precision (`0,2576`)**:
   - Sangat rendah (**gejala klasik *underfitting* / *flower-like behavior***). Demi mengakomodasi seluruh 846 varian klinis termasuk *outlier* tanpa mengorbankan *fitness*, *Inductive Miner* (`0.0`) menyisipkan 34 transisi *silent* (`τ`) untuk *skip* dan *loop* paralel. Akibatnya, model mengizinkan hampir segala kombinasi urutan aktivitas jauh melampaui perilaku aktual rumah sakit.
4. **Generalization (`0,9025`)**:
   - Tinggi (`0,9025`), menunjukkan elemen-elemen pohon proses dilalui secara berulang oleh banyak kasus pada log dan model tidak sekadar menghafal satu cabang sempit (*overfitting*).
5. **Simplicity (`0,6224`)**:
   - Lebih baik daripada Alpha Miner (`0,6224` vs `0,4783`) menurut ukuran *inverse arc degree* PM4Py karena struktur blok membagi percabangan melalui *place* dan transisi `τ` berderajat rendah (rata-rata ~2,6 *arc* per node), walaupun secara visual jumlah node total lebih banyak (89 node vs 22 node).

### C. Kesimpulan Perbandingan (*Takeaway Exercise 11.10*)
- **Alpha Miner** gagal menghasilkan model yang valid pada log rumah sakit nyata seperti *Sepsis Cases* (`Not Sound`, `Fitness = 0,2659`) karena sensitif terhadap *noise*, perulangan pendek, dan variasi urutan klinis.
- **Inductive Miner (`noise_threshold = 0.0`)** berhasil menjamin struktur proses yang terhubung rapi dari `[source:1]` ke `[sink:1]` dengan **`Fitness = 1,0000`**, namun mengalami *trade-off* berupa **`Precision` rendah (`0,2576`)** (*underfitting*) akibat tingginya heterogenitas jalur perawatan pasien Sepsis.

---

## 4. Arsitektur Teknis Kode Terintegrasi

- **`core/loader.py` & `core/models.py`**: Pembacaan XES (`pm4py.read_xes`), pemetaan atribut dinamis (`AttributeMapping`), pengurutan event deterministik, serta ekstraksi subset berbasis case yang konsisten (`get_case_subset_df`).
- **`core/discovery.py` & `core/soundness_worker.py`**: Pemanggilan `pm4py.discover_petri_net_alpha`, `pm4py.discover_petri_net_inductive`, eksekusi `pm4py.check_soundness` pada proses terisolasi dengan pembacaan eksplisit pasangan `(bool, dict)` (menghindari jebakan evaluasi tuple sebagai `True`), serta pemanggilan keempat fungsi metrik evaluasi PM4Py (`fitness_token_based_replay`, `precision_token_based_replay`, `generalization_tbr`, `simplicity_petri_net`).
- **`core/petri_vis.py` & `gui/petri_viewer.py`**: Tata letak *Sugiyama layered graph* (`LR`) deterministik untuk Petri net beserta *marking* (`●` *initial*, `◎` *final*), transisi *silent* `τ`, deteksi transisi terisolasi, *zoom/pan/fit* interaktif di `QGraphicsView`, dan ekspor vektor **SVG** / raster **PNG**.

---

## 5. Panduan Urutan Demonstrasi Video YouTube (4 Anggota Kelompok)

> **Pengingat Ketentuan Pengumpulan:**
> - Video diunggah ke **YouTube** dengan visibilitas **Public** atau **Unlisted** (jangan *Private*).
> - **Seluruh 4 anggota wajib tampil *on-camera*** memperlihatkan wajah dengan jelas dan berpakaian rapi/sopan saat menyampaikan bagiannya.
> - Cantumkan **Nama Lengkap + NIM keempat anggota** serta **URL repositori GitHub publik** pada deskripsi video YouTube.

### Pembagian Peran Presentasi yang Disarankan (~8–12 Menit Total)

1. **Anggota 1 — Pembukaan, Revisi Tahap 1, & Bukti Desain General-Purpose (~2 menit)**
   - Perkenalan kelompok, lalu jalankan aplikasi (`python main.py`).
   - Tunjukkan perbaikan Tahap 1: pemetaan kolom atribut dinamis di halaman **Data**, tab **Varian** & satuan **Menit** di **Ringkasan**, serta pembersihan state saat error.
   - Muat singkat log Tahap 1 (`BPI Challenge 2017.xes` atau `Muat log sintetis uji`) dan jalankan halaman **Soal BPIC17** sekilas untuk membuktikan seluruh fungsi Tahap 1 (`F01–F07`) tetap berjalan normal.
2. **Anggota 2 — Impor *Sepsis Log* (`F08`) & Eksplorasi Data Klinis (~2 menit)**
   - Di halaman **Data**, klik **Pilih berkas XES…** → pilih `Sepsis Cases - Event Log.xes`.
   - Tunjukkan jumlah case (`1.050`), event (`15.214`), aktivitas (`16`), varian (`846`), serta validasi pemetaan `case:concept:name`, `concept:name`, `time:timestamp`, dan `org:group`.
   - Pindah sekilas ke **Ringkasan** & **Kasus** untuk memperlihatkan 16 aktivitas klinis dan contoh trace pasien.
3. **Anggota 3 — Process Discovery Alpha Miner & Inductive Miner + Visualisasi Petri Net (`F09` & `F10`) (~3 menit)**
   - Buka halaman **Discovery**.
   - Pilih **Alpha Miner** (`Seluruh Event Log`), klik **Jalankan Discovery & Evaluasi**. Perlihatkan Petri net yang dihasilkan, *initial marking* `[start:1]`, *final marking* `[end:1]`, transisi terisolasi `Admission IC`, fitur **Zoom In / Out / Fit**, lalu demonstrasikan **Ekspor PNG / SVG**.
   - Berganti ke **Inductive Miner** (`noise_threshold = 0.00`), klik **Jalankan Discovery & Evaluasi**. Perlihatkan struktur Petri net paralel dengan transisi *silent* `τ`, `[source:1]` → `[sink:1]`, dan fitur Zoom/Fit.
4. **Anggota 4 — Pemeriksaan Soundness (`F11`), 4 Dimensi Kualitas (`F12`), & Interpretasi Hasil (~3 menit)**
   - Jelaskan hasil **Soundness** dan keempat metrik kualitas (**Fitness, Precision, Generalization, Simplicity**) untuk **Alpha Miner** (`Not Sound`, `Fitness = 0,2659`, dll.) dan **Inductive Miner** (`Fitness = 1,0000`, `Precision = 0,2576` *underfitting*, serta alasan teknis `Soundness = N/A` akibat *state-space explosion* Woflan pada full log).
   - *(Nilai tambah kuat)*: Ubah cakupan ke **Subset Berbasis Case (`10 case`)** secara singkat pada kedua algoritma untuk memperlihatkan secara langsung bahwa ketika *reachability graph* terbatas, PM4Py Woflan membuktikan `Alpha Miner = Not Sound` dan `Inductive Miner = Sound`!
   - Tutup dengan ekspor CSV evaluasi model dan salam penutup.
