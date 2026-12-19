"""Inspect committed effects independently of the recovery action labels."""
import copy
import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from risklab.review_recovery import BATCH, Receiver, _payload, _resume, run_trials


def sample():
    return {"policy": {"cut": 2400, "degree": 1},
            "ids": ["x1", "x2", "x3"], "window": "stable"}


class ReviewRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = run_trials(sample())

    def test_commit_precedes_lost_response_and_duplicate_submit_preserves_row(self):
        with TemporaryDirectory() as directory:
            database = Path(directory) / "deliveries.db"
            payload = _payload(sample())
            with self.assertRaises(TimeoutError):
                Receiver(database).send(BATCH, payload, lose_ack=True)
            with closing(sqlite3.connect(database)) as db:
                saved = db.execute("SELECT key, payload, receipt FROM queue").fetchall()
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0][:2], (BATCH, payload))
            self.assertEqual(Receiver(database).send(BATCH, payload), saved[0][2])
            with self.assertRaisesRegex(ValueError, "conflicts"):
                Receiver(database).send(BATCH, _payload(sample(), version=2))
            self.assertEqual(Receiver(database).rows(), saved)

    def test_repair_and_recheck_without_any_send_or_overwrite_on_conflict(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            receiver = Receiver(root / "deliveries.db")
            original = _payload(sample())
            self.assertEqual(_resume("verified", root, receiver, original), "blocked")
            self.assertEqual(receiver.rows(), [])
            receipt = receiver.send(BATCH, original)
            with patch.object(receiver, "send", side_effect=AssertionError("unexpected send")):
                self.assertEqual(_resume("verified", root, receiver, original), "repaired")
                self.assertEqual(_resume("verified", root, receiver, original), "verified")
                (root / "done").write_bytes(b"stale")
                self.assertEqual(_resume("verified", root, receiver, original), "repaired")
                for change in ({"ids": ["x3", "x2", "x1"]}, {"window": "later"},
                               {"policy": {"degree": 2, "cut": 2400}}):
                    target = _payload(dict(sample(), **change))
                    self.assertEqual(_resume("verified", root, receiver, target), "blocked")
            self.assertEqual((root / "done").read_bytes(), receipt)
            self.assertEqual((root / "batch.json").read_bytes(), original)
            self.assertEqual(receiver.rows(), [(BATCH, original, receipt)])

    def test_status_skip_hides_stale_outputs_and_dedup_only_prevents_duplicates(self):
        trials = self.results["trials"]
        for case in ("lost_ack", "lost_local_receipt"):
            self.assertEqual(trials[case]["status_only"]["effects"], 2)
            self.assertEqual(trials[case]["dedupe_only"]["effects"], 1)
            self.assertTrue(trials[case]["dedupe_only"]["matches_request"])
        for method in ("status_only", "dedupe_only"):
            self.assertEqual(trials["damaged_file"][method]["action"], "skipped")
            self.assertFalse(trials["damaged_file"][method]["matches_request"])
        self.assertEqual(self.results["summary"]["status_only"]["passed"], 1)
        self.assertEqual(self.results["summary"]["dedupe_only"]["passed"], 3)

    def test_restoration_and_safe_refusal_are_distinct_outcomes(self):
        expected = {"repeat": "verified", "lost_ack": "repaired",
                    "lost_local_receipt": "repaired", "damaged_file": "repaired",
                    "changed_version": "blocked", "changed_ids": "blocked",
                    "changed_policy": "blocked", "receiver_receipt_mismatch": "blocked",
                    "receiver_payload_mismatch": "blocked"}
        self.assertEqual(set(self.results["trials"]), set(expected))
        for case, action in expected.items():
            row = self.results["trials"][case]["verified"]
            self.assertEqual(row, {"action": action, "effects": 1,
                                   "matches_request": action != "blocked", "passed": True})
        self.assertEqual(self.results["summary"]["verified"],
                         {"passed": 9, "total": 9, "duplicate_cases": 0, "false_successes": 0})

    def test_input_is_immutable_and_output_is_reproducible(self):
        original = sample()
        request = copy.deepcopy(original)
        second = run_trials(request)
        self.assertEqual(json.loads(json.dumps(second)), self.results)
        self.assertEqual(original, request)
        self.assertNotIn('"x1"', json.dumps(second))
        empty = run_trials(dict(request, ids=[]))
        self.assertEqual(empty["items"], 0)
        self.assertNotEqual(empty["input_sha256"], second["input_sha256"])
        self.assertTrue(empty["trials"]["changed_ids"]["verified"]["passed"])

    def test_malformed_inputs_rejected_before_delivery(self):
        with patch.object(Receiver, "send", side_effect=AssertionError("unexpected dispatch")):
            for change in ({"ids": ["x", "x"]}, {"ids": [""]}, {"ids": "abc"},
                           {"window": ""}, {"policy": {"cut": 2}},
                           {"policy": {"cut": 2, "degree": True}}, {"extra": 1}):
                with self.assertRaises(ValueError):
                    run_trials(dict(sample(), **change))
