"""Regenerate the portfolio's analysis artifacts and standalone Folium map.

Reproduces the published methodology (Khazanah: Jurnal Mahasiswa, Vol. 18, No. 2,
2026, DOI: 10.20885/khazanah.vol18.iss2.art1):
1. Standardize 3 welfare indicators (IPM, TPT, poverty %) across all 38 districts
   and cities of East Java (2023 BPS data).
2. Evaluate K-Means (k=2..10, k-means++, n_init=50, max_iter=1000, tol=1e-4,
   lloyd, seed=42), select k=2 (silhouette 0.416, no singletons), and verify
   stability (20 seeds, 38 leave-one-out iterations, Ward agglomerative comparison).
3. Freeze cluster membership (Klaster A: 25, Klaster B: 13) before joining 2023
   Muslim marriage and divorce records (total, cerai talak, cerai gugat) for the
   35 areas with available divorce records, including sensitivity without Kota
   Pasuruan.
4. Export CSV, JSON summary, figures, and interactive Leaflet/Folium choropleth.
"""

import argparse
import hashlib
import json
from pathlib import Path

try:
    import folium
    from branca.element import Element, MacroElement, Template
except ImportError:  # Fallback to direct Leaflet 1.9.4 HTML renderer when Folium is absent.
    folium = None
    Element = MacroElement = Template = None

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import patheffects
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch, PathPatch
from matplotlib.path import Path as PlotPath
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_samples,
)
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits


ROOT = Path(__file__).resolve().parents[1]
CODE = "kode_wilayah"
NAME = "kabupaten_kota"
FEATURES = ["ipm", "tpt", "kemiskinan"]
FEATURE_LABELS = {"ipm": "IPM", "tpt": "TPT (%)", "kemiskinan": "Penduduk miskin (%)"}
FEATURE_SHORT = ["IPM", "TPT", "Kemiskinan"]
EVENT_COLUMNS = ["jumlah_nikah", "jumlah_cerai_talak", "jumlah_cerai_gugat", "jumlah_cerai"]
RATIO_FIELDS = {
    "total": "jumlah_cerai",
    "talak": "jumlah_cerai_talak",
    "gugat": "jumlah_cerai_gugat",
}
EXPECTED_CODES = {str(code) for code in [*range(3501, 3530), *range(3571, 3580)]}
MISSING_RATIO_CODES = {
    "3572": "Data perceraian tidak tersedia pada Tabel 4.5.2 BPS (elipsis)",
    "3576": "Data perceraian tidak tersedia pada Tabel 4.5.2 BPS (elipsis)",
    "3579": "Data perceraian tidak tersedia pada Tabel 4.5.2 BPS (elipsis)",
}
PASURUAN = "3575"
K_RANGE = range(2, 11)
BASE_SEED = 42
REPEATED_SEEDS = range(20)
SIL_TOLERANCE = 0.02
ARI_TOLERANCE = 0.05
KM_ARGS = dict(init="k-means++", n_init=50, max_iter=1000, tol=1e-4, algorithm="lloyd")
PALETTE = {
    "A": "#376EB5",
    "B": "#CD7730",
}
PUBLICATION = {
    "title": "Analisis Rasio Cerai Berdasarkan Tipologi Kesejahteraan Kabupaten/Kota di Jawa Timur Menggunakan K-Means Clustering",
    "author": "Muhammad Malik Nahar",
    "affiliation": "Program Studi Hukum Keluarga (Ahwal Syakhshiyah), Fakultas Ilmu Agama Islam, Universitas Islam Indonesia, Sleman, Indonesia",
    "journal": "Khazanah: Jurnal Mahasiswa",
    "volume": 18,
    "issue": 2,
    "year": 2026,
    "pages": "1–12",
    "received": "2026-08-11",
    "revised": "2026-11-23",
    "accepted": "2026-11-30",
    "published": "2026-11-30",
    "doi": "10.20885/khazanah.vol18.iss2.art1",
    "doi_url": "https://doi.org/10.20885/khazanah.vol18.iss2.art1",
    "article_url": "https://journal.uii.ac.id/khazanah/article/view/51313",
    "e_issn": "2745-8733",
    "p_issn": "1979-519X",
}
GEOMETRY_SOURCE = "https://www.geoboundaries.org/api/current/gbOpen/IDN/ADM2/"
GEOMETRY_CREDIT = (
    'Batas: BPS, WFP, OCHA ROAP via <a href="' + GEOMETRY_SOURCE
    + '">geoBoundaries</a> &middot; <a href="https://creativecommons.org/licenses/by/3.0/igo/">CC BY 3.0 IGO</a>'
)
# Mainland + Madura on entry; the full extent (including outer islands) is available from the map.
OVERVIEW = [[-8.85, 110.87], [-6.80, 114.65]]


def fmt_id(value, decimals=2):
    """Format a numeric value using Indonesian comma decimals and true minus sign."""
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "Tidak tersedia"
    return f"{value:.{decimals}f}".replace(".", ",").replace("-", "−")


def fmt_int(value):
    """Format an integer with Indonesian dot thousands separator."""
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "—"
    return f"{int(round(value)):,}".replace(",", ".")


def prepare_welfare_data(path):
    """Read and validate the 38-region welfare feature table before accessing divorce counts."""
    welfare = pd.read_csv(path, sep=";", dtype={CODE: str}, usecols=[CODE, NAME, *FEATURES])
    welfare[CODE] = welfare[CODE].str.strip()
    welfare = welfare.sort_values(CODE).reset_index(drop=True)
    if len(welfare) != 38 or not welfare[CODE].is_unique or set(welfare[CODE]) != EXPECTED_CODES:
        raise ValueError("Diperlukan tepat 38 kode kabupaten/kota Jawa Timur yang unik.")
    if welfare[NAME].isna().any() or not welfare[NAME].is_unique:
        raise ValueError("Nama wilayah hilang atau ganda.")
    for feature in FEATURES:
        welfare[feature] = pd.to_numeric(welfare[feature], errors="raise")
    X = welfare[FEATURES].copy()
    if not np.isfinite(X.to_numpy(dtype=float)).all() or not (X.ge(0).all().all() and X.le(100).all().all()):
        raise ValueError("Fitur kesejahteraan harus lengkap dan berada pada rentang 0–100.")
    return welfare


