"""Conservative metric-specific quality decisions from observed findings."""

from app.warehouse.metrics import FIELDS, METRICS

UCI_METRICS = {
    "gross_sales",
    "net_revenue",
    "order_volume",
    "average_order_value",
    "customer_retention_rate",
    "customer_churn_rate",
}
UCI_IDENTITY = {"customer_retention_rate", "customer_churn_rate"}


def metric_gate(report, metric_id, dataset_type):
    """Return a decision without changing the underlying metric or source observations.

    The current checks have snapshot-wide scope; no segment or time specificity is implied.
    """
    if metric_id not in METRICS:
        raise ValueError("unknown metric")
    synthetic_fields = {relation: list(fields) for relation, fields in FIELDS[metric_id].items()}
    if metric_id == "payment_success_rate":
        synthetic_fields["payments"] = list(
            dict.fromkeys(synthetic_fields["payments"] + ["order_id"])
        )
    if metric_id == "stockout_rate":
        synthetic_fields["inventory"] = list(
            dict.fromkeys(synthetic_fields["inventory"] + ["product_id", "region"])
        )
    definition = METRICS[metric_id].describe()
    scope = {
        "dataset_type": dataset_type,
        "metric_version": definition["version"],
        "required_fields": synthetic_fields
        if dataset_type == "synthetic"
        else definition.get("uci_required_fields"),
        "supported_dimensions": (
            definition["supported_dimensions"]
            if dataset_type == "synthetic"
            else ["country", "product"]
            if metric_id in {"gross_sales", "net_revenue", "order_volume"}
            else []
        ),
        "observation_window": report.get("observation_window"),
        "scope_limitation": "Snapshot-wide; segment and time-window attribution are not established.",
    }
    provenance = {
        "dataset_id": report["dataset_id"],
        "rule_set_version": report["rule_set_version"],
        "evaluated_at": report["evaluated_at"],
    }
    if dataset_type != "synthetic" and metric_id not in UCI_METRICS:
        return {
            "metric_id": metric_id,
            "status": "UNAVAILABLE",
            "findings": [],
            "reason": "Metric is not supported by this source.",
            "limitations": report["limitations"],
            "scope": scope,
            **provenance,
        }
    if metric_id == "marketing_roi":
        return {
            "metric_id": metric_id,
            "status": "UNAVAILABLE",
            "findings": [],
            "reason": "Incremental profit evidence is unavailable.",
            "limitations": report["limitations"],
            "scope": scope,
            **provenance,
        }
    relevant = set(synthetic_fields)
    if dataset_type != "synthetic":
        relevant = {"transactions"}
    findings = []
    for check in report["checks"]:
        detail = check.get("detail")
        parent = detail.get("parent") if isinstance(detail, dict) else None
        parent_relevant = check["rule_id"] == "foreign_key.parent" and parent in relevant
        if check["status"] == "pass" or (check["relation"] not in relevant and not parent_relevant):
            continue
        if check["rule_id"] == "freshness.events" and not report.get("parameters", {}).get(
            "reference_date"
        ):
            continue
        if (
            dataset_type == "synthetic"
            and not parent_relevant
            and check["rule_id"]
            in {
                "schema.required",
                "schema.types",
                "foreign_key.parent",
            }
        ):
            detail = check.get("detail")
            if isinstance(detail, dict):
                fields = detail.get("missing_fields") or detail.get("invalid_fields")
                if check["rule_id"] == "foreign_key.parent" and detail.get("field"):
                    fields = [detail["field"]]
                required = synthetic_fields.get(check["relation"], [])
                if isinstance(fields, list) and fields and not set(fields).intersection(required):
                    continue
        if dataset_type != "synthetic":
            dependencies = check.get("potentially_affected_metrics")
            if dependencies is not None and metric_id not in dependencies:
                continue
            if check["rule_id"] == "uci.customer_id" and metric_id not in UCI_IDENTITY:
                continue
            detail = check.get("detail")
            if isinstance(detail, dict):
                fields = detail.get("missing_fields") or detail.get("invalid_fields")
                required = METRICS[metric_id].describe().get("uci_required_fields") or []
                if isinstance(fields, list) and fields and not set(fields).intersection(required):
                    continue
        findings.append(check)
    if dataset_type == "synthetic":
        required_checks = {
            (rule, relation)
            for relation in relevant
            for rule in ("schema.required", "key.unique", "schema.types")
        }
    else:
        required_checks = {
            (rule, "transactions") for rule in ("uci.required", "uci.types", "uci.finite")
        }
        if metric_id in UCI_IDENTITY:
            required_checks.add(("uci.customer_id", "transactions"))
    evaluated_checks = {
        (check["rule_id"], check["relation"])
        for check in report["checks"]
        if check["status"] != "unavailable"
    }
    evidence_complete = required_checks <= evaluated_checks
    confirmed = [x for x in findings if x["classification"] == "confirmed_defect"]
    unavailable = [
        x
        for x in findings
        if x["classification"] == "unavailable"
        and not x["rule_id"].startswith("statistics.")
        and x["rule_id"] != "freshness.events"
    ]
    if confirmed:
        status, reason = "BLOCKED", "Relevant confirmed integrity defects were observed."
    elif unavailable:
        status, reason = "UNAVAILABLE", "A relevant quality check could not be evaluated."
    elif findings:
        status, reason = (
            "WARNING",
            "Relevant source limitations or suspicious observations require qualification.",
        )
    elif report.get("coverage_complete") is True or evidence_complete:
        status, reason = (
            "PASS",
            "No relevant defects detected in the evaluated snapshot scope; checks are not exhaustive.",
        )
    else:
        status, reason = (
            "WARNING",
            "No relevant defect was observed in the currently implemented checks; coverage is incomplete.",
        )
    return {
        "metric_id": metric_id,
        "status": status,
        "findings": findings,
        "reason": reason,
        "limitations": report["limitations"],
        "scope": scope,
        "dataset_id": report["dataset_id"],
        "rule_set_version": report["rule_set_version"],
        "evaluated_at": report["evaluated_at"],
    }
