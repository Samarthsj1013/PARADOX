"""Run the separately frozen higher-support cohort with unchanged scoring."""

import argparse

import phase5_independent as evaluation

evaluation.PROTOCOL = evaluation.HERE / "phase5_independent_supported_protocol.md"
evaluation.STATE = evaluation.HERE / "ground_truth" / "phase5_supported_state.json"
evaluation.RESULTS = evaluation.HERE / "ground_truth" / "phase5_supported_results.json"
evaluation.SEEDS = (82011, 82012, 82013)
evaluation.ORDERS = 8000
evaluation.CUSTOMERS = 2000
evaluation.REGIONAL_MULTIPLIER = 0.60

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "evaluate"))
    args = parser.parse_args()
    {"prepare": evaluation.prepare, "evaluate": evaluation.evaluate}[args.action]()
