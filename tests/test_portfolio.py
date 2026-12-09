import json
import re
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.build_portfolio import (
    CODE,
    EVENT_COLUMNS,
    FEATURES,
    NAME,
    attach_divorce_ratios,
    cluster_welfare,
    join_boundaries,
    load_divorce_events,
    prepare_welfare_data,
)


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
EXPECTED_PARTITION_SHA256 = "b99e5f5bfe78743eb82067cd09c52953915de3dddd8b67bdfee4b06c45ed9ca9"


class PortfolioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.welfare = prepare_welfare_data(ROOT / "data/data_jatim_indicators.csv")
        cls.result = cluster_welfare(cls.welfare)
        cls.events = load_divorce_events(
            ROOT / "data/bps_divorce_types_2023.csv",
            ROOT / "data/data_jatim_indicators.csv",
        )
        cls.profile, cls.ratio_profiles = attach_divorce_ratios(
            cls.result["membership"], cls.events, cls.result["partition_sha256"]
        )

    def test_published_cluster_and_stability_metrics(self):
        self.assertEqual(len(self.welfare), 38)
        self.assertEqual(self.result["selected_k"], 2)
        self.assertEqual(self.result["shortlist"], [2])
        self.assertEqual(self.result["partition_sha256"], EXPECTED_PARTITION_SHA256)

        candidates = self.result["candidates"].set_index("k")
        self.assertAlmostEqual(candidates.loc[2, "silhouette"], 0.416, places=3)
        self.assertAlmostEqual(candidates.loc[3, "silhouette"], 0.378, places=3)
        self.assertAlmostEqual(candidates.loc[2, "davies_bouldin"], 0.893, places=3)
        self.assertAlmostEqual(candidates.loc[3, "davies_bouldin"], 0.868, places=3)
        self.assertAlmostEqual(candidates.loc[2, "calinski_harabasz"], 35.91, places=2)
        self.assertAlmostEqual(candidates.loc[3, "calinski_harabasz"], 36.96, places=2)
        self.assertEqual(candidates.loc[2, "sizes"], "13/25")
        self.assertTrue((candidates.loc[6:10, "singletons"] == 1).all())

        # Table 2 centroids
        wp = self.result["welfare_profiles"].set_index("klaster")
        self.assertEqual(wp.loc["A", "n"], 25)
        self.assertEqual(wp.loc["B", "n"], 13)
        self.assertAlmostEqual(wp.loc["A", "ipm"], 76.32, places=2)
        self.assertAlmostEqual(wp.loc["A", "tpt"], 5.33, places=2)
        self.assertAlmostEqual(wp.loc["A", "kemiskinan"], 8.06, places=2)
        self.assertAlmostEqual(wp.loc["B", "ipm"], 68.60, places=2)
        self.assertAlmostEqual(wp.loc["B", "tpt"], 3.38, places=2)
        self.assertAlmostEqual(wp.loc["B", "kemiskinan"], 14.59, places=2)

        # Pearson correlations among welfare features (n=38)
        corr = self.result["correlation"]
        self.assertAlmostEqual(corr.loc["ipm", "kemiskinan"], -0.81, places=2)
        self.assertAlmostEqual(corr.loc["ipm", "tpt"], 0.62, places=2)
        self.assertAlmostEqual(corr.loc["tpt", "kemiskinan"], -0.56, places=2)

        # PCA variance (Figure 1)
        np.testing.assert_allclose(self.result["pca_variance"], [0.77837072, 0.15958069], atol=1e-6)

        # Stability: 20 seeds, 38 leave-one-out, Ward k=2
        stab = self.result["stability"]
        self.assertEqual(stab["seeds"]["count"], 20)
        self.assertAlmostEqual(stab["seeds"]["ari_median"], 1.0, places=6)
        self.assertAlmostEqual(stab["seeds"]["ari_min"], 1.0, places=6)
        self.assertEqual(stab["leave_one_out"]["n_valid"], 38)
        self.assertAlmostEqual(stab["leave_one_out"]["ari_median"], 1.0, places=6)
        self.assertAlmostEqual(stab["leave_one_out"]["ari_min"], 0.891, places=3)
        self.assertAlmostEqual(stab["ward"]["ari"], 0.894, places=3)
        self.assertEqual([r[CODE] for r in stab["ward"]["differing_regions"]], ["3522"])

    def test_published_ratio_profiles_and_sensitivity(self):
        missing = self.profile.loc[self.profile["rasio_total"].isna()]
        self.assertEqual(set(missing[CODE]), {"3572", "3576", "3579"})
        self.assertTrue(missing["klaster"].eq("A").all())
        self.assertEqual(int(self.profile["rasio_total"].notna().sum()), 35)
        self.assertAlmostEqual(
            self.profile.loc[self.profile[CODE].eq("3575"), "rasio_total"].item(), 138.61, places=2
        )

        # Table 3 published medians & means
        rp = self.ratio_profiles.set_index(["skenario", "jenis", "klaster"])
        self.assertAlmostEqual(rp.loc[("semua", "total", "Semua"), "median"], 30.65, places=2)
        self.assertAlmostEqual(rp.loc[("semua", "total", "A"), "median"], 31.88, places=2)
        self.assertAlmostEqual(rp.loc[("semua", "total", "A"), "mean"], 36.76, places=2)
        self.assertAlmostEqual(rp.loc[("semua", "total", "B"), "median"], 29.59, places=2)
        self.assertAlmostEqual(rp.loc[("semua", "total", "B"), "mean"], 28.66, places=2)
        self.assertAlmostEqual(rp.loc[("semua", "talak", "A"), "median"], 8.24, places=2)
        self.assertAlmostEqual(rp.loc[("semua", "talak", "B"), "median"], 8.26, places=2)
        self.assertAlmostEqual(rp.loc[("semua", "gugat", "A"), "median"], 23.41, places=2)
        self.assertAlmostEqual(rp.loc[("semua", "gugat", "B"), "median"], 20.85, places=2)

        # Sensitivity without Kota Pasuruan (cluster membership fixed)
        self.assertAlmostEqual(rp.loc[("tanpa_kota_pasuruan", "total", "A"), "median"], 31.38, places=2)
        self.assertAlmostEqual(rp.loc[("tanpa_kota_pasuruan", "total", "A"), "mean"], 31.91, places=2)
        self.assertEqual(int(rp.loc[("tanpa_kota_pasuruan", "total", "A"), "n_rasio"]), 21)

    def test_release_artifacts_match_pipeline(self):
        summary = json.loads((DOCS / "assets/analysis.json").read_text(encoding="utf-8"))
        self.assertEqual((summary["rows"], summary["modeled"], summary["ratio_available"]), (38, 38, 35))
        self.assertEqual(summary["selected_k"], 2)
        self.assertEqual(summary["partition_sha256"], EXPECTED_PARTITION_SHA256)
        self.assertEqual(
            summary["publication"]["article_url"],
            "https://journal.uii.ac.id/khazanah/article/view/51313",
        )
        np.testing.assert_allclose(summary["pca_variance"], self.result["pca_variance"])

        export_cols = [
            CODE, NAME, *FEATURES, "klaster", "silhouette",
            *EVENT_COLUMNS, "rasio_total", "rasio_talak", "rasio_gugat",
        ]
        expected_csv = self.profile[export_cols].reset_index(drop=True)
        actual_csv = pd.read_csv(DOCS / "assets/cluster-result.csv", dtype={CODE: str})
        pd.testing.assert_frame_equal(expected_csv, actual_csv, check_dtype=False, rtol=1e-6)

        for chart in ("korelasi.png", "silhouette.png", "pca.png", "rasio-cerai.png", "peta-statis.png"):
            self.assertTrue((DOCS / "assets" / chart).is_file(), f"Missing {chart}")

    def test_published_map_matches_results(self):
        expected = join_boundaries(DOCS / "maps/jatim-adm2.geojson", self.profile)
        html = (DOCS / "maps/map_cluster.html").read_text(encoding="utf-8")
        start = re.search(r"geo_json_\w+_add\((?=\{)", html)
        self.assertIsNotNone(start)
        actual, _ = json.JSONDecoder().raw_decode(html[start.end():])
        self.assertEqual(
            {f["properties"][CODE]: f["properties"] for f in expected["features"]},
            {f["properties"][CODE]: f["properties"] for f in actual["features"]},
        )
        self.assertEqual(len(actual["features"]), 38)
        missing_features = [f for f in actual["features"] if not f["properties"]["rasio_tersedia"]]
        self.assertEqual({f["properties"][CODE] for f in missing_features}, {"3572", "3576", "3579"})
        self.assertTrue(all(f["properties"]["klaster"] == "A" for f in missing_features))
        # Verify 38 region labels and full-extent default view are present in map HTML.
        self.assertIn("map-label", html)
        self.assertIn("Kota Surabaya", html)
        self.assertIn("Banyuwangi", html)
        self.assertIn("getBounds()", html)


if __name__ == "__main__":
    unittest.main()