def load_divorce_events(events_path, indicators_path):
    """Read and cross-check 2023 BPS Table 4.5.2 marriage and divorce counts."""
    events = pd.read_csv(events_path, dtype={CODE: str})
    events[CODE] = events[CODE].str.strip()
    events = events.sort_values(CODE).reset_index(drop=True)
    if len(events) != 38 or not events[CODE].is_unique or set(events[CODE]) != EXPECTED_CODES:
        raise ValueError("Tabel kejadian nikah–cerai harus mencakup tepat 38 kode wilayah.")
    expected_cols = {CODE, *EVENT_COLUMNS}
    if set(events.columns) != expected_cols:
        raise ValueError(f"Kolom tabel kejadian tidak sesuai: {sorted(events.columns)}")

    legacy = pd.read_csv(
        indicators_path,
        sep=";",
        dtype={CODE: str},
        na_values=["..."],
        usecols=[CODE, "jumlah_nikah", "jumlah_cerai"],
    )
    legacy[CODE] = legacy[CODE].str.strip()
    legacy = legacy.sort_values(CODE).reset_index(drop=True)
    pd.testing.assert_frame_equal(
        events[[CODE, "jumlah_nikah", "jumlah_cerai"]],
        legacy[[CODE, "jumlah_nikah", "jumlah_cerai"]],
        check_dtype=False,
    )

    for col in EVENT_COLUMNS:
        events[col] = pd.to_numeric(events[col], errors="raise")
    stacked = events[EVENT_COLUMNS].stack()
    if not stacked.ge(0).all() or not (stacked % 1 == 0).all():
        raise ValueError("Jumlah kejadian nikah dan cerai harus bilangan bulat non-negatif.")

    missing = events["jumlah_cerai"].isna()
    if not events[["jumlah_cerai_talak", "jumlah_cerai_gugat"]].isna().all(axis=1).equals(missing):
        raise ValueError("Status data hilang antara total cerai dan rincian talak/gugat tidak konsisten.")
    complete = events.loc[~missing]
    if not complete["jumlah_cerai"].eq(complete["jumlah_cerai_talak"] + complete["jumlah_cerai_gugat"]).all():
        raise ValueError("Jumlah cerai talak + cerai gugat tidak sama dengan total cerai.")
    return events


def make_model(k, seed=BASE_SEED):
    return KMeans(n_clusters=k, random_state=seed, **KM_ARGS)


def summarise_partition(labels, data, k):
    sizes = np.unique(labels, return_counts=True)[1]
    if len(sizes) != k or not 1 < len(sizes) < len(data):
        raise ValueError(f"Partisi untuk k={k} tidak menghasilkan jumlah grup yang sah.")
    values = silhouette_samples(data, labels)
    return {
        "silhouette": float(values.mean()),
        "davies_bouldin": float(davies_bouldin_score(data, labels)),
        "calinski_harabasz": float(calinski_harabasz_score(data, labels)),
        "sizes": "/".join(map(str, sorted(int(s) for s in sizes))),
        "smallest_size": int(sizes.min()),
        "singletons": int((sizes == 1).sum()),
        "negative_silhouette": int((values < 0).sum()),
    }


def matched_jaccards(baseline, other):
    old_groups, new_groups = np.unique(baseline), np.unique(other)
    overlap = np.array([
        [
            np.count_nonzero((baseline == old) & (other == new))
            / np.count_nonzero((baseline == old) | (other == new))
            for new in new_groups
        ]
        for old in old_groups
    ])
    old_rows, new_cols = linear_sum_assignment(overlap, maximize=True)
    values = dict.fromkeys(map(int, old_groups), 0.0)
    values.update({int(old_groups[a]): float(overlap[a, b]) for a, b in zip(old_rows, new_cols)})
    return values


