"""Regenerate the portfolio's analysis artifacts and standalone Folium map."""

import argparse
import json
from pathlib import Path

import folium
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from branca.element import Element, MacroElement, Template
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import PathPatch
from matplotlib.path import Path as PlotPath
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1]
CODE = "kode_wilayah"
NAME = "kabupaten_kota"
RATIO = "rasio_cerai"
FEATURES = ["ipm", "tpt", "kemiskinan", RATIO]
FEATURE_NAMES = ["IPM", "TPT", "Kemiskinan", "Rasio cerai"]
COUNTS = ["jumlah_nikah", "jumlah_cerai"]
EXCLUDED = {
    "3572": "Data perceraian tidak tersedia",
    "3575": "Rasio ekstrem pada input (138,61)",
    "3576": "Data perceraian tidak tersedia",
    "3579": "Data perceraian tidak tersedia",
}
PALETTE = {
    "Lebih rendah": "#488775",
    "Sedang": "#efc673",
    "Lebih tinggi": "#bc5342",
    "Tidak dianalisis": "#c4c5c0",
}
GEOMETRY_SOURCE = (
    "https://www.geoboundaries.org/api/current/gbOpen/IDN/ADM2/"
)
GEOMETRY_CREDIT = (
    'Batas: BPS, WFP, OCHA ROAP via <a href="' + GEOMETRY_SOURCE
    + '">geoBoundaries</a> &middot; <a href="https://creativecommons.org/licenses/by/3.0/igo/">CC BY 3.0 IGO</a>'
)
# Mainland + Madura on entry; the full extent (including outer islands) is available from the map.
OVERVIEW = [[-8.85, 110.87], [-6.80, 114.65]]


def prepare_data(path):
    raw = pd.read_csv(path, sep=";", dtype={CODE: str})
    required = [CODE, NAME, *FEATURES[:3], *COUNTS]
    missing = set(required) - set(raw.columns)
    if missing:
        raise ValueError(f"Kolom input tidak lengkap: {sorted(missing)}")
    raw[CODE] = raw[CODE].str.strip()
    if raw[CODE].isna().any() or not raw[CODE].str.fullmatch(r"35\d{2}").all():
        raise ValueError("Diperlukan kode kabupaten/kota Jawa Timur dengan empat digit.")
    if len(raw) != 38 or not raw[CODE].is_unique or not raw[NAME].is_unique or raw[NAME].isna().any():
        raise ValueError("Diperlukan tepat 38 kabupaten/kota dengan kode dan nama unik.")
    for column in [*FEATURES[:3], *COUNTS]:
        raw[column] = pd.to_numeric(raw[column], errors="coerce")
    raw[RATIO] = raw["jumlah_cerai"].div(raw["jumlah_nikah"].where(raw["jumlah_nikah"] > 0)).mul(100)
    analysis = raw.loc[~raw[CODE].isin(EXCLUDED)].copy()
    if len(analysis) != 34 or not np.isfinite(analysis[FEATURES].to_numpy()).all():
        raise ValueError("Sampel final harus berisi 34 wilayah dengan empat fitur numerik lengkap.")
    if (analysis["jumlah_cerai"] < 0).any():
        raise ValueError("Jumlah perceraian tidak boleh negatif.")
    return raw, analysis


def cluster(analysis):
    rows = analysis.copy()
    scaled = StandardScaler().fit_transform(rows[FEATURES])
    scores = {}
    for k in range(2, 6):
        labels = KMeans(n_clusters=k, random_state=42, n_init=10).fit_predict(scaled)
        scores[k] = silhouette_score(scaled, labels)
        if k == 3:
            rows["cluster"] = labels
    profile = rows.groupby("cluster")[FEATURES].mean().sort_values(RATIO)
    labels = dict(zip(profile.index, list(PALETTE)[:3]))
    rows["profil_rasio"] = rows["cluster"].map(labels)
    profile.insert(0, "wilayah", rows.groupby("cluster").size())
    profile.insert(0, "profil_rasio", profile.index.map(labels))
    pca = PCA(n_components=2)
    projection = pca.fit_transform(scaled)
    return rows, profile, scores, projection, pca.explained_variance_ratio_


