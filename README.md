# Analisis Rasio Cerai & Tipologi Kesejahteraan Kabupaten/Kota di Jawa Timur

Studi kasus data science dan kode reproduksi artikel terbit oleh Muhammad Malik Nahar. Proyek ini membentuk tipologi kesejahteraan seluruh **38 kabupaten/kota** di Jawa Timur tahun 2023 menggunakan K-Means pada tiga indikator kesejahteraan (IPM, TPT, dan persentase penduduk miskin), lalu membandingkan sebaran rasio cerai total, cerai talak, dan cerai gugat pada **35 wilayah** dengan data pencatatan tersedia.

**[Buka studi kasus dan peta interaktif](http://malikis.me/Pemetaan-Kerawanan-Perceraian-Kesejahteraan/)** · **[Artikel Terbit (Khazanah UII)](https://journal.uii.ac.id/khazanah/article/view/51313)** · [CSV hasil (38 wilayah)](docs/assets/cluster-result.csv) · [Ringkasan analisis](docs/assets/analysis.json) · [Notebook Colab](https://colab.research.google.com/github/maliknaharmn/Pemetaan-Kerawanan-Perceraian-Kesejahteraan/blob/main/notebooks/rasio_cerai_jatim.ipynb)

## Publikasi Ilmiah

Hasil revisi akhir penelitian ini telah diterbitkan di *Khazanah: Jurnal Mahasiswa* (Universitas Islam Indonesia):

> **Nahar, M. M. (2026).** *Analisis Rasio Cerai Berdasarkan Tipologi Kesejahteraan Kabupaten/Kota di Jawa Timur Menggunakan K-Means Clustering.* Khazanah: Jurnal Mahasiswa, 18(2), 1–12. DOI: [10.20885/khazanah.vol18.iss2.art1](https://doi.org/10.20885/khazanah.vol18.iss2.art1) · [Laman artikel di Khazanah UII](https://journal.uii.ac.id/khazanah/article/view/51313)

- **Terbit:** 30 November 2026 (Diterima 11 Agustus 2026 · Revisi 23 November 2026 · Disetujui 30 November 2026)
- **ISSN:** E-ISSN `2745-8733` · P-ISSN `1979-519X`

## Data dan Metode

Unit analisis mencakup seluruh **38 kabupaten/kota** (29 kabupaten dan 9 kota) di Provinsi Jawa Timur pada 2023:

- **Fitur klasterisasi kesejahteraan (38/38 lengkap):** Indeks Pembangunan Manusia (IPM 2023 seri umur harapan hidup proyeksi SP2010), Tingkat Pengangguran Terbuka (TPT Sakernas Agustus 2023), dan persentase penduduk miskin (Susenas Maret 2023). Ketiganya distandardisasi dengan `StandardScaler` sebelum K-Means (`init="k-means++"`, `n_init=50`, `max_iter=1000`, `tol=1e-4`, `algorithm="lloyd"`, `random_state=42`) dievaluasi untuk `k=2–10`.
- **Pemisahan fitur & profil eksternal (35/38 tersedia):** Keanggotaan klaster dibekukan terlebih dahulu sebelum dipadankan dengan jumlah nikah, cerai talak, cerai gugat, dan total cerai penduduk Muslim (Tabel 4.5.2 *Provinsi Jawa Timur Dalam Angka 2024*). Rasio dihitung sebagai `100 × jumlah cerai / jumlah nikah` pada tahun yang sama.
- **Penanganan kasus khusus:** Kota Blitar (`3572`), Kota Mojokerto (`3576`), dan Kota Batu (`3579`) bertanda elipsis pada kolom cerai BPS; ketiganya tetap dimodelkan pada Klaster A dan ditandai arsiran pada peta. Kota Pasuruan (`3575`, 2.014 cerai dan 1.453 nikah; rasio 138,61) tetap dipertahankan dalam profil eksternal, sehingga pembacaan distribusi bertumpu pada median dan Q1–Q3 disertai uji sensitivitas.
- **Visualisasi:** PCA dua komponen (`svd_solver="full"`) merangkum **93,80%** ragam tiga fitur baku (PC1 77,84%; PC2 15,96%) dan dipakai khusus untuk visualisasi. Peta menggabungkan seluruh 38 wilayah dengan batas ADM2 melalui `kode_wilayah`.

## Hasil Akhir

Pada rentang `k=2–10`, hanya `k=2` yang lolos aturan seleksi (tanpa klaster tunggal, toleransi silhouette 0,02) dengan **silhouette rata-rata 0,416** (DBI 0,893; CHI 35,91; `k=3` memiliki silhouette 0,378; `k=6–10` masing-masing memuat klaster tunggal). Skor 0,416 mencerminkan derajat pemisahan yang terbatas sehingga tipologi dibaca sebagai ringkasan eksploratif.

### Centroid Kesejahteraan per Klaster (n = 38)

| Klaster | Wilayah (n) | Rerata IPM | Rerata TPT (%) | Penduduk miskin (%) |
| --- | ---: | ---: | ---: | ---: |
| **Klaster A** | 25 | 76,32 | 5,33 | 8,06 |
| **Klaster B** | 13 | 68,60 | 3,38 | 14,59 |

### Profil Rasio Cerai Menurut Jenis dan Klaster (n = 35)

| Jenis cerai | Klaster | Cakupan (n) | Median | Q1–Q3 | Rerata |
| --- | --- | ---: | ---: | ---: | ---: |
| Total | Klaster A | 22/25 | 31,88 | 29,00–35,37 | 36,76 |
| Total | Klaster B | 13/13 | 29,59 | 25,89–31,14 | 28,66 |
| Cerai talak | Klaster A | 22/25 | 8,24 | 7,36–9,63 | 9,46 |
| Cerai talak | Klaster B | 13/13 | 8,26 | 7,88–9,12 | 8,62 |
| Cerai gugat | Klaster A | 22/25 | 23,41 | 21,93–26,48 | 27,30 |
| Cerai gugat | Klaster B | 13/13 | 20,85 | 17,69–22,89 | 20,04 |

Selisih median antarklaster sebesar 2,29 cerai per 100 nikah dengan sebaran Q1–Q3 yang bertumpang tindih. Perbedaan median lebih nyata pada **cerai gugat** (23,41 vs 20,85), sedangkan median **cerai talak** hampir identik (8,24 vs 8,26).

### Uji Stabilitas dan Sensitivitas

- **20 seed inisialisasi (`0..19`):** Keanggotaan identik (**ARI 1,00**).
- **38 ulangan leave-one-out:** **Median ARI 1,00**, **minimum ARI 0,891** (Jaccard median 1,00 pada kedua klaster; minimum 0,960 di Klaster A dan 0,923 di Klaster B).
- **Pembanding Ward aglomeratif (`k=2`):** **ARI 0,894**, berbeda hanya pada satu wilayah yaitu Kabupaten Bojonegoro (`3522`).
- **Sensitivitas Kota Pasuruan:** Tanpa Kota Pasuruan pada keanggotaan klaster yang sama, rerata rasio total Klaster A turun dari 36,76 menjadi 31,91 dan median bergeser ringan dari 31,88 menjadi 31,38. Keanggotaan klaster tidak berubah karena rasio cerai tidak digunakan untuk melatih K-Means.

## Jalankan Ulang

1. [Buka notebook reproduksi di Google Colab](https://colab.research.google.com/github/maliknaharmn/Pemetaan-Kerawanan-Perceraian-Kesejahteraan/blob/main/notebooks/rasio_cerai_jatim.ipynb).
2. Jalankan sel dari atas untuk mengkloning repositori, menjalankan `scripts/build_portfolio.py`, serta meninjau tabel centroid, profil rasio, dan grafik.
3. Unduh ZIP hasil dan buka `maps/map_cluster.html` di browser.

Untuk menghasilkan artefak dan menjalankan verifikasi di komputer lokal:

```sh
python -m pip install -r requirements.txt
python scripts/build_portfolio.py
python -m unittest discover -s tests -v
```

Output default ditulis ke `outputs/portfolio/`. Untuk memperbarui artefak GitHub Pages, jalankan `python scripts/build_portfolio.py --output-dir docs` lalu verifikasi dengan `python -m unittest discover -s tests -v`. Pengujian mencocokkan hash SHA-256 partisi (`b99e5f5bfe78743eb82067cd09c52953915de3dddd8b67bdfee4b06c45ed9ca9`), skor evaluasi, uji stabilitas, profil rasio, sensitivitas Kota Pasuruan, CSV, JSON, dan seluruh 38 fitur pada peta HTML. Notebook awal (`notebooks/divorce_vulnerability_clustering_jatim.ipynb`) dipertahankan sebagai riwayat proyek, bukan sumber reproduksi publikasi.

## Preview dan GitHub Pages

Buka `docs/index.html` langsung di browser untuk melihat halaman dan poligon peta secara offline. Basemap OpenStreetMap aktif otomatis saat halaman disajikan melalui HTTP/HTTPS. Untuk preview lokal:

```sh
python3 -m http.server 8000 --directory docs
```

Lalu buka `http://localhost:8000/`. Situs statis tidak membutuhkan Node.js, backend, atau proses build terpisah. Aturan visual tercatat di [DESIGN.md](DESIGN.md).

GitHub Pages menerbitkan direktori `/docs` dari branch `main` ke `http://malikis.me/Pemetaan-Kerawanan-Perceraian-Kesejahteraan/`.

```text
docs/                 Halaman statis GitHub Pages, peta interaktif, grafik, CSV/JSON, dan runtime browser
data/                 Input indikator kesejahteraan & rincian cerai BPS 2023 serta skema data
notebooks/            Notebook reproduksi Colab dan arsip notebook tahap awal
scripts/              Generator artefak analisis, grafik, dan peta interaktif
tests/                Pemeriksaan konsistensi angka publikasi, uji stabilitas, sensitivitas, dan peta
outputs/              Hasil eksekusi lokal dan arsip revisi (bukan sumber GitHub Pages)
```

## Sumber dan Atribusi

- **Indikator kesejahteraan & pencatatan nikah–cerai 2023:** BPS Provinsi Jawa Timur — [IPM seri UHH proyeksi SP2010](https://jatim.bps.go.id/en/statistics-table/2/MzYjMg%3D%3D/indeks-pembangunan-), [TPT Sakernas Agustus 2023](https://jatim.bps.go.id/id/statistics-table/2/NTQjMg==/tingkat-pengangguran-terbuka-tpt-menurut-kabupaten-kota.html), [Persentase Penduduk Miskin Susenas Maret 2023](https://jatim.bps.go.id/id/statistics-table/2/NDk3IzI=/persentase-penduduk-miskin-menurut-kabupaten-kota-di-jawa-timur.html), dan [Provinsi Jawa Timur Dalam Angka 2024](https://jatim.bps.go.id/id/publication/2024/02/28/53a51c3ca566561a72d10bde) (Tabel 4.5.2 hlm. 221–224 & Tabel 4.6.2).
- **Batas administratif:** [geoBoundaries Indonesia ADM2](https://www.geoboundaries.org/api/current/gbOpen/IDN/ADM2/) ([rilis 9469f09](https://github.com/wmgeolab/geoBoundaries/blob/9469f09/releaseData/gbOpen/IDN/ADM2/geoBoundaries-IDN-ADM2_simplified.geojson)), sumber BPS, WFP, dan OCHA ROAP, lisensi [CC BY 3.0 IGO](https://creativecommons.org/licenses/by/3.0/igo/).
- **Peta dasar:** [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
- **Antarmuka:** tata letak dan tipografi merujuk ke [Reactive CSS](https://reactivecss.com/). Runtime `@reactivecss/core` 0.10.0 (MIT), Leaflet 1.9.4 (BSD-2-Clause), Instrument Sans & Red Hat Mono (SIL OFL), dan ikon Lucide (ISC).
