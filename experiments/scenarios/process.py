"""Offline definitions for process interventions; truth stays in evaluator storage."""

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from app.datasets.config import GenerationConfig
from app.datasets.storage import publish
from app.datasets.synthetic import FunnelConfig

ROOT = Path(__file__).resolve().parents[2]
TRUTH = ROOT / "experiments" / "evaluator" / "ground_truth"


@dataclass(frozen=True)
class Scenario:
    number: int
    mechanism: str
    controls: FunnelConfig
    start_day: int
    end_day: int
    scope: str


def definitions() -> dict[int, Scenario]:
    base = FunnelConfig(calibrate_baseline=False)
    return {
        1: Scenario(
            1,
            "regional demand",
            replace(
                base,
                demand_region="North",
                demand_multiplier=0.2,
                intervention_start_day=10,
                intervention_end_day=40,
            ),
            10,
            40,
            "North",
        ),
        2: Scenario(
            2,
            "stock shortage",
            replace(base, opening_stock=2, replenishment_units=0),
            0,
            731,
            "all regions",
        ),
        3: Scenario(
            3,
            "gateway failure",
            replace(base, disrupted_gateway="card", disrupted_failure_probability=0.9),
            0,
            731,
            "card",
        ),
        4: Scenario(
            4,
            "marketing reduction",
            replace(base, marketing_multiplier=0.1),
            0,
            731,
            "all paid channels",
        ),
        5: Scenario(
            5,
            "repeat-purchase reduction",
            replace(
                base,
                acquisition_probability=0.05,
                repeat_segment="loyal",
                repeat_purchase_multiplier=0.1,
                intervention_start_day=90,
                intervention_end_day=365,
            ),
            90,
            365,
            "loyal returning customers",
        ),
        6: Scenario(
            6,
            "returns increase",
            replace(base, return_disrupted_category="fashion", return_disrupted_probability=0.8),
            0,
            731,
            "fashion",
        ),
        7: Scenario(
            7,
            "seasonal demand amplification",
            replace(base, seasonality_strength=0.75),
            0,
            731,
            "all regions",
        ),
        10: Scenario(
            10,
            "segment mix change",
            replace(base, segment_weights=(0.75, 0.15, 0.10)),
            0,
            731,
            "new customers",
        ),
        14: Scenario(
            14,
            "seasonal common cause",
            replace(
                base,
                paid_effectiveness_multiplier=0,
                marketing_seasonality=0.9,
                seasonality_strength=0.75,
            ),
            0,
            731,
            "seasonal marketing and organic conversion",
        ),
        18: Scenario(
            18,
            "unobserved propensity or checkout attrition",
            replace(
                base,
                demand_region="North",
                demand_multiplier=0.2,
                intervention_start_day=10,
                intervention_end_day=40,
            ),
            10,
            40,
            "North; checkout-stage evidence unavailable",
        ),
        15: Scenario(
            15,
            "regional mix reversal",
            replace(
                base,
                conversion_probability=0.35,
                seasonality_strength=0,
                traffic_shift_day=180,
                regional_traffic_first=(1, 0.1, 0, 0),
                regional_traffic_second=(0.1, 1, 0, 0),
                regional_conversion_factors=(2.0, 0.3, 1, 1),
                conversion_after_shift=1.5,
            ),
            0,
            365,
            "North and South session mix",
        ),
        16: Scenario(
            16,
            "recurring card failures",
            replace(
                base,
                disrupted_gateway="card",
                disrupted_failure_probability=0.95,
                intervention_start_day=5,
                intervention_end_day=15,
                second_start_day=35,
                second_end_day=45,
                second_failure_probability=0.75,
            ),
            5,
            45,
            "card in two windows",
        ),
        8: Scenario(
            8,
            "price increase",
            replace(base, price_multiplier=4, price_category="fashion"),
            0,
            731,
            "fashion",
        ),
        9: Scenario(
            9, "delivery delay", replace(base, delivery_extra_days=10), 0, 731, "all shipments"
        ),
        13: Scenario(
            13,
            "stock shortage and gateway failure",
            replace(
                base,
                opening_stock=2,
                replenishment_units=0,
                disrupted_gateway="card",
                disrupted_failure_probability=0.9,
            ),
            0,
            731,
            "all regions and card",
        ),
    }


def make_variant(config: GenerationConfig, number: int) -> str:
    """Publish one supported scenario and write its truth outside the runtime tree."""
    definition = definitions()[number]
    path, _ = publish(config, definition.controls, include_seed_metadata=False)
    TRUTH.mkdir(parents=True, exist_ok=True)
    truth = asdict(definition)
    truth["generation_seed"] = config.seed
    if number == 18:
        truth["observationally_equivalent_alternative"] = asdict(
            insufficient_evidence_alternative()
        )
    (TRUTH / f"{path.name}.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    return path.name


def insufficient_evidence_alternative() -> FunnelConfig:
    """A distinct latent checkout mechanism with identical observable probability."""
    base = definitions()[18].controls
    return replace(base, demand_multiplier=1.0, checkout_completion_multiplier=0.2)
