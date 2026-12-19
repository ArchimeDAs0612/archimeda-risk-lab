import copy
import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from risklab.review_graph import Edge, canonical_signal, cohort, peer_counts
from risklab.review_policy import admit, allocate, replay, schedule, select, settle
from risklab.review_replication import summarize
from risklab.review_study import evaluate, experiment, fit_and_freeze, main
from risklab.rule_evidence import fingerprint


class GraphBoundaryTests(unittest.TestCase):
    def test_normal_tail_has_one_input_representation_across_platforms(self):
        # Stable replication seed 8008. The two adjacent float64 encodings
        # previously produced different cohort digests on macOS and Linux.
        mac, linux = 3.7943661823392283, 3.794366182339228
        self.assertNotEqual(mac, linux)
        self.assertEqual(canonical_signal(mac), 3.7943661823)
        self.assertEqual(canonical_signal(mac), canonical_signal(linux))
        self.assertNotEqual(canonical_signal(mac), canonical_signal(mac + 1e-9))
        rows, _ = cohort(8008, 2, 400)
        self.assertEqual(next(r["signal"] for r in rows if r["id"] == "w2d297a1"), canonical_signal(mac))

    def test_future_self_duplicate_delayed_and_exact_ties(self):
        decisions = [dict(id="a", device="D", t=t) for t in (5, 6, 10, 11)]
        edges = [Edge("a", "D", 1, 1), Edge("b", "D", 4, 5), Edge("b", "D", 4, 5),
                 Edge("c", "D", 1, 10), Edge("d", "D", 10, 10), Edge("e", "E", 1, 1)]
        self.assertEqual(peer_counts(decisions, edges), [0, 1, 1, 3])
        with self.assertRaises(ValueError):
            peer_counts(decisions, [Edge("a", "D", 3, 1)])

    def test_peer_counts_match_independent_sql(self):
        rows = [{"id": str(i), "device": str(i % 4), "t": i} for i in range(100)]
        edges = [Edge(str(i % 19), str(i % 4), i, i + i % 7) for i in range(150)]
        with closing(sqlite3.connect(":memory:")) as con:
            con.execute("CREATE TABLE edges (account TEXT, device TEXT, ts INT, visible INT)")
            con.executemany("INSERT INTO edges VALUES (?, ?, ?, ?)", edges)
            query = ("SELECT COUNT(DISTINCT account) FROM edges WHERE account <> :id "
                     "AND device = :device AND ts < :t AND visible < :t")
            self.assertEqual(peer_counts(rows, edges), [con.execute(query, r).fetchone()[0] for r in rows])

    def test_disjoint_units_and_label_maturity(self):
        seen = set()
        previous = -1
        for i in range(4):
            rows, info = cohort(11, i, 20)
            units = {r[k] for r in rows for k in ("device", "id")}
            self.assertEqual(len(units), len(rows) + 20)
            self.assertFalse(seen & units)
            seen.update(units)
            self.assertGreater(info["first"], previous)
            previous = info["matured"]

    def test_late_label_swap_cannot_change_features_scores_or_allocation(self):
        frozen, _ = fit_and_freeze(cohort(317, 0, 650)[0], cohort(317, 1, 380)[0])
        before = copy.deepcopy(frozen)
        rows = cohort(317, 2, 400)[0]
        original, ids = evaluate(rows, frozen, 55, 3)
        swapped = [dict(r, y=1-r["y"]) for r in rows]
        altered, after = evaluate(swapped, frozen, 55, 3)
        self.assertEqual(frozen, before)
        self.assertEqual(ids, after)
        self.assertGreater(len(ids), 0)
        self.assertEqual([r["score"] for r in rows], [r["score"] for r in swapped])
        self.assertNotEqual(original["joint"]["cost"], altered["joint"]["cost"])