def cluster_welfare(welfare):
    """Run standardized K-Means, k selection, stability diagnostics, Ward comparison, and PCA."""
    X = welfare[FEATURES].copy()
    scaler = StandardScaler().fit(X)
    scaled = scaler.transform(X)

    model_by_k, ward_by_k = {}, {}
    candidate_rows, seed_rows = [], []

    with threadpool_limits(limits=1):
        inertia_k1 = float(make_model(1).fit(scaled).inertia_)
        for k in K_RANGE:
            km = make_model(k).fit(scaled)
            ward = AgglomerativeClustering(
                n_clusters=k,
                metric="euclidean",
                linkage="ward",
                compute_full_tree=True,
                compute_distances=True,
            ).fit(scaled)
            model_by_k[k], ward_by_k[k] = km, ward
            km_summary = summarise_partition(km.labels_, scaled, k)
            ward_summary = summarise_partition(ward.labels_, scaled, k)
            candidate_rows.append({
                "k": k,
                "inertia": float(km.inertia_),
                **km_summary,
                "ward_silhouette": ward_summary["silhouette"],
                "ari_kmeans_ward": float(adjusted_rand_score(km.labels_, ward.labels_)),
            })
            for seed in REPEATED_SEEDS:
                fit = make_model(k, seed).fit(scaled)
                seed_rows.append({
                    "k": k,
                    "seed": seed,
                    "ari": float(adjusted_rand_score(km.labels_, fit.labels_)),
                    "silhouette": float(silhouette_samples(scaled, fit.labels_).mean()),
                })

    candidates = pd.DataFrame(candidate_rows)
    seeds_df = pd.DataFrame(seed_rows)
    eligible = candidates.loc[candidates["singletons"].eq(0)]
    if eligible.empty:
        raise ValueError("Seluruh kandidat memiliki klaster beranggota tunggal.")
    shortlist = eligible.loc[
        eligible["silhouette"] >= eligible["silhouette"].max() - SIL_TOLERANCE, "k"
    ].tolist()
    candidates["shortlist"] = candidates["k"].isin(shortlist)

    loo_rows, jaccard_rows = [], []
    with threadpool_limits(limits=1):
        for k in shortlist:
            full_labels = model_by_k[k].labels_
            for idx, (region_id, region_name) in enumerate(welfare[[CODE, NAME]].itertuples(index=False, name=None)):
                keep = np.arange(len(X)) != idx
                local_scaled = StandardScaler().fit_transform(X.iloc[keep])
                local_labels = make_model(k).fit_predict(local_scaled)
                baseline = full_labels[keep]
                loo_rows.append({
                    "k": k,
                    CODE: region_id,
                    NAME: region_name,
                    "ari": float(adjusted_rand_score(baseline, local_labels)),
                })
                for raw_cluster, jac in matched_jaccards(baseline, local_labels).items():
                    jaccard_rows.append({
                        "k": k,
                        CODE: region_id,
                        "raw_cluster": raw_cluster,
                        "jaccard": jac,
                    })

    loo_df = pd.DataFrame(loo_rows)
    jaccard_df = pd.DataFrame(jaccard_rows)
    loo_summary = loo_df.groupby("k", as_index=False).agg(
        n_valid=("ari", "count"),
        ari_mean=("ari", "mean"),
        ari_median=("ari", "median"),
        ari_min=("ari", "min"),
        ari_max=("ari", "max"),
    )
    comparable = loo_summary.loc[loo_summary["n_valid"].eq(len(welfare))]
    close_median = comparable.loc[comparable["ari_median"] >= comparable["ari_median"].max() - ARI_TOLERANCE]
    close_min = close_median.loc[close_median["ari_min"] >= close_median["ari_min"].max() - ARI_TOLERANCE]
    selected_k = int(close_min["k"].min())

    model = model_by_k[selected_k]
    centres = pd.DataFrame(scaler.inverse_transform(model.cluster_centers_), columns=FEATURES)
    ordered_ids = centres.sort_values(["ipm", "kemiskinan", "tpt"], ascending=[False, True, True]).index
    labels_from_id = {int(raw): chr(65 + idx) for idx, raw in enumerate(ordered_ids)}

    membership = welfare.copy()
    membership["klaster"] = pd.Series(model.labels_).map(labels_from_id)
    membership["silhouette"] = silhouette_samples(scaled, model.labels_)
    part_bytes = membership[[CODE, "klaster"]].sort_values(CODE).to_csv(index=False).encode("utf-8")
    partition_sha256 = hashlib.sha256(part_bytes).hexdigest()

    welfare_profiles = membership.groupby("klaster", as_index=False).agg(
        n=(CODE, "size"),
        ipm=("ipm", "mean"),
        tpt=("tpt", "mean"),
        kemiskinan=("kemiskinan", "mean"),
        silhouette=("silhouette", "mean"),
        silhouette_negatif=("silhouette", lambda s: int(s.lt(0).sum())),
    )

    # Align Ward k=selected_k labels to K-Means A/B to identify exact differing regions.
    ward_raw = ward_by_k[selected_k].labels_
    km_raw = model.labels_
    overlap_mat = np.array([
        [np.count_nonzero((km_raw == a) & (ward_raw == b)) for b in range(selected_k)]
        for a in range(selected_k)
    ])
    row_ind, col_ind = linear_sum_assignment(overlap_mat, maximize=True)
    ward_to_letter = {int(col_ind[i]): labels_from_id[int(row_ind[i])] for i in range(selected_k)}
    ward_aligned = pd.Series(ward_raw).map(ward_to_letter)
    diff_mask = membership["klaster"].ne(ward_aligned)
    ward_diff_regions = [
        {
            CODE: row[CODE],
            NAME: row[NAME],
            "kmeans": row["klaster"],
            "ward": ward_aligned.iloc[idx],
        }
        for idx, row in membership.loc[diff_mask].iterrows()
    ]

    selected_seeds = seeds_df.loc[seeds_df["k"].eq(selected_k)]
    selected_loo = loo_summary.loc[loo_summary["k"].eq(selected_k)].iloc[0]
    selected_jaccard = jaccard_df.loc[jaccard_df["k"].eq(selected_k)].copy()
    selected_jaccard["klaster"] = selected_jaccard["raw_cluster"].map(labels_from_id)
    jaccard_by_cluster = (
        selected_jaccard.groupby("klaster", as_index=False)
        .agg(mean=("jaccard", "mean"), median=("jaccard", "median"), min=("jaccard", "min"))
        .to_dict("records")
    )

    stability = {
        "seeds": {
            "count": int(len(selected_seeds)),
            "ari_median": float(selected_seeds["ari"].median()),
            "ari_min": float(selected_seeds["ari"].min()),
        },
        "leave_one_out": {
            "n_valid": int(selected_loo["n_valid"]),
            "ari_mean": float(selected_loo["ari_mean"]),
            "ari_median": float(selected_loo["ari_median"]),
            "ari_min": float(selected_loo["ari_min"]),
            "ari_max": float(selected_loo["ari_max"]),
            "jaccard_by_cluster": jaccard_by_cluster,
        },
        "ward": {
            "k": selected_k,
            "ari": float(adjusted_rand_score(model.labels_, ward_raw)),
            "differing_regions": ward_diff_regions,
        },
    }

    pca = PCA(n_components=2, svd_solver="full").fit(scaled)
    projection = pca.transform(scaled)
    corr = X.corr(method="pearson")

    return {
        "membership": membership,
        "welfare_profiles": welfare_profiles,
        "candidates": candidates,
        "inertia_k1": inertia_k1,
        "selected_k": selected_k,
        "shortlist": shortlist,
        "scaler": scaler,
        "stability": stability,
        "partition_sha256": partition_sha256,
        "projection": projection,
        "pca_variance": pca.explained_variance_ratio_,
        "correlation": corr,
    }


def attach_divorce_ratios(membership, events, expected_hash):
    """Join divorce counts and summarize external ratio profiles after membership is frozen."""
    profile = membership.merge(events, how="left", on=CODE, validate="one_to_one")
    denom = profile["jumlah_nikah"].where(profile["jumlah_nikah"].gt(0))
    for kind, numerator in RATIO_FIELDS.items():
        profile[f"rasio_{kind}"] = 100.0 * profile[numerator] / denom

    actual_hash = hashlib.sha256(
        profile[[CODE, "klaster"]].sort_values(CODE).to_csv(index=False).encode("utf-8")
    ).hexdigest()
    if actual_hash != expected_hash:
        raise ValueError("Keanggotaan klaster berubah setelah penggabungan data perceraian.")

    cluster_sizes = membership["klaster"].value_counts()

    def summarise_scenario(frame, scenario):
        rows = []
        groups = [("Semua", frame), *frame.groupby("klaster", sort=True)]
        for group, subset in groups:
            for kind in RATIO_FIELDS:
                series = subset[f"rasio_{kind}"].dropna()
                q1, q3 = series.quantile([0.25, 0.75])
                rows.append({
                    "skenario": scenario,
                    "klaster": group,
                    "jenis": kind,
                    "n_anggota_model": int(len(membership) if group == "Semua" else cluster_sizes[group]),
                    "n_wilayah_skenario": int(len(subset)),
                    "n_rasio": int(series.size),
                    "n_hilang": int(len(subset) - series.size),
                    "mean": float(series.mean()),
                    "sd": float(series.std(ddof=1)),
                    "median": float(series.median()),
                    "q1": float(q1),
                    "q3": float(q3),
                    "iqr": float(q3 - q1),
                    "min": float(series.min()),
                    "max": float(series.max()),
                })
        return rows

    ratio_profiles = pd.DataFrame([
        *summarise_scenario(profile, "semua"),
        *summarise_scenario(profile.loc[profile[CODE].ne(PASURUAN)], "tanpa_kota_pasuruan"),
    ])
    return profile, ratio_profiles


def save_geo_boundaries(welfare, source, dest):
    """Extract the 38 named East Java units from the pinned open IDN ADM2 release."""
    candidates = {}
    for feature in json.loads(source.read_text(encoding="utf-8"))["features"]:
        name = feature["properties"]["shapeName"].casefold()
        candidates.setdefault(name, []).append(feature["geometry"])

    features = []
    for code, name in welfare[[CODE, NAME]].itertuples(index=False, name=None):
        matches = candidates.get(name.removeprefix("Kabupaten ").casefold(), [])
        if len(matches) != 1:
            raise ValueError(f"Batas wilayah tidak unik atau tidak ditemukan: {name}")
        features.append({
            "type": "Feature",
            "geometry": matches[0],
            "properties": {CODE: code, NAME: name},
        })
    dest.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")),
        encoding="utf-8",
    )


