"""Regression tests for the frozen offline incident-matching rules."""

import importlib.util
from datetime import date
from pathlib import Path

path = Path(__file__).resolve().parents[2] / "experiments" / "evaluator" / "phase5_independent.py"
spec = importlib.util.spec_from_file_location("phase5_independent", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def incident(identifier, *evidence):
    return {
        "incident_id": identifier,
        "evidence": [{"date": day, "direction": direction} for day, direction in evidence],
    }


def test_one_to_one_match_counts_duplicate_and_wrong_direction():
    incidents = [
        incident("one", ("2024-03-18", "decrease"), ("2024-03-25", "decrease")),
        incident("two", ("2024-04-01", "decrease")),
        incident("three", ("2024-03-11", "increase")),
    ]
    result = module.score_incidents(incidents, date(2024, 3, 11), date(2024, 4, 15), "decrease")
    assert result == {"tp": 1, "fp": 2, "fn": 0, "delay_days": 7}


def test_exclusive_window_and_missing_evidence_are_not_matches():
    incidents = [incident("one", ("2024-04-15", "decrease"))]
    result = module.score_incidents(incidents, date(2024, 3, 11), date(2024, 4, 15), "decrease")
    assert result == {"tp": 0, "fp": 1, "fn": 1, "delay_days": None}
