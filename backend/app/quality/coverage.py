"""Interpretable coverage and distribution checks with explicit observation windows."""

from datetime import date, timedelta


def daily_coverage(observed, start, end):
    """Summarize explicitly expected reporting days; absence alone is not corruption."""
    if not isinstance(start, date) or not isinstance(end, date) or end <= start:
        raise ValueError("invalid expected reporting window")
    days = (end - start).days
    if days > 3660:
        raise ValueError("reporting window too long")
    present = {day for day in observed if start <= day < end}
    missing = [
        start + timedelta(days=i) for i in range(days) if start + timedelta(days=i) not in present
    ]
    return {
        "start": start.isoformat(),
        "end_exclusive": end.isoformat(),
        "expected_days": days,
        "observed_days": len(present),
        "missing_days": [d.isoformat() for d in missing],
        "classification": "suspicious_change" if missing else "pass",
        "limitation": "An absent transaction day can reflect no business activity, not missing data.",
    }


def compare_proportions(
    reference_count,
    reference_total,
    comparison_count,
    comparison_total,
    *,
    threshold=0.2,
    minimum=30,
):
    """Flag large absolute proportion shifts; descriptive evidence is not proof of defects."""
    if any(
        value < 0
        for value in (reference_count, reference_total, comparison_count, comparison_total)
    ):
        raise ValueError("counts must be nonnegative")
    if reference_count > reference_total or comparison_count > comparison_total:
        raise ValueError("count exceeds population")
    if not 0 < threshold <= 1 or minimum < 1:
        raise ValueError("invalid statistical threshold")
    result = {
        "reference_n": reference_total,
        "comparison_n": comparison_total,
        "threshold": threshold,
        "minimum_n": minimum,
        "limitation": "Descriptive shift may reflect a genuine business change.",
    }
    if reference_total < minimum or comparison_total < minimum:
        return {**result, "status": "unavailable", "difference": None}
    difference = comparison_count / comparison_total - reference_count / reference_total
    return {
        **result,
        "status": "suspicious_change" if abs(difference) >= threshold else "pass",
        "difference": difference,
    }