# Verified label anchor coordinates (lon, lat) matching Figure 3 of the published paper.
LABEL_ANCHORS = {
    "3501": (111.146, -8.136), "3502": (111.4825, -7.9337),
    "3503": (111.617, -8.243), "3504": (111.864, -8.121),
    "3505": (112.301, -8.235), "3506": (112.1957, -7.8467),
    "3507": (112.549, -8.272), "3508": (113.204, -8.150),
    "3509": (113.5979, -8.2155), "3510": (114.198, -8.350),
    "3511": (113.868, -7.929), "3512": (114.234, -7.775),
    "3513": (113.380, -7.864), "3514": (112.812, -7.741),
    "3515": (112.7125, -7.4463), "3516": (112.532, -7.659),
    "3517": (112.273, -7.575), "3518": (111.896, -7.498),
    "3519": (111.658, -7.716), "3520": (111.310, -7.592),
    "3521": (111.2792, -7.4518), "3522": (111.7455, -7.2548),
    "3523": (111.8994, -6.951), "3524": (112.240, -7.168),
    "3525": (112.574, -7.073), "3526": (112.938, -6.980),
    "3527": (113.256, -7.125), "3528": (113.509, -6.994),
    "3529": (113.919, -7.035), "3571": (112.0075, -7.8188),
    "3572": (112.1624, -8.1034), "3573": (112.6319, -7.9828),
    "3574": (113.2051, -7.7708), "3575": (112.9099, -7.6522),
    "3576": (112.4479, -7.4676), "3577": (111.5278, -7.6228),
    "3578": (112.7439, -7.2753), "3579": (112.5305, -7.7895),
}
CITY_LABEL_POSITIONS = {
    "3571": (112.078, -7.690), "3572": (112.105, -8.634),
    "3573": (112.950, -8.580), "3574": (113.455, -7.463),
    "3575": (113.086, -7.347), "3576": (111.975, -7.402),
    "3577": (111.000, -7.838), "3578": (112.718, -6.686),
    "3579": (112.375, -7.978),
}


def join_boundaries(boundaries_path, profile):
    """Join all 38 region profiles one-to-one onto ADM2 polygons."""
    shapes = json.loads(boundaries_path.read_text(encoding="utf-8"))
    codes = [str(feature["properties"][CODE]) for feature in shapes["features"]]
    if len(codes) != 38 or set(codes) != set(profile[CODE]):
        raise ValueError("Join spasial tidak satu-ke-satu untuk 38 kode input.")
    by_code = profile.set_index(CODE).to_dict("index")
    for feature in shapes["features"]:
        props = feature["properties"]
        code = str(props[CODE])
        row = by_code[code]
        missing_ratio = pd.isna(row["rasio_total"])
        props["klaster"] = row["klaster"]
        props["klaster_label"] = f"Klaster {row['klaster']}"
        props["rasio_tersedia"] = not missing_ratio
        if missing_ratio:
            props["rasio_total_label"] = "Tidak tersedia"
            props["talak_gugat_label"] = "Tidak tersedia"
        else:
            props["rasio_total_label"] = fmt_id(row["rasio_total"], 2)
            props["talak_gugat_label"] = f"{fmt_id(row['rasio_talak'], 2)} / {fmt_id(row['rasio_gugat'], 2)}"
        for field in FEATURES:
            props[field] = fmt_id(row[field], 2)
    return shapes


def build_label_specs(shapes):
    """Prepare 38 region label entries (anchor, display text, optional city callout position)."""
    specs = []
    for feature in shapes["features"]:
        props = feature["properties"]
        code = str(props[CODE])
        full_name = props[NAME]
        lon, lat = LABEL_ANCHORS[code]
        is_city = code in CITY_LABEL_POSITIONS
        entry = {
            "code": code,
            "text": full_name if is_city else full_name.removeprefix("Kabupaten "),
            "anchor": [lat, lon],
            "is_city": is_city,
        }
        if is_city:
            clon, clat = CITY_LABEL_POSITIONS[code]
            entry["pos"] = [clat, clon]
        else:
            entry["pos"] = [lat, lon]
        specs.append(entry)
    return specs


MAP_STYLE_CSS = """<title>Peta interaktif tipologi kesejahteraan dan rasio cerai Jawa Timur</title>
      <style>
        html, body {width:100%;height:100%;margin:0;padding:0}
        .folium-map.leaflet-container {position:relative;width:100%;height:100%;background:#e9eeed;color:#20231f;font-family:system-ui,sans-serif}
        /* Cover fractional-zoom seams between the 256 px raster tiles. */
        .folium-map .leaflet-tile {width:257px!important;height:257px!important}
        .leaflet-left .map-extent {clear:none}
        .leaflet-bar button.map-reset {background:white;color:#20231f;border:0;padding:8px;cursor:pointer}
        .folium-map .leaflet-control-attribution {font-size:11px;line-height:1.4;white-space:normal;text-align:right}
        .leaflet-tooltip table, .leaflet-popup-content table {border-collapse:collapse;font:12px/1.45 system-ui,sans-serif}
        .leaflet-tooltip table th, .leaflet-popup-content table th {text-align:left;padding:2px 10px 2px 0;white-space:nowrap;vertical-align:top;color:#46433e}
        .leaflet-tooltip table td, .leaflet-popup-content table td {padding:2px 0;vertical-align:top;color:#201e1a}
        path.missing-ratio {fill:url(#hatch-cluster-a)!important}
        .map-label {background:transparent;border:0;pointer-events:none;white-space:nowrap;width:auto!important;height:auto!important}
        .map-label span {
          display:inline-block;
          transform:translate(-50%,-50%);
          font:600 9.2px/1.1 system-ui,-apple-system,sans-serif;
          color:#151a1f;
          letter-spacing:-0.01em;
          text-shadow:
            -1.1px -1.1px 0 rgba(255,255,255,0.92),
             1.1px -1.1px 0 rgba(255,255,255,0.92),
            -1.1px  1.1px 0 rgba(255,255,255,0.92),
             1.1px  1.1px 0 rgba(255,255,255,0.92),
             0      0     2.5px rgba(255,255,255,0.96);
        }
        .map-label-kota span {font-weight:700;color:#1d2733}
        .zoom-mid .map-label span {font-size:10.5px}
        .zoom-high .map-label span {font-size:11.5px}
        .map-legend {box-sizing:border-box;position:absolute;bottom:28px;left:12px;z-index:1000;background:white;
          border:1px solid #d2d4ce;border-radius:4px;padding:8px 10px;font:12px/1.45 system-ui,sans-serif}
        .map-legend b {display:block;margin-bottom:4px}
        .map-legend span {display:flex;align-items:center;gap:6px}
        .map-legend i {display:inline-block;flex:none;width:12px;height:12px;border-radius:2px}
        .map-legend i.swatch-missing {
          background-color:#376EB5;
          background-image:repeating-linear-gradient(-45deg,rgba(21,30,38,0.68) 0 1.6px,transparent 1.6px 4.6px);
          border:1px solid #151e26;
        }
        @media(max-width:600px){
          .folium-map{height:calc(100% - 88px)!important}
          .map-label span{font-size:7.6px}
          .zoom-mid .map-label span{font-size:9.2px}
          .zoom-high .map-label span{font-size:10.5px}
          .map-legend{inset:auto 0 0;height:88px;border:0;border-top:1px solid #d2d4ce;
            border-radius:0;display:grid;grid-template-columns:1fr 1fr;align-content:center;gap:3px 8px;padding:6px 10px}
          .map-legend b{grid-column:1/-1;margin:0}
          .map-legend span:last-child{grid-column:1/-1}
          .leaflet-control-attribution{max-width:100vw}
        }
      </style>"""

