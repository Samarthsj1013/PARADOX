"""Chronological, descriptive anomaly detectors with explicit missing observations."""

from dataclasses import asdict, dataclass
from math import isfinite
from statistics import median


@dataclass(frozen=True)
class Detector:
    id: str
    version: str
    minimum_history: int
    threshold: float
    persistence: int
    description: str
    limitations: str


DETECTORS = (
    Detector(
        "rolling_mad",
        "1.0",
        8,
        4.0,
        1,
        "Rolling median and MAD",
        "Zero MAD uses relative deviation; no significance claim.",
    ),
    Detector(
        "seasonal_weekday",
        "1.0",
        4,
        4.0,
        1,
        "Same weekday median and MAD",
        "Daily observations only; requires four earlier matching weekdays.",
    ),
    Detector(
        "sustained_shift",
        "1.0",
        8,
        0.5,
        3,
        "Three consecutive deviations from earlier median",
        "Detects persistent relative shifts; zero baseline is unsupported.",
    ),
    Detector(
        "change_point",
        "1.2",
        8,
        0.5,
        4,
        "Compare a four-observation median to a robust preceding reference",
        "Requires eight preceding reference observations and four consistent recent observations; not a significance test.",
    ),
)


def registry():
    definitions = []
    for item in DETECTORS:
        definition = asdict(item)
        definition.update(
            supported_characteristics="finite numerical observations with comparable units",
            reference_window="28 previous periods by default; API maximum 60, internal maximum 100",
            direction="increase or decrease",
            seasonal_assumption=(
                "same weekday for daily observations only"
                if item.id == "seasonal_weekday"
                else "none"
            ),
            additional_thresholds=(
                "Four consistent recent observations; displacement at least four MAD-based "
                "scales when MAD is nonzero, plus four mean absolute reference deviations."
                if item.id == "change_point"
                else "None beyond the documented threshold and persistence."
            ),
        )
        definitions.append(definition)
    return definitions


def _deviation(value, baseline):
    return (value - baseline) / abs(baseline) if baseline != 0 else None


def _extreme(value, baseline, history, threshold):
    mad = median(abs(item - baseline) for item in history)
    delta = abs(value - baseline)
    if mad:
        return delta / (1.4826 * mad) >= threshold
    # An exactly constant reference is informative, but tiny numerical noise is not.
    return delta > max(abs(baseline) * 0.5, 1e-9)


def detect(observations, *, window=28, grain="day", minimum_reference_support=0):
    """Return alerts using only complete, finite, preceding observations.

    Items carry date, value and optionally status. Null/partial observations are not zero.
    A bounded trailing window is used; missing observations never enter a baseline.
    """
    if (
        not 8 <= window <= 100
        or grain not in {"day", "week", "month"}
        or not 0 <= minimum_reference_support <= 1000
    ):
        raise ValueError("invalid detector configuration")
    if len(observations) > 100:
        raise ValueError("too many observations")
    dates = [item["date"] for item in observations]
    if dates != sorted(dates) or len(set(dates)) != len(dates):
        raise ValueError("observations must be uniquely sorted")
    alerts = []
    valid = lambda item: (
        item.get("status", "complete") == "complete"
        and item.get("value") is not None
        and isfinite(item["value"])
    )
    for index, current in enumerate(observations):
        if not valid(current):
            continue
        prior = [
            item["value"] for item in observations[max(0, index - window) : index] if valid(item)
        ]
        reference_support = [
            item.get("observation_count")
            for item in observations[max(0, index - window) : index]
            if valid(item)
        ]
        if minimum_reference_support and (
            any(count is None or count < 0 for count in reference_support)
            or sum(reference_support) < minimum_reference_support
        ):
            continue
        value = current["value"]
        candidates = []
        if len(prior) >= 8:
            baseline = median(prior)
            if _extreme(value, baseline, prior, 4.0):
                candidates.append(("rolling_mad", baseline, len(prior)))
        if grain == "day":
            seasonal = [
                item["value"]
                for item in observations[:index]
                if valid(item) and item["date"].weekday() == current["date"].weekday()
            ][-window:]
            if len(seasonal) >= 4:
                baseline = median(seasonal)
                if _extreme(value, baseline, seasonal, 4.0):
                    candidates.append(("seasonal_weekday", baseline, len(seasonal)))
        if index >= 10:
            reference = observations[max(0, index - window) : index - 2]
            recent = observations[index - 2 : index + 1]
            history = [item["value"] for item in reference if valid(item)]
            if len(history) >= 8 and all(valid(item) for item in recent):
                baseline = median(history)
                changes = [_deviation(item["value"], baseline) for item in recent]
                if all(change is not None and abs(change) >= 0.5 for change in changes) and (
                    all(change > 0 for change in changes) or all(change < 0 for change in changes)
                ):
                    candidates.append(("sustained_shift", baseline, len(history)))
        if index >= 11:
            before = observations[max(0, index - window) : index - 3]
            after = observations[index - 3 : index + 1]
            reference = [item["value"] for item in before if valid(item)]
            if len(reference) >= 8 and all(valid(item) for item in after):
                baseline = median(reference)
                after_median = median(item["value"] for item in after)
                mean_deviation = sum(abs(item - baseline) for item in reference) / len(reference)
                change = _deviation(after_median, baseline)
                current_change = _deviation(value, baseline)
                if (
                    change is not None
                    and abs(change) >= 0.5
                    and current_change is not None
                    and change * current_change > 0
                    and all((item["value"] - baseline) * change > 0 for item in after)
                    and _extreme(after_median, baseline, reference, 4.0)
                    and abs(after_median - baseline) >= 4 * mean_deviation
                ):
                    candidates.append(("change_point", baseline, len(reference)))
        for detector, baseline, count in candidates:
            relative = _deviation(value, baseline)
            alerts.append(
                {
                    "date": current["date"].isoformat(),
                    "detector": detector,
                    "version": next(item.version for item in DETECTORS if item.id == detector),
                    "observed": value,
                    "baseline": baseline,
                    "absolute_deviation": value - baseline,
                    "relative_deviation": relative,
                    "direction": "increase"
                    if value > baseline
                    else "decrease"
                    if value < baseline
                    else "unchanged",
                    "reference_count": count,
                }
            )
    return alerts
