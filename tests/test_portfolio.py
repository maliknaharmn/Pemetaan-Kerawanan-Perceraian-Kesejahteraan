import json
import re
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from scripts.build_portfolio import CODE, FEATURES, NAME, RATIO, cluster, join_boundaries, prepare_data


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


class PortfolioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.sample = prepare_data(ROOT / "data/data_jatim_indicators.csv")
        with threadpool_limits(limits=1):
            cls.rows, cls.profile, cls.scores, _, cls.variance = cluster(cls.sample)

    def test_release_metrics(self):
        summary = json.loads((DOCS / "assets/analysis.json").read_text(encoding="utf-8"))
        self.assertEqual((summary["rows"], summary["modeled"]), (38, 34))
        self.assertEqual(self.profile["wilayah"].tolist(), [8, 22, 4])
        self.assertEqual(max(self.scores, key=self.scores.get), 3)
        for k, score in self.scores.items():
            self.assertAlmostEqual(summary["silhouette"][str(k)], score)
        np.testing.assert_allclose(summary["pca_variance"], self.variance)
        published_profile = pd.DataFrame(summary["cluster_profile"]).set_index("cluster")
        pd.testing.assert_frame_equal(self.profile, published_profile, check_index_type=False)
        expected = self.rows[[CODE, NAME, "cluster", "profil_rasio", *FEATURES]]
        actual = pd.read_csv(DOCS / "assets/cluster-result.csv", dtype={CODE: str})
        pd.testing.assert_frame_equal(expected.reset_index(drop=True), actual, check_dtype=False)

    def test_published_map_matches_results(self):
        expected = join_boundaries(DOCS / "maps/jatim-adm2.geojson", self.raw, self.rows)
        html = (DOCS / "maps/map_cluster.html").read_text(encoding="utf-8")
        start = re.search(r"geo_json_\w+_add\((?=\{)", html)
        self.assertIsNotNone(start)
        actual, _ = json.JSONDecoder().raw_decode(html[start.end():])
        self.assertEqual(
            {f["properties"][CODE]: f["properties"] for f in expected["features"]},
            {f["properties"][CODE]: f["properties"] for f in actual["features"]},
        )
        self.assertEqual(len(actual["features"]), 38)

    def test_pasuruan_sensitivity(self):
        complete = self.raw.dropna(subset=FEATURES)
        self.assertEqual(len(complete), 35)
        self.assertGreater(complete.loc[complete[CODE].eq("3575"), RATIO].item(), 100)
        features = StandardScaler().fit_transform(complete[FEATURES])
        with threadpool_limits(limits=1):
            labels = KMeans(n_clusters=3, random_state=42, n_init=10).fit_predict(features)
        alternative = complete.assign(label=labels).set_index(CODE)["label"]
        ari = adjusted_rand_score(self.rows["cluster"], alternative.loc[self.rows[CODE]])
        self.assertEqual(sorted(alternative.value_counts()), [1, 13, 21])
        self.assertAlmostEqual(ari, 0.313, places=3)
        self.assertAlmostEqual(silhouette_score(features, labels), 0.371, places=3)
