import json
import os
import tempfile
import unittest

import agent
from scoring import compute_hypothesis_scores


class TestAutonomyCore(unittest.TestCase):
    def test_extract_json_object_from_fenced_block(self):
        raw = "```json\n{\"hypothesis\": \"AXL drives immune exclusion\"}\n```"
        parsed = agent.extract_json_object(raw)
        self.assertEqual(parsed.get("hypothesis"), "AXL drives immune exclusion")

    def test_extract_json_object_with_noise(self):
        raw = "prefix text {\"confidence\": 0.7, \"sources\": [\"123\"]} suffix"
        parsed = agent.extract_json_object(raw)
        self.assertAlmostEqual(parsed.get("confidence"), 0.7)

    def test_extract_json_object_from_multiple_blocks(self):
        raw = "noise {not-json} middle {\"hypothesis\": \"AXL dependency\", \"confidence\": 0.5} tail"
        parsed = agent.extract_json_object(raw)
        self.assertEqual(parsed.get("hypothesis"), "AXL dependency")

    def test_infer_validation_targets(self):
        g1, g2, ct = agent.infer_validation_targets(
            "EGFR cooperates with TP53 in lung tumors",
            "Assess LUAD cohort"
        )
        self.assertEqual(g1, "EGFR")
        self.assertEqual(g2, "TP53")
        self.assertEqual(ct, "luad")

    def test_append_discovery_event_jsonl(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "ledger.jsonl")
            old = agent.DISCOVERY_LEDGER_PATH
            try:
                agent.DISCOVERY_LEDGER_PATH = path
                agent.append_discovery_event("q", "h0", "h1", 0.8, {"gene1": "AXL"})
                with open(path, "r", encoding="utf-8") as f:
                    line = f.readline().strip()
                obj = json.loads(line)
                self.assertEqual(obj["question"], "q")
                self.assertTrue(obj["validated"])
            finally:
                agent.DISCOVERY_LEDGER_PATH = old

    def test_append_discovery_event_creates_parent_dir(self):
        with tempfile.TemporaryDirectory() as td:
            nested = os.path.join(td, "nested", "ledger.jsonl")
            old = agent.DISCOVERY_LEDGER_PATH
            try:
                agent.DISCOVERY_LEDGER_PATH = nested
                agent.append_discovery_event("q", "h0", "h1", 0.7, {"correlation": 0.0, "p_value": 1.0})
                self.assertTrue(os.path.exists(nested))
            finally:
                agent.DISCOVERY_LEDGER_PATH = old

    def test_scoring_bounds(self):
        scores = compute_hypothesis_scores("short hypothesis", 2.0, True, True)
        self.assertLessEqual(scores["novelty"], 1.0)
        self.assertLessEqual(scores["feasibility"], 1.0)
        self.assertLessEqual(scores["impact"], 1.0)
        self.assertLessEqual(scores["total"], 1.0)


    def test_classify_discovery_status_validated(self):
        status = agent.classify_discovery_status(
            {"correlation": 0.55, "p_value": 0.001},
            confidence=0.9,
            score_total=0.9,
        )
        self.assertEqual(status, "validated")

    def test_classify_discovery_status_rejected(self):
        status = agent.classify_discovery_status(
            {"correlation": 0.05, "p_value": 0.8},
            confidence=0.5,
            score_total=0.4,
        )
        self.assertEqual(status, "rejected")


    def test_append_breakthrough_event_on_validated(self):
        with tempfile.TemporaryDirectory() as td:
            dpath = os.path.join(td, "discovery.jsonl")
            bpath = os.path.join(td, "breakthrough.jsonl")
            old_d = agent.DISCOVERY_LEDGER_PATH
            old_b = agent.BREAKTHROUGH_LEDGER_PATH
            try:
                agent.DISCOVERY_LEDGER_PATH = dpath
                agent.BREAKTHROUGH_LEDGER_PATH = bpath
                agent.append_discovery_event(
                    "q", "h0", "h1", 0.95,
                    {"correlation": 0.6, "p_value": 0.001, "gene1": "AXL", "gene2": "CD8A"},
                    sources=["123"]
                )
                self.assertTrue(os.path.exists(bpath))
                with open(bpath, "r", encoding="utf-8") as f:
                    obj = json.loads(f.readline().strip())
                self.assertEqual(obj.get("status"), "validated")
            finally:
                agent.DISCOVERY_LEDGER_PATH = old_d
                agent.BREAKTHROUGH_LEDGER_PATH = old_b


if __name__ == "__main__":
    unittest.main()
