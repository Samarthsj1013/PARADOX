"""Descriptive quality comparisons; changes alone do not establish corruption."""

from datetime import date

from app.quality.coverage import compare_proportions

STATISTICS = {
    "statistics.missingness": "Missing customer identity proportion",
    "statistics.row_count": "Daily order observation rate",
    "statistics.duplicate_frequency": "Duplicate order-key frequency",
    "statistics.category_composition": "Search-channel order share",
    "statistics.numeric_distribution": "Share of orders with a positive discount",
    "statistics.observation_coverage": "Reporting days with order observations",
}


def compare_orders(connection, columns, start, end):
    """Compare bounded equal-ish periods using documented, descriptive thresholds."""
    start_date, end_date = date.fromisoformat(start), date.fromisoformat(end)
    midpoint = start_date + (end_date - start_date) // 2
    reference_days, comparison_days = (midpoint - start_date).days, (end_date - midpoint).days
    requirements = {
        "statistics.missingness": {"customer_id"},
        "statistics.row_count": set(),
        "statistics.duplicate_frequency": {"order_id"},
        "statistics.category_composition": {"channel"},
        "statistics.numeric_distribution": {"order_discount"},
        "statistics.observation_coverage": set(),
    }
    if "ordered_at" not in columns or not reference_days or not comparison_days:
        return [
            {
                "rule_id": name,
                "status": "unavailable",
                "detail": "Observation window or timestamp unavailable",
            }
            for name in STATISTICS
        ]
    expression = {
        "missing": "count(*) FILTER (WHERE customer_id IS NULL)"
        if "customer_id" in columns
        else "NULL",
        "nonnull_id": "count(order_id)" if "order_id" in columns else "NULL",
        "unique_id": "count(DISTINCT order_id)" if "order_id" in columns else "NULL",
        "category": "count(*) FILTER (WHERE channel='search')" if "channel" in columns else "NULL",
        "numeric": "count(*) FILTER (WHERE try_cast(order_discount AS DOUBLE)>0)"
        if "order_discount" in columns
        else "NULL",
    }
    sql = f"""SELECT CASE WHEN try_cast(ordered_at AS DATE) < ? THEN 0 ELSE 1 END period,
        count(*) n, {expression["missing"]} missing, {expression["nonnull_id"]} nonnull_id,
        {expression["unique_id"]} unique_id, {expression["category"]} category,
        {expression["numeric"]} numeric, count(DISTINCT try_cast(ordered_at AS DATE)) AS observed_days
        FROM stg_orders WHERE try_cast(ordered_at AS DATE) >= ? AND try_cast(ordered_at AS DATE) < ?
        GROUP BY 1 ORDER BY 1"""
    rows = {
        row[0]: row[1:]
        for row in connection.execute(sql, [midpoint, start_date, end_date]).fetchall()
    }
    empty = (0, 0, 0, 0, 0, 0, 0)
    ref, cmp = rows.get(0, empty), rows.get(1, empty)
    rn, rmissing, rnonnull, runique, rcategory, rnumeric, rdays = ref
    cn, cmissing, cnonnull, cunique, ccategory, cnumeric, cdays = cmp
    base = {
        "reference_start": start,
        "comparison_start": midpoint.isoformat(),
        "end_exclusive": end,
        "reference_n": rn,
        "comparison_n": cn,
        "minimum_n": 30,
        "limitation": "Descriptive changes may reflect legitimate business variation; no causal inference.",
    }
    result = []
    for name, fields in requirements.items():
        if fields - columns or min(rn, cn) < 30:
            result.append(
                {
                    "rule_id": name,
                    "status": "unavailable",
                    "detail": {
                        **base,
                        "reason": "Missing fields or fewer than 30 observations in a period",
                    },
                }
            )
            continue
        if name == "statistics.row_count":
            a, b = rn / reference_days, cn / comparison_days
            difference = (b - a) / a if a else None
            detail = {
                **base,
                "reference_rate": a,
                "comparison_rate": b,
                "relative_change": difference,
                "threshold": 0.5,
            }
            status = (
                "unavailable"
                if difference is None
                else "suspicious_change"
                if abs(difference) >= 0.5
                else "pass"
            )
        else:
            args = {
                "statistics.missingness": lambda: (rmissing, rn, cmissing, cn),
                "statistics.duplicate_frequency": lambda: (
                    rnonnull - runique,
                    rn,
                    cnonnull - cunique,
                    cn,
                ),
                "statistics.category_composition": lambda: (rcategory, rn, ccategory, cn),
                "statistics.numeric_distribution": lambda: (rnumeric, rn, cnumeric, cn),
                "statistics.observation_coverage": lambda: (
                    rdays,
                    reference_days,
                    cdays,
                    comparison_days,
                ),
            }[name]()
            detail = {
                **compare_proportions(*args, threshold=0.2, minimum=1),
                **base,
                "reference_denominator": args[1],
                "comparison_denominator": args[3],
            }
            status = detail.pop("status")
        result.append({"rule_id": name, "status": status, "detail": detail})
    return result