def save_geo_boundaries(raw, source, dest):
    """Extract the 38 named units from the pinned open IDN ADM2 release."""
    candidates = {}
    for feature in json.loads(source.read_text(encoding="utf-8"))["features"]:
        name = feature["properties"]["shapeName"].casefold()
        candidates.setdefault(name, []).append(feature["geometry"])

    features = []
    for code, name in raw[[CODE, NAME]].itertuples(index=False, name=None):
        matches = candidates.get(name.removeprefix("Kabupaten ").casefold(), [])
        if len(matches) != 1:
            raise ValueError(f"Batas wilayah tidak unik atau tidak ditemukan: {name}")
        features.append({
            "type": "Feature",
            "geometry": matches[0],
            "properties": {CODE: code, NAME: name},
        })
    dest.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")), encoding="utf-8")


def join_boundaries(boundaries, raw, rows):
    shapes = json.loads(boundaries.read_text(encoding="utf-8"))
    codes = [feature["properties"][CODE] for feature in shapes["features"]]
    if len(codes) != 38 or set(codes) != set(raw[CODE]):
        raise ValueError("Join spasial tidak satu-ke-satu untuk 38 kode input.")
    by_code = rows.set_index(CODE).to_dict("index")
    for feature in shapes["features"]:
        props = feature["properties"]
        code = props[CODE]
        row = by_code.get(code)
        props["profil_rasio"] = row["profil_rasio"] if row else "Tidak dianalisis"
        props["rasio_label"] = f"{row[RATIO]:.2f}".replace(".", ",") if row else "Tidak tersedia"
        props["catatan"] = EXCLUDED.get(code, "Termasuk dalam analisis")
        for field in FEATURES[:3]:
            props[field] = f"{row[field]:.2f}".replace(".", ",") if row else "Tidak ditampilkan"
    return shapes


class MapControls(MacroElement):
    _template = Template("""
    {% macro script(this, kwargs) %}
      const overview = {{ this.overview | tojson }};
      const map = {{ this._parent.get_name() }};
      map.attributionControl.setPrefix('<a href="https://leafletjs.com/">Leaflet</a>');
      map.attributionControl.addAttribution({{ this.credit | tojson }});
      const resetView = L.control({position: 'topleft'});
      resetView.onAdd = function () {
        const box = L.DomUtil.create('div', 'leaflet-bar map-extent');
        const button = L.DomUtil.create('button', 'map-reset', box);
        button.type = 'button';
        button.textContent = 'Cakupan penuh';
        button.setAttribute('aria-label', 'Tampilkan seluruh wilayah Jawa Timur');
        L.DomEvent.disableClickPropagation(box);
        L.DomEvent.on(button, 'click', function () {
          map.fitBounds({{ this.layer.get_name() }}.getBounds(), {padding: [14, 14], animate: false});
        });
        return box;
      };
      resetView.addTo(map);
      map.fitBounds(overview, {padding: [14, 14], animate: false});
      if (location.protocol === 'https:' || location.protocol === 'http:') {
        const streetMap = {{ this.basemap.get_name() }}.addTo(map);
        L.control.layers({}, {OpenStreetMap: streetMap}).addTo(map);
      }
    {% endmacro %}
    """)

    def __init__(self, layer, basemap):
        super().__init__()
        self._name = "MapControls"
        self.layer = layer
        self.basemap = basemap
        self.overview = OVERVIEW
        self.credit = GEOMETRY_CREDIT