class PolicyTests(unittest.TestCase):
    def test_infeasible_capacity_and_corrupt_second_count(self):
        rows = [dict(id="x", y=1, score=1, peers=0, local=3000)]
        with self.assertRaisesRegex(ValueError, "no feasible"):
            select(rows, 0)
        with self.assertRaisesRegex(ValueError, "fixed rule"):
            admit(rows, 0)
        with patch("risklab.review_policy.review_oracle.audit", return_value={}):
            with self.assertRaisesRegex(ValueError, "disagrees"):
                replay(rows, (3000, 5), 1)

    def test_guard_reserves_fixed_then_breaks_ties_without_labels(self):
        batch = [dict(id=k, local=l, score=s) for k, l, s in
                 [("x", 3000, 100), ("z", 2000, 4000), ("a", 1, 4000), ("b", 0, 1000)]]
        self.assertEqual([r["id"] for r in admit(batch, 2)], ["x", "a"])

    def test_review_uses_ex_ante_information_and_same_slots(self):
        a = dict(id="x", score=4000, clear=True, lottery=.4)
        b = dict(id="z", score=3300, clear=False, lottery=.1)
        self.assertEqual(schedule([a, b], "value", 1), ["x"])
        self.assertEqual(schedule([a, b], "lowest", 1), ["z"])
        self.assertEqual(schedule([a, b], "lottery", 1), ["z"])
        with self.assertRaises(ValueError):
            schedule([a], "value", 2)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            allocate([a, a], 5)
        data = [dict(a, y=1, draw=.8), dict(b, y=0, draw=.5)]
        self.assertEqual(settle(data, 8, False)["cost"], 7)
        self.assertEqual(settle(data, 8, True)["cost"], 13)
        self.assertEqual(settle(data, 8, True)["mean_cost"], 9.3)

    def test_blocked_batches_remain_in_denominator(self):
        result = summarize([dict(blocked="fixed", excess=4, delta_ap=.1)])
        self.assertEqual(result["windows"], 1)
        self.assertEqual(result["feasible"], 0)
        self.assertNotIn("guard_minus_fixed", result)

    def test_contract_rejects_escaping_paths_before_training(self):
        with patch("sys.argv", ["study", "--out", "../escape.json"]):
            with self.assertRaises(ValueError):
                main()


class PublishedReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[1] / "artifacts/rc1/review-study"
        cls.saved = json.loads((cls.root / "result.json").read_text())

    def test_recompute_published_results_and_independent_invariants(self):
        fresh = experiment()
        # The last decimals of the liblinear optimizer can vary across operating systems.
        for r, saved in zip(fresh["runs"], self.saved["runs"]):
            for key, weights in r["frozen"]["weights"].items():
                for a, b in zip(weights, saved["frozen"]["weights"][key]):
                    self.assertAlmostEqual(a, b, places=7)
            for item in (r, saved):
                expected = fingerprint([item["frozen"], item["inputs"]["train"], item["inputs"]["select"]])
                self.assertEqual(item["freeze_sha256"], expected)
            for w in r["windows"].values():
                g = w["joint"]["guard"]
                self.assertLessEqual(g["n"], w["capacity"])
                self.assertEqual(g["cost"], w["joint"]["cost"] + 6*g["additional_misses"] - g["cleared_negatives"])
                for fraction, v in w["budgets"].items():
                    self.assertEqual(v["slots"], g["n"] * int(fraction) // 100)
                    for a in v["results"].values():
                        for scenario in ("normal", "stress"):
                            result = a[scenario]
                            self.assertEqual(result["cost"], g["cost"] - result["rescued"] + 6*result["leaked"])
            self.assertEqual(r["windows"], saved["windows"])
            self.assertEqual(r["selection"], saved["selection"])
            self.assertEqual(r["inputs"], saved["inputs"])
        self.assertEqual(len(fresh["runs"]), 3)
        self.assertEqual(fresh["replication"], self.saved["replication"])
        for result in fresh["replication"].values():
            records = result["records"]
            self.assertEqual(len({r["seed"] for r in records}), 30)
            self.assertEqual(sum("blocked" not in r for r in records), result["summary"]["feasible"])
        first = fresh["runs"][0]
        self.assertEqual(first["recovery"], self.saved["runs"][0]["recovery"])
        batch = first["windows"]["stable"]["budgets"]["25"]
        self.assertEqual(first["recovery"]["items"], batch["slots"])
        self.assertEqual(first["recovery"]["ids_sha256"], batch["results"]["value"]["ids_sha256"])
        self.assertEqual(first["recovery"]["summary"]["verified"]["passed"], 9)

    def test_html_matches_snapshot_and_escapes_script_end(self):
        from risklab.review_report import render
        self.assertEqual(render(self.saved), (self.root / "index.html").read_text())
        bad = dict(self.saved, protocol="</script><script>bad()</script>")
        self.assertNotIn(bad["protocol"], render(bad))