MAP_LEGEND_HTML = (
    '<svg aria-hidden="true" width="0" height="0" style="position:absolute;width:0;height:0;overflow:hidden">'
    '<defs><pattern id="hatch-cluster-a" width="7" height="7" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">'
    '<rect width="7" height="7" fill="#376EB5"/>'
    '<line x1="0" y1="0" x2="0" y2="7" stroke="#151e26" stroke-width="2.1"/>'
    '</pattern></defs></svg>'
    '<aside class="map-legend" aria-label="Legenda peta"><b>Tipologi kesejahteraan (k = 2)</b>'
    f'<span><i style="background:{PALETTE["A"]}"></i>Klaster A (25)</span>'
    f'<span><i style="background:{PALETTE["B"]}"></i>Klaster B (13)</span>'
    '<span><i class="swatch-missing"></i>Tanpa data cerai (3 kota di Klaster A)</span>'
    '</aside><noscript><img src="../assets/peta-statis.png" style="width:100%;height:auto" '
    'alt="Peta statis tipologi kesejahteraan 38 kabupaten dan kota di Jawa Timur tahun 2023"></noscript>'
)

TOOLTIP_SPEC = [
    (NAME, "Wilayah:"),
    ("klaster_label", "Tipologi:"),
    ("rasio_total_label", "Rasio total:"),
]

POPUP_SPEC = [
    (NAME, "Wilayah:"),
    ("klaster_label", "Tipologi:"),
    ("rasio_total_label", "Rasio total (per 100 nikah):"),
    ("talak_gugat_label", "Talak / Gugat:"),
    ("ipm", "IPM:"),
    ("tpt", "TPT (%):"),
    ("kemiskinan", "Kemiskinan (%):"),
]


if MacroElement is not None:
    class MapControls(MacroElement):
        _template = Template("""
        {% macro script(this, kwargs) %}
          const map = {{ this._parent.get_name() }};
          const regionLayer = {{ this.layer.get_name() }};
          const labelSpecs = {{ this.label_specs | tojson }};
          map.attributionControl.setPrefix('<a href="https://leafletjs.com/">Leaflet</a>');
          map.attributionControl.addAttribution({{ this.credit | tojson }});
          const labelLayer = L.layerGroup();
          labelSpecs.forEach(function (item) {
            if (item.is_city) {
              L.polyline([item.anchor, item.pos], {
                color: '#202936', weight: 0.85, opacity: 0.82, interactive: false
              }).addTo(labelLayer);
              L.circleMarker(item.anchor, {
                radius: 2.1, color: '#ffffff', weight: 0.7, fillColor: '#151e26', fillOpacity: 1, interactive: false
              }).addTo(labelLayer);
            }
            L.marker(item.pos, {
              interactive: false,
              keyboard: false,
              icon: L.divIcon({
                className: 'map-label' + (item.is_city ? ' map-label-kota' : ''),
                html: '<span>' + item.text + '</span>',
                iconSize: [0, 0],
                iconAnchor: [0, 0]
              })
            }).addTo(labelLayer);
          });
          labelLayer.addTo(map);
          function syncZoomClass() {
            const z = map.getZoom();
            const el = map.getContainer();
            el.classList.toggle('zoom-mid', z >= 8.25 && z < 9.5);
            el.classList.toggle('zoom-high', z >= 9.5);
          }
          map.on('zoomend', syncZoomClass);
          const resetView = L.control({position: 'topleft'});
          resetView.onAdd = function () {
            const box = L.DomUtil.create('div', 'leaflet-bar map-extent');
            const button = L.DomUtil.create('button', 'map-reset', box);
            button.type = 'button';
            button.textContent = 'Cakupan penuh';
            button.setAttribute('aria-label', 'Tampilkan seluruh wilayah Jawa Timur');
            L.DomEvent.disableClickPropagation(box);
            L.DomEvent.on(button, 'click', function () {
              map.fitBounds(regionLayer.getBounds(), {padding: [16, 16], animate: false});
            });
            return box;
          };
          resetView.addTo(map);
          map.fitBounds(regionLayer.getBounds(), {padding: [16, 16], animate: false});
          syncZoomClass();
          const overlays = {'Label wilayah': labelLayer};
          if (location.protocol === 'https:' || location.protocol === 'http:') {
            overlays.OpenStreetMap = {{ this.basemap.get_name() }}.addTo(map);
          }
          L.control.layers({}, overlays).addTo(map);
        {% endmacro %}
        """)

        def __init__(self, layer, basemap, label_specs):
            super().__init__()
            self._name = "MapControls"
            self.layer = layer
            self.basemap = basemap
            self.label_specs = label_specs
            self.credit = GEOMETRY_CREDIT


