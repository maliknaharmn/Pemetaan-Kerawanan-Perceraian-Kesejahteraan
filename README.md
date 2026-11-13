# Pemetaan Rasio Cerai di Jawa Timur

Studi kasus data science oleh Muhammad Malik Nahar. Proyek ini mengelompokkan kabupaten/kota di Jawa Timur berdasarkan profil kesejahteraan dan rasio cerai tercatat pada 2023, lalu menyajikannya lewat peta Folium dan dokumentasi teknis.

**[Buka studi kasus dan peta interaktif](https://maliknaharmn.github.io/Pemetaan-Kerawanan-Perceraian-Kesejahteraan/)** · [CSV hasil](docs/assets/cluster-result.csv) · [Ringkasan analisis](docs/assets/analysis.json) · [Notebook Colab](https://colab.research.google.com/github/maliknaharmn/Pemetaan-Kerawanan-Perceraian-Kesejahteraan/blob/main/notebooks/rasio_cerai_jatim.ipynb)

## Data dan Metode

Unit analisisnya satu kabupaten/kota. Rasio cerai dihitung sebagai `100 × jumlah cerai tercatat / jumlah nikah tercatat` pada tahun yang sama, jika jumlah nikah positif. IPM, TPT, kemiskinan, dan rasio cerai distandardisasi dengan `StandardScaler` sebelum K-Means. PCA merangkum 87,41% variasi fitur pada dua komponen dan hanya digunakan untuk visualisasi.

Dari 38 wilayah, tiga tidak memiliki data perceraian (Kota Blitar, Kota Mojokerto, dan Kota Batu). Kota Pasuruan dikeluarkan karena rasionya ekstrem (138,61 per 100 nikah); rasio di atas 100 tidak otomatis tidak valid. Empat wilayah tersebut tetap ditampilkan tanpa klaster. Peta menggabungkan hasil model dengan batas ADM2 melalui kode wilayah. Koordinat tidak digunakan untuk melatih K-Means.

## Hasil Akhir

Pada 34 wilayah, K-Means dengan `random_state=42` dan `n_init=10` menghasilkan skor silhouette **0,298; 0,354; 0,308; 0,268** untuk `k=2, 3, 4, 5`. Tiga klaster dipilih karena skornya tertinggi pada rentang itu, tetapi 0,354 menunjukkan pemisahan terbatas.

| Profil rerata rasio | Wilayah | Rerata rasio cerai per 100 nikah | Rerata IPM | Rerata TPT (%) | Rerata kemiskinan (%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lebih rendah | 8 | 26,39 | 68,40 | 3,03 | 16,73 |
| Sedang | 22 | 30,93 | 72,98 | 4,79 | 9,80 |
| Lebih tinggi | 4 | 37,76 | 82,78 | 6,86 | 4,66 |

Label diurutkan menurut rerata rasio antarwilayah, tanpa pembobotan jumlah nikah. Label bukan ambang rasio. Karena rasio juga menjadi fitur model, perbedaannya antar klaster bukan validasi independen. Rasio ini bukan proporsi pasangan dari angkatan pernikahan yang sama; hasil satu tahun ini tidak membuktikan hubungan kausal atau memprediksi risiko individu.

### Uji Kepekaan

Ketika Kota Pasuruan dimasukkan dan model `k=3` dilatih ulang dengan prosedur yang sama, muncul klaster satu anggota dan kesesuaian pengelompokan untuk 34 wilayah yang sama turun ke **ARI 0,313** (1 berarti identik). Skor silhouette menjadi 0,371 pada 35 wilayah, tetapi tidak dapat dibandingkan langsung karena sampelnya berbeda. Hasil utama tetap memakai 34 wilayah; uji ini menunjukkan bahwa pilihan eksklusi penting untuk interpretasi.

## Jalankan Ulang

1. [Buka notebook reproduksi di Google Colab](https://colab.research.google.com/github/maliknaharmn/Pemetaan-Kerawanan-Perceraian-Kesejahteraan/blob/main/notebooks/rasio_cerai_jatim.ipynb).
2. Jalankan sel dari atas. Notebook mengambil input repo, memanggil generator yang sama, dan menampilkan profil klaster serta grafik.
3. Unduh ZIP hasil. Buka `maps/map_cluster.html` di browser untuk meninjau peta.

Untuk menghasilkan artefak di komputer lokal:

```sh
python -m pip install -r requirements.txt
python scripts/build_portfolio.py
python -m unittest discover -s tests
```

Output default ada di `outputs/portfolio/`. Untuk memperbarui artefak website, jalankan `python scripts/build_portfolio.py --output-dir docs`, sesuaikan angka di `docs/index.html`, lalu jalankan ulang tes. Tes mencocokkan ulang profil, skor, dan pemetaan kode wilayah dengan artefak publik serta mereproduksi uji kepekaan. Notebook awal dipertahankan sebagai riwayat, bukan sebagai sumber reproduksi halaman.

## Preview dan GitHub Pages

Buka `docs/index.html` langsung di browser untuk melihat halaman dan poligon secara offline. Basemap OpenStreetMap aktif secara default saat halaman disajikan melalui HTTP/HTTPS dan memerlukan koneksi internet. Untuk melihatnya saat preview lokal, gunakan `python3 -m http.server 8000 --directory docs`, lalu buka `http://localhost:8000/`. Situs tidak butuh Node.js, backend, atau proses build. Aturan visual tercatat di [DESIGN.md](DESIGN.md).

GitHub Pages menerbitkan direktori `/docs` dari branch `main`. Perubahan Python baru memengaruhi situs setelah artefak dihasilkan ulang dan ikut di-commit. Halaman juga menyediakan satu sel Colab siap salin di bagian Reproduksi.

```text
docs/                 Halaman statis, peta, grafik, tabel, dan runtime browser
data/                 Input indikator 2023 dan skema data
notebooks/            Notebook reproduksi dan notebook awal
scripts/              Generator artefak analisis dan peta
tests/                Pemeriksaan konsistensi artefak dan uji kepekaan
outputs/              Hasil eksekusi lokal (bukan sumber GitHub Pages)
```

## Sumber dan Atribusi

- **Indikator:** tabel olahan proyek `data/data_jatim_indicators.csv`; rujukan [Provinsi Jawa Timur Dalam Angka 2024](https://jatim.bps.go.id/id/publication/2024/02/28/53a51c3ca566561a72d10bde), BPS Provinsi Jawa Timur. File contoh sintetis tidak digunakan pada hasil final.
- **Batas administratif:** [geoBoundaries Indonesia ADM2, IDN-ADM2-22746128](https://www.geoboundaries.org/api/current/gbOpen/IDN/ADM2/), sumber BPS, World Food Programme, dan OCHA ROAP. [CC BY 3.0 IGO](https://creativecommons.org/licenses/by/3.0/igo/). Berkas publik diambil dari [rilis geoBoundaries yang dipatok](https://github.com/wmgeolab/geoBoundaries/blob/9469f09/releaseData/gbOpen/IDN/ADM2/geoBoundaries-IDN-ADM2_simplified.geojson), dipilih untuk 38 wilayah Jawa Timur, diberi kode proyek, dan digabungkan dengan hasil analisis. Peta HTML lama tidak disalin ke folder publik.
- **Peta dasar:** [OpenStreetMap contributors](https://www.openstreetmap.org/copyright); kredit tampil di peta.
- **Antarmuka:** tata letak dan tipografi merujuk ke [Reactive CSS](https://reactivecss.com/). Runtime `@reactivecss/core` 0.10.0 (MIT), Leaflet 1.9.4 (BSD-2-Clause), Instrument Sans dan Red Hat Mono (SIL OFL), serta ikon Lucide (ISC). Lisensi yang didistribusikan bersama aset ada di `docs/vendor/` dan `docs/assets/fonts/`.
