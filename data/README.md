# Data Folder

Folder ini menyimpan data indikator kesejahteraan dan catatan administratif nikah–cerai tahun 2023 untuk 38 kabupaten/kota (29 kabupaten dan 9 kota) di Provinsi Jawa Timur.

## Berkas utama

### 1. `data_jatim_indicators.csv`

Tabel indikator kesejahteraan dan hitungan kejadian tahun 2023 (delimiter `;`, 38 baris):

| Kolom | Contoh | Keterangan dan sumber |
| --- | --- | --- |
| `kode_wilayah` | `3501` | Kode kabupaten/kota empat digit (`3501`–`3529` kabupaten, `3571`–`3579` kota). Kunci penggabungan dengan tabel lain dan GeoJSON ADM2. |
| `kabupaten_kota` | `Kabupaten Pacitan` | Nama kabupaten/kota lengkap dengan prefiks. |
| `ipm` | `70.19` | Indeks Pembangunan Manusia 2023 seri umur harapan hidup proyeksi SP2010 (BPS Provinsi Jawa Timur, 2023). Lengkap pada 38 wilayah (64,13–83,45). |
| `tpt` | `1.83` | Tingkat Pengangguran Terbuka (%) Sakernas Agustus 2023, Lampiran 16 *Laporan Eksekutif Keadaan Angkatan Kerja Provinsi Jawa Timur 2023* (BPS Provinsi Jawa Timur, 2025). Lengkap pada 38 wilayah (1,71–8,05%). |
| `kemiskinan` | `13.65` | Persentase penduduk miskin (%) Susenas Maret 2023, Tabel 4.6.2 *Provinsi Jawa Timur Dalam Angka 2024* (BPS Provinsi Jawa Timur, 2026). Lengkap pada 38 wilayah (3,31–21,76%). |
| `jumlah_nikah` | `3769` | Jumlah nikah tercatat penduduk Muslim tahun 2023, Tabel 4.5.2 hlm. 221–224 *Provinsi Jawa Timur Dalam Angka 2024* (BPS Provinsi Jawa Timur, 2024). Lengkap pada 38 wilayah (total 285.189). |
| `jumlah_cerai` | `1105` | Jumlah total perceraian tercatat penduduk Muslim tahun 2023 (cerai talak + cerai gugat). Tersedia pada 35 wilayah (total 88.213); tanda `...` pada Kota Blitar (`3572`), Kota Mojokerto (`3576`), dan Kota Batu (`3579`). |

### 2. `bps_divorce_types_2023.csv`

Rincian pencatatan nikah dan perceraian menurut jenis perkara pada Tabel 4.5.2 *Provinsi Jawa Timur Dalam Angka 2024* (delimiter `,`, 38 baris):

| Kolom | Keterangan |
| --- | --- |
| `kode_wilayah` | Kunci 4 digit yang cocok satu-ke-satu dengan `data_jatim_indicators.csv`. |
| `jumlah_nikah` | Jumlah nikah tercatat 2023 (identik dengan `data_jatim_indicators.csv`). |
| `jumlah_cerai_talak` | Jumlah cerai talak (permohonan suami), tersedia pada 35 wilayah (total 24.113). |
| `jumlah_cerai_gugat` | Jumlah cerai gugat (gugatan istri/kuasanya), tersedia pada 35 wilayah (total 64.100). |
| `jumlah_cerai` | Total cerai tercatat; pada seluruh 35 baris lengkap, `jumlah_cerai_talak + jumlah_cerai_gugat == jumlah_cerai`. |

## Peran variabel dalam pipeline

1. **Klasterisasi kesejahteraan (38 wilayah):** hanya `ipm`, `tpt`, dan `kemiskinan` yang distandardisasi (`StandardScaler`) dan dimasukkan ke K-Means. Seluruh 38 kabupaten/kota masuk dalam pemodelan tipologi.
2. **Profil rasio cerai (35 wilayah, pascaklasterisasi):** setelah keanggotaan klaster dibekukan, rasio dihitung per 100 nikah tercatat pada tahun yang sama:
   - `rasio_total = 100 × jumlah_cerai / jumlah_nikah`
   - `rasio_talak = 100 × jumlah_cerai_talak / jumlah_nikah`
   - `rasio_gugat = 100 × jumlah_cerai_gugat / jumlah_nikah`
3. **Kasus khusus:**
   - **Kota Blitar (`3572`), Kota Mojokerto (`3576`), Kota Batu (`3579`):** masuk Klaster A berdasarkan profil kesejahteraan, sementara rasio cerai tidak dihitung karena sel BPS bertanda `...`.
   - **Kota Pasuruan (`3575`):** tetap dipertahankan dalam klaster (Klaster A) dan profil rasio (2.014 cerai / 1.453 nikah = 138,61 per 100 nikah). Pembacaan distribusi bertumpu pada median dan Q1–Q3 disertai uji sensitivitas tanpa Kota Pasuruan.

## Catatan

- `sample_jatim_indicators.csv` dan `sample_jatim_indicators.xlsx` adalah data contoh sintetis yang dipertahankan dari tahap awal proyek dan tidak digunakan dalam hasil publikasi.
- Batas administratif kabupaten/kota tersedia pada `docs/maps/jatim-adm2.geojson` (diekstrak dari rilis geoBoundaries ADM2 Indonesia `9469f09`, lisensi CC BY 3.0 IGO).