def _render_leaflet_html(shapes, output, leaflet_base):
    """Render standalone Leaflet 1.9.4 choropleth HTML directly when Folium is unavailable."""
    shapes_json = json.dumps(shapes, ensure_ascii=False, separators=(",", ":"))
    labels_json = json.dumps(build_label_specs(shapes), ensure_ascii=False, separators=(",", ":"))
    palette_json = json.dumps(PALETTE)
    credit_json = json.dumps(GEOMETRY_CREDIT)
    tooltip_json = json.dumps(TOOLTIP_SPEC, ensure_ascii=False)
    popup_json = json.dumps(POPUP_SPEC, ensure_ascii=False)
    html = f"""<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  {MAP_STYLE_CSS}
  <script src="{leaflet_base}/leaflet.js"></script>
  <link rel="stylesheet" href="{leaflet_base}/leaflet.css" />
</head>
<body>
  {MAP_LEGEND_HTML}
  <div class="folium-map" id="map_jatim"></div>
  <script>
    (function () {{
      const palette = {palette_json};
      const labelSpecs = {labels_json};
      const tooltipSpec = {tooltip_json};
      const popupSpec = {popup_json};
      function esc(value) {{
        return String(value ?? "").replace(/[&<>"']/g, (ch) => ({{
          "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
        }}[ch]));
      }}
      function buildTable(props, spec) {{
        return "<table>" + spec.map(([key, label]) =>
          "<tr><th>" + esc(label) + "</th><td>" + esc(props[key]) + "</td></tr>"
        ).join("") + "</table>";
      }}
      const map = L.map("map_jatim", {{
        center: [-7.1, 113.5],
        zoom: 7.5,
        zoomControl: true,
        preferCanvas: false,
        zoomSnap: 0.25,
        minZoom: 5,
        maxZoom: 13,
        scrollWheelZoom: false,
        fadeAnimation: false,
      }});
      const osm = L.tileLayer("https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png", {{
        minZoom: 0,
        maxZoom: 18,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      }});
      function styleFeature(feature) {{
        const props = feature.properties;
        const missing = !props.rasio_tersedia;
        const style = {{
          fillColor: palette[props.klaster],
          color: missing ? "#151e26" : "#2b3742",
          weight: missing ? 1.6 : 0.85,
          fillOpacity: missing ? 0.84 : 0.78,
        }};
        if (missing) {{
          style.dashArray = "4 3";
          style.className = "missing-ratio";
        }}
        return style;
      }}
      const geo_json_jatim = L.geoJson(null, {{
        style: styleFeature,
        onEachFeature: function (feature, layer) {{
          layer.on({{
            mouseover: function (e) {{
              e.target.setStyle({{weight: 2.3, fillOpacity: 0.94}});
            }},
            mouseout: function (e) {{
              geo_json_jatim.resetStyle(e.target);
            }},
          }});
          layer.bindTooltip(buildTable(feature.properties, tooltipSpec), {{sticky: true}});
          layer.bindPopup(buildTable(feature.properties, popupSpec), {{maxWidth: 320}});
        }},
      }}).addTo(map);
      function geo_json_jatim_add(data) {{
        geo_json_jatim.addData(data);
      }}
      geo_json_jatim_add({shapes_json});
      const labelLayer = L.layerGroup();
      labelSpecs.forEach(function (item) {{
        if (item.is_city) {{
          L.polyline([item.anchor, item.pos], {{
            color: "#202936", weight: 0.85, opacity: 0.82, interactive: false,
          }}).addTo(labelLayer);
          L.circleMarker(item.anchor, {{
            radius: 2.1, color: "#ffffff", weight: 0.7, fillColor: "#151e26", fillOpacity: 1, interactive: false,
          }}).addTo(labelLayer);
        }}
        L.marker(item.pos, {{
          interactive: false,
          keyboard: false,
          icon: L.divIcon({{
            className: "map-label" + (item.is_city ? " map-label-kota" : ""),
            html: "<span>" + esc(item.text) + "</span>",
            iconSize: [0, 0],
            iconAnchor: [0, 0],
          }}),
        }}).addTo(labelLayer);
      }});
      labelLayer.addTo(map);
      function syncZoomClass() {{
        const z = map.getZoom();
        const el = map.getContainer();
        el.classList.toggle("zoom-mid", z >= 8.25 && z < 9.5);
        el.classList.toggle("zoom-high", z >= 9.5);
      }}
      map.on("zoomend", syncZoomClass);
      map.attributionControl.setPrefix('<a href="https://leafletjs.com/">Leaflet</a>');
      map.attributionControl.addAttribution({credit_json});
      const resetView = L.control({{position: "topleft"}});
      resetView.onAdd = function () {{
        const box = L.DomUtil.create("div", "leaflet-bar map-extent");
        const button = L.DomUtil.create("button", "map-reset", box);
        button.type = "button";
        button.textContent = "Cakupan penuh";
        button.setAttribute("aria-label", "Tampilkan seluruh wilayah Jawa Timur");
        L.DomEvent.disableClickPropagation(box);
        L.DomEvent.on(button, "click", function () {{
          map.fitBounds(geo_json_jatim.getBounds(), {{padding: [16, 16], animate: false}});
        }});
        return box;
      }};
      resetView.addTo(map);
      map.fitBounds(geo_json_jatim.getBounds(), {{padding: [16, 16], animate: false}});
      syncZoomClass();
      const overlays = {{"Label wilayah": labelLayer}};
      if (location.protocol === "https:" || location.protocol === "http:") {{
        osm.addTo(map);
        overlays.OpenStreetMap = osm;
      }}
      L.control.layers({{}}, overlays).addTo(map);
    }})();
  </script>
</body>
</html>
"""
    output.write_text(html, encoding="utf-8")


def render_map(shapes, output):
    leaflet = (
        "../vendor/leaflet"
        if (output.parent.parent / "vendor/leaflet/leaflet.js").is_file()
        else "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist"
    )
    if folium is None:
        _render_leaflet_html(shapes, output, leaflet)
        return

    m = folium.Map(
        tiles=None,
        zoom_snap=0.25,
        minZoom=5,
        maxZoom=13,
        scroll_wheel_zoom=False,
        fade_animation=False,
    )
    m.default_js = [("leaflet", f"{leaflet}/leaflet.js")]
    m.default_css = [("leaflet_css", f"{leaflet}/leaflet.css")]
    tiles = folium.TileLayer(
        tiles="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        attr='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        name="OpenStreetMap",
        show=False,
    ).add_to(m)
    m.get_root().header.add_child(Element(MAP_STYLE_CSS))
    m.get_root().html.add_child(Element(MAP_LEGEND_HTML))

    def style_feature(feature):
        props = feature["properties"]
        missing = not props["rasio_tersedia"]
        style = {
            "fillColor": PALETTE[props["klaster"]],
            "color": "#151e26" if missing else "#2b3742",
            "weight": 1.6 if missing else 0.85,
            "fillOpacity": 0.84 if missing else 0.78,
        }
        if missing:
            style["dashArray"] = "4 3"
            style["className"] = "missing-ratio"
        return style

    layer = folium.GeoJson(
        shapes,
        name="Tipologi kesejahteraan Jawa Timur",
        control=False,
        style_function=style_feature,
        highlight_function=lambda _: {"weight": 2.3, "fillOpacity": 0.94},
        tooltip=folium.GeoJsonTooltip(
            fields=[field for field, _ in TOOLTIP_SPEC],
            aliases=[alias for _, alias in TOOLTIP_SPEC],
        ),
        popup=folium.GeoJsonPopup(
            fields=[field for field, _ in POPUP_SPEC],
            aliases=[alias for _, alias in POPUP_SPEC],
            max_width=320,
        ),
    ).add_to(m)
    MapControls(layer, tiles, build_label_specs(shapes)).add_to(m)
    m.save(output)


def save_chart(fig, path, *, transparent=False):
    fig.savefig(
        path,
        dpi=165,
        bbox_inches="tight",
        pad_inches=0.14,
        facecolor="none" if transparent else "white",
        transparent=transparent,
    )
    plt.close(fig)