def render_map(shapes, output):
    m = folium.Map(tiles=None, zoom_snap=0.25, minZoom=5, maxZoom=13, scroll_wheel_zoom=False, fade_animation=False)
    leaflet = "../vendor/leaflet" if (output.parent.parent / "vendor/leaflet/leaflet.js").is_file() else "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist"
    m.default_js = [("leaflet", f"{leaflet}/leaflet.js")]
    m.default_css = [("leaflet_css", f"{leaflet}/leaflet.css")]
    tiles = folium.TileLayer(
        tiles="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        attr='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        name="OpenStreetMap",
        show=False,
    ).add_to(m)
    m.get_root().header.add_child(Element("""<title>Peta interaktif rasio cerai Jawa Timur</title>
      <style>
        .folium-map.leaflet-container {background:#e9eeed;color:#20231f;font-family:system-ui,sans-serif}
        /* Cover fractional-zoom seams between the 256 px raster tiles. */
        .folium-map .leaflet-tile {width:257px!important;height:257px!important}
        .leaflet-left .map-extent {clear:none}
        .leaflet-bar button.map-reset {background:white;color:#20231f;border:0;padding:8px;cursor:pointer}
        .folium-map .leaflet-control-attribution {font-size:11px;line-height:1.4;white-space:normal;text-align:right}
        .leaflet-popup-content table th {text-align:left;padding-right:8px}
        .map-legend {position:absolute;bottom:28px;left:12px;z-index:1000;background:white;
          border:1px solid #d2d4ce;border-radius:4px;padding:8px 10px;font:12px/1.45 system-ui,sans-serif}
        .map-legend b {display:block;margin-bottom:4px}
        .map-legend span {display:block}
        .map-legend i {display:inline-block;width:10px;height:10px;margin-right:6px;border-radius:2px}
        @media(max-width:600px){
          .folium-map{height:calc(100% - 70px)!important}
          .map-legend{inset:auto 0 0;height:70px;border:0;border-top:1px solid #d2d4ce;
            border-radius:0;display:grid;grid-template-columns:1fr 1fr;padding:6px 10px}
          .map-legend b{grid-column:1/-1;margin:0}
          .leaflet-control-attribution{max-width:100vw}
        }
      </style>"""))
    m.get_root().html.add_child(Element(
        '<aside class="map-legend" aria-label="Legenda peta"><b>Profil rerata rasio cerai</b>'
        + "".join(f'<span><i style="background:{color}"></i>{label}</span>' for label, color in PALETTE.items())
        + '</aside><noscript><img src="../assets/peta-statis.png" style="width:100%;height:auto" alt="Peta statis profil klaster rasio cerai di Jawa Timur"></noscript>'
    ))
    aliases = ["Wilayah:", "Profil klaster:", "Rasio cerai per 100 nikah:", "Status:"]
    fields = [NAME, "profil_rasio", "rasio_label", "catatan"]
    layer = folium.GeoJson(
        shapes,
        name="Profil klaster rasio cerai",
        control=False,
        style_function=lambda feature: {
            "fillColor": PALETTE[feature["properties"]["profil_rasio"]],
            "color": "#3d5048",
            "weight": 0.8,
            "fillOpacity": 0.76,
        },
        highlight_function=lambda _: {"weight": 2.2, "fillOpacity": 0.94},
        tooltip=folium.GeoJsonTooltip(fields=[NAME, "rasio_label"], aliases=["Wilayah:", "Rasio cerai:"]),
        popup=folium.GeoJsonPopup(fields=[*fields, *FEATURES[:3]], aliases=[*aliases, "IPM:", "TPT (%):", "Kemiskinan (%):"], max_width=310),
    ).add_to(m)
    MapControls(layer, tiles).add_to(m)
    m.save(output)


def save_chart(fig, path, *, transparent=False):
    fig.savefig(path, dpi=155, bbox_inches="tight", pad_inches=0.14,
                facecolor="none" if transparent else "white", transparent=transparent)
    plt.close(fig)


