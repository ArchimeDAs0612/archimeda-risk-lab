"""Hand-counted boundary cases and deliberately wrong candidate choices."""
import hashlib
import unittest

from risklab.review_oracle import audit, validate_optimum


def event(name, score=0, local=0, peers=0, y=0):
    return dict(id=name, score=score, local=local, peers=peers, y=y)


def digest(encoded):
    return hashlib.sha256(encoded.encode()).hexdigest()


class CoverageTests(unittest.TestCase):
    def test_inclusive_boundaries_same_event_intersection_and_stable_ids(self):
        rows = [
            event("双", 5000, 3000, 2, 1),
            event("b", 10000, 2999, 2),
            event("a", 4999, 10000, 3, 1),
            event("c", 10000, 0, 1, 1),
        ]
        expected = {
            "fixed": dict(n=2, positives=2, negatives=0, ids_sha256=digest(r'["a","\u53cc"]')),
            "adjustable": dict(n=2, positives=1, negatives=1, ids_sha256=digest(r'["b","\u53cc"]')),
            "overlap": dict(n=1, positives=1, negatives=0, ids_sha256=digest(r'["\u53cc"]')),
            "union": dict(n=3, positives=2, negatives=1, ids_sha256=digest(r'["a","b","\u53cc"]')),
        }
        self.assertEqual(audit(rows, 5000, 2), expected)
        self.assertEqual(audit(rows[::-1], 5000, 2), expected)

    def test_equal_counts_can_hide_disjoint_memberships(self):
        rows = [event("a", local=3000), event("b", score=1)]
        result = audit(rows, 1, 0)
        self.assertNotEqual(result["fixed"]["ids_sha256"], result["adjustable"]["ids_sha256"])
        self.assertEqual(result["union"]["n"], 2)
        self.assertEqual(result["overlap"]["n"], 0)

    def test_empty_and_extreme_cutoffs(self):
        empty = dict(n=0, positives=0, negatives=0, ids_sha256=digest("[]"))
        self.assertEqual(audit([], 0, 0), dict.fromkeys(("fixed", "adjustable", "overlap", "union"), empty))
        rows = [event("zero"), event("max", score=10000)]
        self.assertEqual(audit(rows, 0, 0)["union"]["n"], 2)
        self.assertEqual(audit(rows, 10000, 0)["union"]["n"], 1)

    def test_malformed_rows_must_not_silently_drop_or_merge_events(self):
        row = event("x")
        cases = [[row, row], [row, event("x", y=1)], [None], [{}], None]
        for field, invalid in {
            "id": ["", " ", 7], "score": [10001, -1, True], "local": [10001, -1, 3.0],
            "peers": [-1, True], "y": [-1, 2, 0.0, False],
        }.items():
            cases.append([{key: value for key, value in row.items() if key != field}])
            cases.extend([{**row, field: value}] for value in invalid)
        for rows in cases:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                audit(rows, 0, 0)


class OptimumTests(unittest.TestCase):
    def test_union_can_reverse_the_adjustable_only_winner(self):
        rows = [event("already", 9000, 3000, 0, 1), event("new", 4000, 0, 4, 1),
                event("false", 4000, 0, 4)]
        high_score, connected = (9000, 0), (4000, 4)
        grid = [high_score, connected]
        # Adjustable-only loss favors high_score (6 vs 7). Union loss is 6 vs 1.
        self.assertTrue(validate_optimum(rows, grid, 3, connected))
        with self.assertRaises(ValueError):
            validate_optimum(rows, grid, 3, high_score)
        # Both rules fire for "already" but consume one slot together.
        self.assertTrue(validate_optimum(rows, grid, 1, high_score))
        with self.assertRaises(ValueError):
            validate_optimum(rows, grid, 2, connected)
        with self.assertRaises(ValueError):
            validate_optimum(rows, grid, 0, high_score)

    def test_exact_cost_and_first_tie_break(self):
        skip, include = (1, 0), (0, 0)
        rows = [event("positive", y=1)] + [event(str(i)) for i in range(6)]
        # Six reviewed negatives cost exactly as much as one miss.
        self.assertTrue(validate_optimum(rows, [include, skip], 7, skip))
        with self.assertRaises(ValueError):
            validate_optimum(rows, [include, skip], 7, include)
        self.assertTrue(validate_optimum(rows[:-1], [include, skip], 6, include))

    def test_cut_then_degree_independent_of_grid_order(self):
        rows = [event("none")]
        grid = [(1, 8), (2, 0), (2, 3)]
        for candidates in (grid, grid[::-1]):
            self.assertTrue(validate_optimum(rows, candidates, 0, (2, 3)))
            for wrong in [(1, 8), (2, 0), (3, 4)]:
                with self.subTest(chosen=wrong), self.assertRaises(ValueError):
                    validate_optimum(rows, candidates, 0, wrong)

    def test_invalid_grid_choice_or_budget(self):
        rows = [event("x")]
        pair = (0, 0)
        for bad in [(-1, 0), (10001, 0), (1.0, 2), (False, 0), (1, -1), (0, False)]:
            with self.subTest(pair=bad):
                with self.assertRaises(ValueError):
                    audit(rows, *bad)
                with self.assertRaises(ValueError):
                    validate_optimum(rows, [pair, bad], 1, pair)
                with self.assertRaises(ValueError):
                    validate_optimum(rows, [pair], 1, bad)
        for grid in [[], None, [pair, pair], [(0,)], [None]]:
            with self.subTest(grid=grid), self.assertRaises(ValueError):
                validate_optimum(rows, grid, 1, pair)
        for capacity in [-1, 1.0, True]:
            with self.subTest(capacity=capacity), self.assertRaises(ValueError):
                validate_optimum(rows, [pair], capacity, pair)
        with self.assertRaises(ValueError):
            validate_optimum([], [pair], 0, pair)
