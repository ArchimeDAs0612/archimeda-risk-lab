"""Independent small-domain enumeration and frozen real-case regression."""
from bisect import bisect_right
import itertools
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.review_delay_audit import (
    GRID, Window, analyze, digest, first_ambiguous, first_switch, minimum_delay,
    pending_at, possible_rivals, reconstruct, winner,
)


def subsets(values):
    for n in range(len(values)+1):
        for ids in itertools.combinations(sorted(values), n):
            yield frozenset(ids)


def direct(options, population, positive):
    """Charge each event directly, sorting complete decision tuples."""
    ranks = []
    for (score, degree), flagged in options.items():
        penalties = [(6 if i in positive else 1)
                     for i in population if (i in flagged) != (i in positive)]
        ranks.append((sum(penalties), len(flagged), -score, -degree, (score, degree)))
    return sorted(ranks)[0][-1]


class ExhaustiveChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ids = frozenset("ABC")
        cls.all_sets = list(subsets(cls.ids))
        cls.pairs = [(800, 0), (800, 1), (1000, 0)]

    def cases(self):
        for sets in itertools.product(self.all_sets, repeat=3):
            options = dict(zip(self.pairs, sets))
            optimal = {truth:direct(options, self.ids, truth) for truth in self.all_sets}
            yield options, optimal

    def test_smallest_delay_and_union_of_flipping_subsets(self):
        count = 0
        for options, optimal in self.cases():
            for positives, expected in optimal.items():
                self.assertEqual(winner(options, positives), expected)
                sets = [s for s in subsets(positives) if optimal[positives-s] != expected]
                bound = minimum_delay(options, positives)
                if not sets:
                    self.assertIsNone(bound)
                else:
                    k = min(map(len, sets))
                    self.assertEqual(bound["k"], k)
                    self.assertEqual(bound["flip_sets"], sum(len(s)==k for s in sets))
                    self.assertIn(set(bound["witness"]), sets)
                count += 1
        self.assertEqual(count, 4096)

    def test_ambiguity_over_all_partial_labels(self):
        count = 0
        for options, optimal in self.cases():
            for observed in self.all_sets:
                for pending in subsets(self.ids-observed):
                    possibilities = {optimal[observed | more] for more in subsets(pending)}
                    self.assertEqual(possible_rivals(options, observed, pending), len(possibilities) > 1)
                    count += 1
        self.assertEqual(count, 13824)

    def test_inclusive_cutoff_simultaneous_expiry_and_nonmonotone_switch(self):
        options = {(800, 0): {"a"}, (1000, 0): {"b"}}
        # With both labels (or neither), higher score cut wins the tie.
        rows = [dict(id="a", matures=12997), dict(id="b", matures=12999)]
        positives = {"a", "b"}
        self.assertEqual(pending_at(rows, 1), set())
        self.assertEqual(pending_at(rows, 2), {"b"})
        self.assertEqual(winner(options, positives), (1000, 0))
        self.assertEqual(winner(options, set()), (1000, 0))
        self.assertEqual(first_switch(rows, options, positives, int)["extra"], 2)
        rows[0]["matures"] = 12999
        self.assertIsNone(first_switch(rows, options, positives, int))
        rows[1]["matures"] = 13001
        self.assertEqual(first_switch(rows, options, positives, int)["extra"], 0)

    def test_inclusive_thresholds_deduplication_and_guard_order(self):
        # 20 decisions give three slots. One is reserved for the incumbent.
        rows = [dict(id=str(i), signal=int(i == 3), marker=0,
                     peers=5 if i <= 3 else 4, y=0) for i in range(20)]
        w = Window(rows, {"local": [-1.84729786, 1, 0], "score": [-0.84729786, 0, 0, 0]})
        self.assertEqual(w.fixed, {"3"})
        self.assertEqual(w.flagged((3000, 5)), {"0", "1", "2", "3"})
        result = w.replay((3000, 5))
        self.assertEqual(result["raw"]["n"], 4)
        self.assertEqual(result["guard"]["n"], 3)
        self.assertEqual(result["guard"]["ids_sha256"], digest(["0", "1", "3"]))
        w.capacity = 0
        with self.assertRaisesRegex(ValueError, "incumbent exceeds capacity"):
            w.replay((3000, 5))

    def test_wrong_path_and_symbolic_link_rejected_before_reading(self):
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            other = root / "another.json"
            other.write_text("not the benchmark", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "bundled review snapshot"):
                analyze(other)
            link = root / "result.json"
            link.symlink_to(other)
            with patch("scripts.review_delay_audit.SNAPSHOT", link):
                with self.assertRaisesRegex(ValueError, "without symbolic links"):
                    analyze(link)

    def test_no_feasible_or_ambiguous_input(self):
        with self.assertRaises(ValueError):
            winner({}, set())
        with self.assertRaises(ValueError):
            possible_rivals({(1, 0):set()}, {"x"}, {"x"})
        self.assertIsNone(first_ambiguous(lambda d: {"possible_change":False}))
        self.assertEqual(first_ambiguous(lambda d: {"possible_change":True})["extra"], 0)


class FrozenCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = Path(__file__).resolve().parents[1]/"artifacts/rc1/review-study/result.json"
        cls.runs = analyze(src)["results"]
        cls.reference = json.loads(src.read_text(encoding="utf-8"))["runs"]

    def test_frozen_replay_and_delay_witness(self):
        self.assertEqual([r["minimum"]["k"] for r in self.runs], [4, 2, 3])
        for r in self.runs:
            self.assertEqual(r["grid"], 95)
            self.assertEqual(r["one_fewer"]["pair"], r["mature"]["pair"])
            self.assertNotEqual(r["delayed"]["pair"], r["mature"]["pair"])
            self.assertTrue(r["delayed"]["possible_change"])
            self.assertFalse(r["common_extra_delay"]["0"]["possible_change"])
            self.assertTrue(all(x["hit_before"] and not x["hit_after"] and x["mature_positive"]
                                for x in r["minimum"]["evidence"]))
        r = self.runs[0]
        self.assertEqual(r["minimum"]["flip_sets"], 15)
        self.assertEqual(r["minimum"]["uniform_sets"], 83369265)
        self.assertEqual(r["delayed"]["pair"], [3200, 3])
        self.assertEqual(r["delayed"]["full_cost"] - r["mature"]["full_cost"], 24)
        self.assertTrue(r["late_windows"]["stable"]["same_guard_ids"])
        self.assertFalse(r["late_windows"]["shift"]["same_guard_ids"])
        guard = r["late_windows"]["shift"]
        self.assertEqual(guard["delayed"]["guard"]["cost"]-guard["mature"]["guard"]["cost"], 8)

    def test_first_loss_of_guarantee_is_not_an_actual_switch(self):
        a = self.runs[0]
        boundary = a["first_ambiguous"]
        self.assertEqual(boundary["extra"], 551)
        self.assertFalse(boundary["previous"]["possible_change"])
        self.assertTrue(boundary["current"]["possible_change"])
        self.assertEqual(boundary["current"]["pair"], a["mature"]["pair"])
        self.assertNotEqual(a["common_extra_delay"]["600"]["pair"], a["mature"]["pair"])

    def test_first_switch_and_certificate_by_all_integer_ticks(self):
        # Independent count identity: discard the common 6 * total positives.
        # Against the mature winner, assign unknowns only to rival-exclusive hits.
        for record, stored, expected in zip(self.runs, self.reference,
                                            [(551, 559), (60, 1092), (216, 329)]):
            rows, _ = reconstruct(record["seed"], 1)
            w = Window(rows, stored["frozen"]["weights"])
            maturity = {r["id"]: r["t"] + 50 for r in rows}
            groups = {p: w.fixed | w.flagged(p) for p in GRID}
            feasible = {p: ids for p, ids in groups.items() if len(ids)*100 <= len(rows)*15}
            self.assertEqual(len(feasible), record["feasible"])
            selected = tuple(record["mature"]["pair"])
            times = {p: sorted(maturity[k] for k in ids & w.positive)
                     for p, ids in feasible.items()}
            extra = {p: sorted(maturity[k] for k in ids - feasible[selected])
                     for p, ids in feasible.items()}
            first_uncertain = first_changed = None
            for lag in range(3001):
                cutoff = 13000 - lag
                ranks = {p: (len(ids) - 7*bisect_right(times[p], cutoff), len(ids), -p[0], -p[1])
                         for p, ids in feasible.items()}
                if first_changed is None and min(ranks, key=ranks.get) != selected:
                    first_changed = lag
                if first_uncertain is None:
                    for p, rank in ranks.items():
                        unknown = len(extra[p]) - bisect_right(extra[p], cutoff)
                        if (rank[0] - 7*unknown, *rank[1:]) < ranks[selected]:
                            first_uncertain = lag
                            break
            self.assertEqual(first_uncertain, expected[0])
            self.assertEqual(first_changed, expected[1])
            self.assertEqual(record["first_ambiguous"]["extra"], first_uncertain)
            switch = record["first_switch"]
            self.assertEqual(switch["extra"], first_changed)
            self.assertEqual(switch["previous"]["pair"], list(selected))
            self.assertNotEqual(switch["current"]["pair"], list(selected))
            self.assertTrue(switch["current"]["possible_change"])

    def test_equal_cost_prefers_lower_volume_and_capacity_never_shrinks(self):
        r = self.runs[2]
        comparison = r["minimum"]["costs_if_missing_zero"][-1]
        self.assertEqual(comparison["original"], comparison["alternative"])
        self.assertLess(r["delayed"]["n"], r["mature"]["n"])
        for r in self.runs:
            self.assertEqual(r["capacity"], r["accounts"]*15//100)
            for trial in r["common_extra_delay"].values():
                self.assertLessEqual(trial["n"], r["capacity"])