def render_figures(rows, scores, projection, variance, shapes, assets):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#a6a7a0"})
    fig, ax = plt.subplots(figsize=(5, 3.6), layout="constrained")
    corr = rows[FEATURES].corr().to_numpy()
    cmap = LinearSegmentedColormap.from_list("portfolio", ["#2b6d5e", "#f9f8f3", "#a73727"])
    ax.imshow(corr, cmap=cmap, vmin=-1, vmax=1)
    ax.set_xticks(range(4), FEATURE_NAMES, rotation=22, ha="right")
    ax.set_yticks(range(4), FEATURE_NAMES)
    ax.tick_params(length=0)
    for i, j in np.ndindex(corr.shape):
        ax.text(j, i, f"{corr[i, j]:.2f}".replace(".", ","), ha="center", va="center", color="white" if abs(corr[i, j]) > 0.67 else "#201e1a")
    save_chart(fig, assets / "korelasi.png")

    fig, ax = plt.subplots(figsize=(5, 3.6), layout="constrained")
    bars = ax.bar(list(scores), list(scores.values()), width=0.57, color=["#bc5342" if k == 3 else "#a8bfb5" for k in scores])
    ax.bar_label(bars, labels=[f"{score:.3f}".replace(".", ",") for score in scores.values()], padding=5)
    ax.set(xticks=list(scores), xlabel="Jumlah klaster (k)", ylabel="Silhouette", ylim=(0, 0.42))
    ax.set_yticks([0, 0.1, 0.2, 0.3, 0.4], ["0", "0,1", "0,2", "0,3", "0,4"])
    ax.grid(axis="y", color="#e5e7e2")
    ax.set_axisbelow(True)
    save_chart(fig, assets / "silhouette.png")

    fig, ax = plt.subplots(figsize=(5.2, 3.6), layout="constrained")
    for label in list(PALETTE)[:3]:
        subset = projection[rows["profil_rasio"].eq(label).to_numpy()]
        ax.scatter(*subset.T, label=label, color=PALETTE[label], edgecolors="#393c37", linewidths=0.55, s=48, zorder=3)
    ax.set(xlabel=f"PC1 ({variance[0]:.2%})".replace(".", ","), ylabel=f"PC2 ({variance[1]:.2%})".replace(".", ","))
    ax.grid(color="#e5e7e2")
    ax.legend(loc="best", frameon=False, fontsize=8)
    save_chart(fig, assets / "pca.png", transparent=True)

    fig, ax = plt.subplots(figsize=(9, 4.1), layout="constrained")
    ax.set_facecolor("#e9eeed")
    for feature in shapes["features"]:
        geometry = feature["geometry"]
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        for polygon in polygons:
            # Compound paths preserve interior rings in the source polygons.
            rings = [PlotPath(ring, closed=True) for ring in polygon]
            patch = PathPatch(PlotPath.make_compound_path(*rings), facecolor=PALETTE[feature["properties"]["profil_rasio"]], edgecolor="#3d5048", linewidth=0.5)
            ax.add_patch(patch)
    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.set(xticks=[], yticks=[])
    for spine in ax.spines.values():
        spine.set_visible(False)
    save_chart(fig, assets / "peta-statis.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/data_jatim_indicators.csv")
    parser.add_argument("--boundaries", type=Path, default=ROOT / "docs/maps/jatim-adm2.geojson")
    parser.add_argument("--source-geometry", type=Path, help="Optional pinned geoBoundaries national file to extract.")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs/portfolio")
    args = parser.parse_args()

    raw, analysis = prepare_data(args.data)
    rows, profile, scores, projection, variance = cluster(analysis)
    assets, maps = (args.output_dir / name for name in ("assets", "maps"))
    for directory in (assets, maps):
        directory.mkdir(parents=True, exist_ok=True)
    boundaries = args.boundaries
    if args.source_geometry:
        boundaries = maps / "jatim-adm2.geojson"
        save_geo_boundaries(raw, args.source_geometry, boundaries)
    shapes = join_boundaries(boundaries, raw, rows)
    render_map(shapes, maps / "map_cluster.html")
    render_figures(rows, scores, projection, variance, shapes, assets)
    rows[[CODE, NAME, "cluster", "profil_rasio", *FEATURES]].to_csv(assets / "cluster-result.csv", index=False)
    stats = {
        "rows": len(raw),
        "modeled": len(rows),
        "excluded": EXCLUDED,
        "silhouette": scores,
        "cluster_profile": profile.reset_index().to_dict("records"),
        "pca_variance": variance.tolist(),
    }
    (assets / "analysis.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    print(profile.round(3).to_string())
    print("Silhouette:", {k: round(v, 3) for k, v in scores.items()})
    print(f"Artefak ditulis ke {args.output_dir}")


if __name__ == "__main__":
    main()