def render_figures(result, profile, shapes, assets):
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#8b8982",
        "text.color": "#201e1a",
        "axes.labelcolor": "#201e1a",
        "xtick.color": "#201e1a",
        "ytick.color": "#201e1a",
    })

    # 1. Pearson correlation heatmap (3 welfare indicators, n = 38)
    fig, ax = plt.subplots(figsize=(5.0, 3.75), layout="constrained")
    corr = result["correlation"].to_numpy()
    cmap = LinearSegmentedColormap.from_list("portfolio", ["#376EB5", "#f9f8f3", "#bc5342"])
    ax.imshow(corr, cmap=cmap, vmin=-1, vmax=1, interpolation="nearest")
    ax.set_xticks(range(3), FEATURE_SHORT)
    ax.set_yticks(range(3), FEATURE_SHORT)
    ax.tick_params(length=0, pad=6)
    for spine in ax.spines.values():
        spine.set_visible(False)
    for i, j in np.ndindex(corr.shape):
        ax.text(
            j,
            i,
            fmt_id(corr[i, j], 2),
            ha="center",
            va="center",
            fontsize=11.5,
            fontweight="semibold",
            color="white" if abs(corr[i, j]) >= 0.65 else "#201e1a",
        )
    save_chart(fig, assets / "korelasi.png")

    # 2. Candidate k evaluation (silhouette k=2..10, K-Means vs Ward, singleton mark)
    candidates = result["candidates"]
    fig, ax = plt.subplots(figsize=(5.2, 3.75), layout="constrained")
    ks = candidates["k"].to_numpy()
    km_sil = candidates["silhouette"].to_numpy()
    ward_sil = candidates["ward_silhouette"].to_numpy()
    colors = ["#bc5342" if k == result["selected_k"] else ("#c5c8c3" if s > 0 else "#8aa8c7")
              for k, s in zip(ks, candidates["singletons"])]
    bars = ax.bar(ks, km_sil, width=0.58, color=colors, zorder=2, label="K-Means")
    ax.plot(ks, ward_sil, "o--", color="#46433e", markersize=4.2, linewidth=1.25, zorder=4, label="Ward")
    ax.axvline(5.5, color="#8b8982", linestyle=":", linewidth=1.0, zorder=1)
    ax.text(5.65, 0.455, "k = 6–10:\nada klaster tunggal", fontsize=7.8, color="#46433e", va="top")
    ax.annotate(
        f"k=2: {fmt_id(km_sil[0], 3)}",
        xy=(2, km_sil[0]),
        xytext=(2.35, 0.448),
        fontsize=8.8,
        fontweight="bold",
        color="#742318",
        arrowprops={"arrowstyle": "-", "color": "#742318", "lw": 0.9},
    )
    ax.set(xticks=ks, xlabel="Jumlah klaster (k)", ylabel="Silhouette rata-rata", ylim=(0, 0.48))
    ax.set_yticks([0, 0.1, 0.2, 0.3, 0.4], ["0", "0,1", "0,2", "0,3", "0,4"])
    ax.grid(axis="y", color="#e5e7e2", zorder=0)
    ax.set_axisbelow(True)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=2, frameon=False, fontsize=8.8)
    save_chart(fig, assets / "silhouette.png")

    # 3. PCA projection (3 standardized welfare indicators, n = 38)
    projection = result["projection"]
    variance = result["pca_variance"]
    membership = result["membership"]
    fig, ax = plt.subplots(figsize=(5.4, 3.65), layout="constrained")
    for cluster_id, marker in [("A", "o"), ("B", "^")]:
        subset = projection[membership["klaster"].eq(cluster_id).to_numpy()]
        ax.scatter(
            subset[:, 0],
            subset[:, 1],
            label=f"Klaster {cluster_id} (n = {len(subset)})",
            color=PALETTE[cluster_id],
            edgecolors="#201e1a",
            linewidths=0.45,
            s=46,
            marker=marker,
            zorder=3,
        )
    ax.set(
        xlabel=f"PC1 ({fmt_id(variance[0] * 100, 1)}% ragam)",
        ylabel=f"PC2 ({fmt_id(variance[1] * 100, 1)}% ragam)",
    )
    ax.set_yticks([-1.0, -0.5, 0.0, 0.5, 1.0, 1.5, 2.0, 2.5],
                  ["−1,0", "−0,5", "0,0", "0,5", "1,0", "1,5", "2,0", "2,5"])
    ax.grid(color="#d8d6ce", alpha=0.75)
    ax.set_axisbelow(True)
    ax.legend(loc="upper right", frameon=False, fontsize=8.8)
    save_chart(fig, assets / "pca.png", transparent=True)

    # 4. Post-hoc divorce ratio distribution by cluster (n = 35, linear scale 0-150)
    observed = profile.dropna(subset=["rasio_total"]).sort_values(CODE)
    offsets = dict(zip(observed[CODE], np.random.default_rng(43).uniform(-0.16, 0.16, len(observed))))
    fig, ax = plt.subplots(figsize=(5.4, 3.65), layout="constrained")
    groups = [observed.loc[observed["klaster"].eq(c)] for c in ("A", "B")]
    bp = ax.boxplot(
        [g["rasio_total"] for g in groups],
        patch_artist=True,
        widths=0.42,
        showfliers=False,
    )
    for patch, cid in zip(bp["boxes"], ("A", "B")):
        patch.set(facecolor=PALETTE[cid], alpha=0.26, edgecolor=PALETTE[cid], linewidth=1.15)
    for whisker in bp["whiskers"]:
        whisker.set(color="#46433e", linewidth=1.0)
    for cap in bp["caps"]:
        cap.set(color="#46433e", linewidth=1.0)
    for median in bp["medians"]:
        median.set(color="#201e1a", linewidth=1.8)
    for idx, (group, cid) in enumerate(zip(groups, ("A", "B")), start=1):
        ax.scatter(
            idx + group[CODE].map(offsets),
            group["rasio_total"],
            s=28,
            color=PALETTE[cid],
            alpha=0.9,
            edgecolors="white",
            linewidth=0.45,
            zorder=3,
        )
    pas = observed.loc[observed[CODE].eq(PASURUAN)].iloc[0]
    pas_x = 1 + offsets[PASURUAN]
    ax.annotate(
        f"Kota Pasuruan ({fmt_id(pas['rasio_total'], 2)})",
        xy=(pas_x, pas["rasio_total"]),
        xytext=(14, -4),
        textcoords="offset points",
        fontsize=8.6,
        color="#201e1a",
        va="center",
        arrowprops={"arrowstyle": "-", "color": "#46433e", "lw": 0.85},
    )
    ax.set_xticks([1, 2], [f"Klaster A (n = {len(groups[0])})", f"Klaster B (n = {len(groups[1])})"])
    ax.set(ylim=(0, 150), yticks=range(0, 151, 25), ylabel="Cerai per 100 nikah")
    ax.yaxis.grid(color="#d8d6ce", alpha=0.75)
    ax.set_axisbelow(True)
    save_chart(fig, assets / "rasio-cerai.png", transparent=True)

    # 5. Static choropleth fallback map (38 regions, Klaster A/B + hatched missing ratio + labels)
    fig, ax = plt.subplots(figsize=(9.2, 4.7), layout="constrained")
    ax.set_facecolor("#e9eeed")
    for feature in shapes["features"]:
        props = feature["properties"]
        geometry = feature["geometry"]
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        for polygon in polygons:
            rings = [PlotPath(ring, closed=True) for ring in polygon]
            compound = PlotPath.make_compound_path(*rings)
            ax.add_patch(PathPatch(
                compound,
                facecolor=PALETTE[props["klaster"]],
                edgecolor="#f6f6f6",
                linewidth=0.45,
            ))
            if not props["rasio_tersedia"]:
                ax.add_patch(PathPatch(
                    compound,
                    facecolor="none",
                    hatch="///",
                    edgecolor="#151e26",
                    linewidth=0.55,
                ))
    halo = [patheffects.withStroke(linewidth=1.5, foreground="white")]
    for item in build_label_specs(shapes):
        alat, alon = item["anchor"]
        plat, plon = item["pos"]
        if item["is_city"]:
            lbl = ax.annotate(
                item["text"],
                xy=(alon, alat),
                xytext=(plon, plat),
                ha="center",
                va="center",
                fontsize=6.4,
                fontweight="semibold",
                color="#1d2733",
                arrowprops={"arrowstyle": "-", "linewidth": 0.55, "color": "#202936", "shrinkA": 1.2, "shrinkB": 1.5},
                zorder=5,
            )
            ax.plot(alon, alat, "o", markersize=2.1, color="#151e26", markeredgecolor="white", markeredgewidth=0.4, zorder=5)
        else:
            lbl = ax.text(
                plon, plat, item["text"], ha="center", va="center",
                fontsize=6.3, fontweight="medium", color="#151a1f", zorder=5,
            )
        lbl.set_path_effects(halo)
    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.set(xticks=[], yticks=[])
    for spine in ax.spines.values():
        spine.set_visible(False)
    handles = [
        Patch(facecolor=PALETTE["A"], label="Klaster A (25)"),
        Patch(facecolor=PALETTE["B"], label="Klaster B (13)"),
        Patch(facecolor=PALETTE["A"], hatch="///", edgecolor="#151e26", label="Tanpa data cerai (3 kota)"),
    ]
    ax.legend(handles=handles, loc="upper left", frameon=True, facecolor="white", edgecolor="#d2d4ce", fontsize=8.2)
    save_chart(fig, assets / "peta-statis.png")


def build_summary(result, profile, ratio_profiles):
    """Build the machine-readable analysis.json summary matching the published paper."""
    membership = result["membership"]
    descriptives = []
    for col in FEATURES:
        s = profile[col].dropna()
        descriptives.append({
            "indikator": FEATURE_LABELS[col],
            "kolom": col,
            "n": int(s.size),
            "mean": float(s.mean()),
            "sd": float(s.std(ddof=1)),
            "min": float(s.min()),
            "max": float(s.max()),
        })
    rt = profile["rasio_total"].dropna()
    descriptives.append({
        "indikator": "Rasio cerai total",
        "kolom": "rasio_total",
        "n": int(rt.size),
        "mean": float(rt.mean()),
        "sd": float(rt.std(ddof=1)),
        "median": float(rt.median()),
        "min": float(rt.min()),
        "max": float(rt.max()),
    })

    cluster_profiles = []
    for row in result["welfare_profiles"].to_dict("records"):
        cid = row["klaster"]
        members = profile.loc[profile["klaster"].eq(cid), NAME].tolist()
        kab = sorted(m.removeprefix("Kabupaten ") for m in members if m.startswith("Kabupaten "))
        kota = sorted(m.removeprefix("Kota ") for m in members if m.startswith("Kota "))
        cluster_profiles.append({
            **row,
            "n": int(row["n"]),
            "silhouette_negatif": int(row["silhouette_negatif"]),
            "kabupaten": kab,
            "kota": kota,
        })

    return {
        "publication": PUBLICATION,
        "year": 2023,
        "rows": int(len(profile)),
        "modeled": int(len(membership)),
        "ratio_available": int(profile["rasio_total"].notna().sum()),
        "missing_ratio_regions": MISSING_RATIO_CODES,
        "features": FEATURES,
        "descriptives": descriptives,
        "pearson_correlation": {
            row_name: {col_name: float(val) for col_name, val in col_vals.items()}
            for row_name, col_vals in result["correlation"].to_dict().items()
        },
        "scaler": {
            "mean": result["scaler"].mean_.tolist(),
            "scale": result["scaler"].scale_.tolist(),
        },
        "selected_k": result["selected_k"],
        "shortlist": result["shortlist"],
        "inertia_k1": result["inertia_k1"],
        "candidates": result["candidates"].to_dict("records"),
        "stability": result["stability"],
        "partition_sha256": result["partition_sha256"],
        "cluster_profile": cluster_profiles,
        "ratio_profile": ratio_profiles.to_dict("records"),
        "pca_variance": result["pca_variance"].tolist(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/data_jatim_indicators.csv")
    parser.add_argument("--divorce-types", type=Path, default=ROOT / "data/bps_divorce_types_2023.csv")
    parser.add_argument("--boundaries", type=Path, default=ROOT / "docs/maps/jatim-adm2.geojson")
    parser.add_argument("--source-geometry", type=Path, help="Optional pinned geoBoundaries national file to extract.")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs/portfolio")
    args = parser.parse_args()

    welfare = prepare_welfare_data(args.data)
    result = cluster_welfare(welfare)
    events = load_divorce_events(args.divorce_types, args.data)
    profile, ratio_profiles = attach_divorce_ratios(result["membership"], events, result["partition_sha256"])

    assets, maps = (args.output_dir / name for name in ("assets", "maps"))
    for directory in (assets, maps):
        directory.mkdir(parents=True, exist_ok=True)
    boundaries = args.boundaries
    if args.source_geometry:
        boundaries = maps / "jatim-adm2.geojson"
        save_geo_boundaries(welfare, args.source_geometry, boundaries)

    shapes = join_boundaries(boundaries, profile)
    render_map(shapes, maps / "map_cluster.html")
    render_figures(result, profile, shapes, assets)

    export_cols = [
        CODE, NAME, *FEATURES, "klaster", "silhouette",
        *EVENT_COLUMNS, "rasio_total", "rasio_talak", "rasio_gugat",
    ]
    profile[export_cols].to_csv(assets / "cluster-result.csv", index=False, float_format="%.10g")

    summary = build_summary(result, profile, ratio_profiles)
    (assets / "analysis.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(result["welfare_profiles"].round(3).to_string(index=False))
    print(f"k terpilih: {result['selected_k']} | Silhouette: {result['candidates'].iloc[0]['silhouette']:.4f}")
    print(f"Partition SHA-256: {result['partition_sha256']}")
    print(
        ratio_profiles.loc[ratio_profiles["skenario"].eq("semua") & ratio_profiles["klaster"].ne("Semua"),
                           ["jenis", "klaster", "n_rasio", "median", "q1", "q3", "mean"]]
        .round(2)
        .to_string(index=False)
    )
    print(f"Artefak ditulis ke {args.output_dir}")


if __name__ == "__main__":
    main()
