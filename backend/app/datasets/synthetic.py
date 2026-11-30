"""Vectorized, seeded synthetic commerce generator; fictional business only."""

import heapq
from dataclasses import dataclass
from datetime import timedelta

import numpy as np
import pandas as pd

from app.datasets.campaigns import Campaign, simulate_campaigns
from app.datasets.config import GenerationConfig

REGIONS = np.array(["North", "South", "East", "West"])
CHANNELS = np.array(["organic", "search", "social"])
SEGMENTS = np.array(["new", "regular", "loyal"])
CATEGORIES = np.array(["home", "fashion", "electronics", "beauty"])


def ids(namespace: int, count: int) -> np.ndarray:
    return np.array([f"{namespace:08x}-0000-4000-8000-{i:012x}" for i in range(1, count + 1)])


def inventory_ledger(
    pi,
    quantity,
    oi,
    ri,
    day_index,
    final_failure,
    rng,
    products,
    days,
    controls,
    *,
    experience=None,
):
    """Allocate each attempted basket using only current regional stock.

    Stock is tentatively reserved within a basket. Abandoned baskets and failed
    payments release the entire tentative reservation immediately; completed
    orders consume it. Returns are not restocked.
    """
    shape = (days, len(REGIONS), products)
    opening = np.zeros(shape, dtype=np.int32)
    replenishment = np.zeros(shape, dtype=np.int32)
    sold = np.zeros(shape, dtype=np.int32)
    closing = np.zeros(shape, dtype=np.int32)
    requested = np.zeros(shape, dtype=np.int32)
    fulfilled = np.zeros(shape, dtype=np.int32)
    unfulfilled = np.zeros(shape, dtype=np.int32)
    substituted = np.zeros(shape, dtype=np.int32)
    stockouts = np.zeros(shape, dtype=np.int32)
    stock = np.full((len(REGIONS), products), controls.opening_stock, dtype=np.int32)
    attempt_count = len(day_index)
    attempt_requested = np.zeros(attempt_count, dtype=np.int32)
    attempt_fulfilled = np.zeros(attempt_count, dtype=np.int32)
    attempt_substituted = np.zeros(attempt_count, dtype=np.int32)
    attempt_stockout = np.zeros(attempt_count, dtype=bool)
    placed = np.zeros(attempt_count, dtype=bool)
    result_lines = []
    if experience is not None:
        score = np.zeros(experience["customer_count"], dtype=float)
        last_purchase = np.full(experience["customer_count"], -1, dtype=np.int64)
        pending = []
        sequence = 0
    boundaries = np.searchsorted(day_index, np.arange(days + 1))
    line_bounds = np.searchsorted(oi, np.arange(attempt_count + 1))
    for day in range(days):
        opening[day] = stock
        if day and day % controls.replenishment_interval == 0:
            replenishment[day] = np.minimum(
                controls.replenishment_units,
                np.maximum(0, max(controls.opening_stock, controls.replenishment_units) - stock),
            )
            stock += replenishment[day]
        day_placed = 0
        for attempt in range(int(boundaries[day]), int(boundaries[day + 1])):
            if experience is not None:
                now = experience["time"][attempt]
                customer = experience["customer"][attempt]
                while pending and pending[0][0] <= now:
                    _, _, event_customer, impact = heapq.heappop(pending)
                    score[event_customer] = np.clip(score[event_customer] + impact, -3, 3)
                experience["prior_score"][attempt] = score[customer]
                gap = (
                    (now - last_purchase[customer]) / 86400
                    if last_purchase[customer] >= 0
                    else np.nan
                )
                experience["purchase_gap_days"][attempt] = gap
                factor = np.clip(np.exp(controls.experience_strength * score[customer]), 0, 1)
                if controls.experience_strength > 0 and not np.isnan(gap) and gap < 7:
                    factor *= 0.7 + 0.3 * gap / 7
                if (
                    not np.isnan(gap)
                    and controls.intervention_start_day <= day < controls.intervention_end_day
                    and (
                        controls.repeat_segment is None
                        or experience["segment"][customer] == controls.repeat_segment
                    )
                ):
                    factor *= controls.repeat_purchase_multiplier
                if controls.calibrate_baseline:
                    needed = int(experience["quota"][day]) - day_placed
                    remaining = int(boundaries[day + 1]) - attempt
                    if needed <= 0:
                        experience["engaged"][attempt] = False
                        continue
                    probability = min(
                        1.0, needed / remaining * factor * experience["baseline_factor"][attempt]
                    )
                    if remaining > needed and experience["decision_draw"][attempt] >= probability:
                        experience["engaged"][attempt] = False
                        continue
                elif experience["decision_draw"][attempt] >= factor:
                    experience["engaged"][attempt] = False
                    continue
            reg = ri[attempt]
            provisional = stock[reg].copy()
            lines = []
            demands = []
            for line in range(int(line_bounds[attempt]), int(line_bounds[attempt + 1])):
                product = int(pi[line])
                need = int(quantity[line])
                actual = min(need, int(provisional[product]))
                if actual < need:
                    stockouts[day, reg, product] += 1
                    attempt_stockout[attempt] = True
                if actual:
                    provisional[product] -= actual
                    lines.append((product, actual))
                substitute = 0
                missing = need - actual
                if missing and rng.random() < controls.substitution_probability:
                    alternatives = np.flatnonzero(provisional > 0)
                    if len(alternatives):
                        other = int(rng.choice(alternatives))
                        substitute = min(missing, int(provisional[other]))
                        provisional[other] -= substitute
                        lines.append((other, substitute))
                demands.append((product, need, actual + substitute, substitute))
            total = sum(x[1] for x in demands)
            available = sum(x[2] for x in demands)
            accept = available > 0 and (
                available == total or rng.random() < controls.partial_acceptance
            )
            placed[attempt] = accept
            if accept:
                day_placed += 1
            attempt_requested[attempt] = total
            if accept:
                attempt_fulfilled[attempt] = available
                attempt_substituted[attempt] = sum(x[3] for x in demands)
                result_lines.extend((attempt, product, qty) for product, qty in lines)
                if experience is not None:
                    if final_failure[attempt]:
                        score[customer] = max(-3, score[customer] - 0.7)
                        experience["return_flags"].extend([False] * len(lines))
                    else:
                        last_purchase[customer] = now
                        if experience["initial_failed"][attempt]:
                            score[customer] = max(-3, score[customer] - 0.25)
                        score[customer] = min(3, score[customer] + 0.15)
                        transit = experience["transit"][attempt]
                        delivery = now + controls.dispatch_hours * 3600 + transit * 86400
                        sequence += 1
                        heapq.heappush(
                            pending,
                            (
                                delivery,
                                sequence,
                                customer,
                                0.2 if transit <= controls.promised_transit_days else -0.5,
                            ),
                        )
                        for line_idx, (product, _) in enumerate(lines):
                            threshold = min(
                                1.0,
                                experience["product_return_probability"][product]
                                + controls.late_return_increase
                                * (transit > controls.promised_transit_days),
                            )
                            returned = experience["return_draw"][attempt, line_idx] < threshold
                            experience["return_flags"].append(returned)
                            if returned:
                                sequence += 1
                                heapq.heappush(
                                    pending, (delivery + 4 * 86400, sequence, customer, -0.6)
                                )
                if not final_failure[attempt]:
                    stock[reg] = provisional
                    for product, qty in lines:
                        sold[day, reg, product] += qty
            for product, need, got, sub in demands:
                requested[day, reg, product] += need
                fulfilled[day, reg, product] += got if accept else 0
                unfulfilled[day, reg, product] += need - (got if accept else 0)
                substituted[day, reg, product] += sub if accept else 0
        if (
            experience is not None
            and controls.calibrate_baseline
            and day_placed != experience["quota"][day]
        ):
            raise ValueError("insufficient available inventory for calibrated daily order target")
        closing[day] = stock
    return (
        placed,
        result_lines,
        opening,
        replenishment,
        sold,
        closing,
        requested,
        fulfilled,
        unfulfilled,
        substituted,
        stockouts,
        attempt_requested,
        attempt_fulfilled,
        attempt_substituted,
        attempt_stockout,
    )


@dataclass(frozen=True)
class FunnelConfig:
    """Offline simulation controls; these are not included in snapshot manifests."""

    marketing_multiplier: float = 1.0
    paid_effectiveness_multiplier: float = 1.0
    marketing_seasonality: float = 0.0
    calibrate_baseline: bool = True
    conversion_probability: float = 0.22
    acquisition_probability: float = 0.40
    opening_stock: int = 12
    replenishment_units: int = 12
    replenishment_interval: int = 7
    substitution_probability: float = 0.8
    partial_acceptance: float = 0.8
    payment_method_weights: tuple[float, float, float] = (0.50, 0.35, 0.15)
    payment_failure_probability: float = 0.10
    retry_probability: float = 0.70
    retry_failure_probability: float = 0.30
    disrupted_gateway: str | None = None
    disrupted_failure_probability: float = 0.75
    dispatch_hours: int = 12
    promised_transit_days: int = 5
    delivery_extra_days: int = 0
    return_probability: float = 0.035
    return_disrupted_category: str | None = None
    return_disrupted_probability: float = 0.40
    late_return_increase: float = 0.025
    item_discount_probability: float = 0.16
    order_discount_probability: float = 0.15
    discount_rate: float = 0.05
    price_multiplier: float = 1.0
    price_category: str | None = None
    price_sensitivity: float = 0.7
    seasonality_strength: float = 0.20
    category_seasonality: float = 0.20
    demand_region: str | None = None
    demand_multiplier: float = 1.0
    checkout_completion_multiplier: float = 1.0
    intervention_start_day: int = 0
    intervention_end_day: int = 731
    second_start_day: int | None = None
    second_end_day: int | None = None
    second_failure_probability: float = 0.75
    experience_strength: float = 0.25
    repeat_purchase_multiplier: float = 1.0
    repeat_segment: str | None = None
    segment_weights: tuple[float, float, float] = (0.30, 0.50, 0.20)
    regional_traffic_first: tuple[float, float, float, float] = (1, 1, 1, 1)
    regional_traffic_second: tuple[float, float, float, float] = (1, 1, 1, 1)
    traffic_shift_day: int = 731
    regional_conversion_factors: tuple[float, float, float, float] = (1.1, 1, 0.9, 1)
    conversion_after_shift: float = 1.0

    def __post_init__(self):
        if (
            not np.isfinite(self.marketing_multiplier)
            or self.marketing_multiplier < 0
            or not np.isfinite(self.paid_effectiveness_multiplier)
            or self.paid_effectiveness_multiplier < 0
            or not 0 <= self.marketing_seasonality <= 1
        ):
            raise ValueError("invalid marketing multiplier")
        if not 0 < self.conversion_probability <= 1 or not 0 < self.acquisition_probability <= 1:
            raise ValueError("invalid funnel probability")
        if (
            not 0 <= self.opening_stock <= 30000
            or not 0 <= self.replenishment_units <= 30000
            or self.replenishment_interval < 1
        ):
            raise ValueError("invalid inventory controls")
        if not 0 <= self.substitution_probability <= 1 or not 0 <= self.partial_acceptance <= 1:
            raise ValueError("invalid purchasing probability")
        if any(
            not 0 <= value <= 1
            for value in (
                self.payment_failure_probability,
                self.retry_probability,
                self.retry_failure_probability,
                self.disrupted_failure_probability,
                self.second_failure_probability,
                self.return_probability,
                self.return_disrupted_probability,
                self.late_return_increase,
            )
        ):
            raise ValueError("invalid payment or return probability")
        if self.price_category not in {None, *CATEGORIES}:
            raise ValueError("invalid price category")
        if self.return_disrupted_category not in {None, *CATEGORIES}:
            raise ValueError("invalid disrupted product category")
        if self.disrupted_gateway not in {None, "upi", "card", "netbanking"}:
            raise ValueError("invalid disrupted gateway")
        if (
            len(self.payment_method_weights) != 3
            or any(not np.isfinite(w) or w < 0 for w in self.payment_method_weights)
            or not np.isclose(sum(self.payment_method_weights), 1)
        ):
            raise ValueError("invalid payment method weights")
        if (
            self.dispatch_hours < 0
            or self.delivery_extra_days < 0
            or self.promised_transit_days < 0
        ):
            raise ValueError("invalid delivery delay")
        if (
            not np.isfinite(self.price_multiplier)
            or self.price_multiplier <= 0
            or not 0 <= self.price_sensitivity <= 3
            or not 0 <= self.item_discount_probability <= 1
            or not 0 <= self.order_discount_probability <= 1
            or not 0 <= self.discount_rate <= 0.5
            or not 0 <= self.seasonality_strength <= 0.8
            or not 0 <= self.category_seasonality <= 0.8
        ):
            raise ValueError("invalid price or seasonality controls")
        if (
            self.demand_region not in {None, *REGIONS}
            or not 0 <= self.demand_multiplier <= 2
            or not 0 <= self.checkout_completion_multiplier <= 1
            or not 0 <= self.intervention_start_day < self.intervention_end_day <= 731
        ):
            raise ValueError("invalid demand intervention")
        if (
            any(not np.isfinite(w) or w < 0 for w in self.segment_weights)
            or len(self.segment_weights) != 3
            or not np.isclose(sum(self.segment_weights), 1)
        ):
            raise ValueError("invalid segment weights")
        if (
            len(self.regional_traffic_first) != 4
            or len(self.regional_traffic_second) != 4
            or len(self.regional_conversion_factors) != 4
            or any(
                not 0 <= w <= 1 for w in self.regional_traffic_first + self.regional_traffic_second
            )
            or any(not 0 <= w <= 3 for w in self.regional_conversion_factors)
            or not 0 <= self.traffic_shift_day <= 731
            or not 0 <= self.conversion_after_shift <= 3
        ):
            raise ValueError("invalid regional demand parameters")
        if (
            not 0 <= self.experience_strength <= 2
            or not 0 <= self.repeat_purchase_multiplier <= 1
            or self.repeat_segment not in {None, *SEGMENTS}
        ):
            raise ValueError("invalid experience or repeat-purchase controls")
        if (self.second_start_day is None) != (self.second_end_day is None):
            raise ValueError("both second intervention boundaries are required")
        if self.second_start_day is not None and not (
            0 <= self.second_start_day < self.second_end_day <= 731
        ):
            raise ValueError("invalid second intervention window")


def generate_funnel(config: GenerationConfig, controls: FunnelConfig):
    """Generate campaign activity, acquisition sessions, and placement decisions first."""
    days = (config.end - config.start).days
    start = pd.Timestamp(config.start, tz="Asia/Kolkata").tz_convert("UTC")
    # Expected traffic is sized once from the baseline profile, not intervention outcomes.
    target = max(config.orders * 5, config.customers * 8, 100)
    daily_each = target / (days * 2 * 8)
    spend = round((daily_each / 0.8) ** 2 * controls.marketing_multiplier, 2)
    campaigns = [
        Campaign(
            f"{region}-{channel}",
            channel,
            region,
            config.start,
            config.end,
            spend,
            controls.paid_effectiveness_multiplier * (1.0 if channel == "search" else 0.8),
        )
        for region in REGIONS
        for channel in ("search", "social")
    ]
    daily = simulate_campaigns(
        campaigns,
        config.start,
        config.end,
        config.seed,
        organic_sessions_per_day=0,
        acquisition_probability=controls.acquisition_probability,
        spend_factors=1
        + controls.marketing_seasonality * np.sin(2 * np.pi * np.arange(days) / 365),
    )
    streams = np.random.SeedSequence(config.seed).spawn(4)
    traffic_rng, assign_rng, conversion_rng, customer_rng = [
        np.random.default_rng(x) for x in streams
    ]
    organic = []
    for region in REGIONS:
        count = traffic_rng.poisson(target / (days * 2 * len(REGIONS)), days)
        acquired = traffic_rng.binomial(count, controls.acquisition_probability)
        organic.extend(
            (config.start + timedelta(days=d), region, int(count[d]), int(acquired[d]))
            for d in range(days)
        )
    sources = [
        (row.day, row.region, row.channel, int(row.paid_sessions), int(row.acquisitions))
        for row in daily.itertuples()
    ]
    sources.extend(
        (day, region, "organic", count, acquired) for day, region, count, acquired in organic
    )
    chunks = []
    for day, reg, chan, count, acquired in sources:
        if count:
            flags = np.zeros(count, dtype=bool)
            flags[:acquired] = True
            traffic_rng.shuffle(flags)
            chunks.append(
                pd.DataFrame(
                    {
                        "day": day,
                        "region": reg,
                        "channel": chan,
                        "acquire": flags,
                        "second": traffic_rng.integers(0, 86399, count),
                    }
                )
            )
    if not chunks:
        raise ValueError("campaigns generated no sessions")
    sessions = pd.concat(chunks, ignore_index=True)
    sessions["started_at"] = start + pd.to_timedelta(
        (pd.to_datetime(sessions.day) - pd.Timestamp(config.start)).dt.days * 86400
        + sessions.second,
        unit="s",
    )
    sessions = sessions.sort_values("started_at", kind="stable").reset_index(drop=True)
    composition_rng = np.random.default_rng(np.random.SeedSequence(config.seed).spawn(9)[8])
    elapsed_days = (sessions.started_at - start).dt.total_seconds().to_numpy() / 86400
    regional_codes = pd.Categorical(sessions.region, categories=REGIONS).codes
    first = np.asarray(controls.regional_traffic_first)[regional_codes]
    second = np.asarray(controls.regional_traffic_second)[regional_codes]
    retention = np.where(elapsed_days < controls.traffic_shift_day, first, second)
    sessions = sessions.loc[composition_rng.random(len(sessions)) < retention].reset_index(
        drop=True
    )
    candidates = np.flatnonzero(sessions.acquire.to_numpy())
    if controls.calibrate_baseline:
        if len(candidates) < config.customers:
            raise ValueError("insufficient acquisition sessions for baseline calibration")
        candidates = np.sort(assign_rng.choice(candidates, config.customers, replace=False))
    if not len(candidates):
        raise ValueError("no customer acquisition sessions generated")
    c = len(candidates)
    customer_ids = ids(1, c)
    acquired = sessions.iloc[candidates]
    customers = pd.DataFrame(
        {
            "customer_id": customer_ids,
            "created_at": acquired.started_at.to_numpy(),
            "acquisition_channel": acquired.channel.to_numpy(),
            "region": acquired.region.to_numpy(),
            "segment": customer_rng.choice(SEGMENTS, c, p=controls.segment_weights),
            "baseline_propensity": np.clip(customer_rng.lognormal(0, 0.25, c), 0.4, 1.8),
        }
    )
    customers["created_at"] = pd.to_datetime(customers.created_at, utc=True)
    # Acquisition belongs to its own session. Returning sessions can use only
    # previously acquired customers in the same region.
    customer_index = np.full(len(sessions), -1, dtype=int)
    for reg in REGIONS:
        customer_pos = np.flatnonzero(customers.region.to_numpy() == reg)
        session_pos = np.flatnonzero(sessions.region.to_numpy() == reg)
        available = np.searchsorted(candidates[customer_pos], session_pos, side="right")
        usable = available > 0
        chosen = (assign_rng.random(usable.sum()) * available[usable]).astype(int)
        customer_index[session_pos[usable]] = customer_pos[chosen]
    customer_index[candidates] = np.arange(c)
    eligible = np.flatnonzero(customer_index >= 0)
    quotas = None
    if controls.calibrate_baseline:
        if len(eligible) < config.orders:
            raise ValueError("insufficient eligible sessions for baseline calibration")
        elapsed = (sessions.started_at.iloc[eligible] - start).dt.total_seconds().to_numpy() / 86400
        seasonal_weight = 1 + controls.seasonality_strength * np.sin(2 * np.pi * elapsed / 365)
        targets = conversion_rng.choice(
            eligible, config.orders, replace=False, p=seasonal_weight / seasonal_weight.sum()
        )
        target_day = (
            (sessions.started_at.iloc[targets] - start).dt.total_seconds() // 86400
        ).astype(int)
        quotas = np.bincount(target_day, minlength=days)
        chosen = eligible
    else:
        segment = customers.segment.to_numpy()[customer_index[eligible]]
        segment_factor = np.select([segment == "loyal", segment == "new"], [1.3, 0.8], default=1.0)
        region_codes = pd.Categorical(sessions.region.iloc[eligible], categories=REGIONS).codes
        region_factor = np.asarray(controls.regional_conversion_factors)[region_codes]
        elapsed = (sessions.started_at.iloc[eligible] - start).dt.total_seconds().to_numpy() / 86400
        region_factor *= np.where(
            elapsed >= controls.traffic_shift_day, controls.conversion_after_shift, 1
        )
        seasonal = 1 + controls.seasonality_strength * np.sin(2 * np.pi * elapsed / 365)
        sensitivity = controls.price_sensitivity * np.where(segment == "loyal", 0.6, 1.0)
        expected_net = (1 - controls.item_discount_probability * controls.discount_rate) * (
            1 - controls.order_discount_probability * controls.discount_rate
        )
        baseline_net = (1 - 0.16 * 0.05) * (1 - 0.15 * 0.05)
        price_exposure = 1.0 if controls.price_category is None else 0.25
        effective_price = controls.price_multiplier**price_exposure * expected_net / baseline_net
        affected = (elapsed >= controls.intervention_start_day) & (
            elapsed < controls.intervention_end_day
        )
        if controls.demand_region is not None:
            affected &= sessions.region.to_numpy()[eligible] == controls.demand_region
        demand_factor = np.where(
            affected, controls.demand_multiplier * controls.checkout_completion_multiplier, 1.0
        )
        probability = np.clip(
            demand_factor
            * controls.conversion_probability
            * segment_factor
            * customers.baseline_propensity.to_numpy()[customer_index[eligible]]
            * region_factor
            * seasonal
            * effective_price ** (-sensitivity),
            0,
            1,
        )
        chosen = eligible[conversion_rng.random(len(eligible)) < probability]
    if not len(chosen):
        raise ValueError("no order placement decisions generated")
    sessions["session_id"] = ids(7, len(sessions))
    session_customer = np.full(len(sessions), None, dtype=object)
    session_customer[eligible] = customer_ids[customer_index[eligible]]
    sessions["customer_id"] = session_customer
    session_order = np.full(len(sessions), None, dtype=object)
    sessions["converted_order_id"] = session_order
    marketing = daily[["day", "region", "channel", "spend", "impressions"]].copy()
    organic_marketing = pd.DataFrame(
        [
            (config.start + timedelta(days=d), region, "organic", 0.0, 0)
            for d in range(days)
            for region in REGIONS
        ],
        columns=marketing.columns,
    )
    marketing = pd.concat([marketing, organic_marketing], ignore_index=True)
    return (
        customers,
        sessions[
            ["session_id", "customer_id", "started_at", "region", "channel", "converted_order_id"]
        ],
        marketing,
        chosen,
        customer_index[chosen],
        quotas,
    )


def generate(
    config: GenerationConfig, controls: FunnelConfig | None = None
) -> dict[str, pd.DataFrame]:
    controls = controls or FunnelConfig(
        opening_stock=config.baseline_stock, replenishment_units=config.baseline_stock
    )
    customers, sessions, marketing, selected, ci, quotas = generate_funnel(config, controls)
    rng = np.random.default_rng(np.random.SeedSequence(config.seed).spawn(5)[4])
    n, p = len(selected), config.products
    days = (config.end - config.start).days
    start = pd.Timestamp(config.start, tz="Asia/Kolkata").tz_convert("UTC")
    base = start - pd.Timedelta(days=365)
    customer_id, product_id, order_id = customers.customer_id.to_numpy(), ids(2, p), ids(3, n)
    region = customers.region.to_numpy()
    selected_sessions = sessions.iloc[selected]
    ordered = pd.DatetimeIndex(selected_sessions.started_at + pd.Timedelta(seconds=1))
    day_index = ((ordered - start).total_seconds() // 86400).astype(int).to_numpy()
    base_prices = np.round(rng.lognormal(6.7, 0.55, p).clip(99, 10000), 2)
    product_categories = rng.choice(CATEGORIES, p)
    price_change = np.where(
        (product_categories == controls.price_category)
        if controls.price_category is not None
        else np.ones(p, dtype=bool),
        controls.price_multiplier,
        1.0,
    )
    prices = np.round(base_prices * price_change, 2)
    products = pd.DataFrame(
        {
            "product_id": product_id,
            "category": product_categories,
            "list_price": prices,
            "unit_cost": np.round(base_prices * rng.uniform(0.35, 0.75, p), 2),
            "created_at": base,
        }
    )
    basket_sizes = rng.choice([1, 2, 3, 4], n, p=[0.58, 0.27, 0.11, 0.04])
    attempt_oi = np.repeat(np.arange(n), basket_sizes)
    pi = np.empty(len(attempt_oi), dtype=int)
    category_code = pd.Categorical(products.category, categories=CATEGORIES).codes
    months = selected_sessions.started_at.dt.tz_convert("Asia/Kolkata").dt.month.to_numpy()
    for month in range(1, 13):
        mask = months[attempt_oi] == month
        weights = (1 / np.sqrt(prices)) * (
            1
            + controls.category_seasonality
            * np.sin(2 * np.pi * (month - 1) / 12 + category_code * np.pi / 2)
        )
        pi[mask] = rng.choice(p, int(mask.sum()), p=weights / weights.sum())
    ri = pd.Categorical(region[ci], categories=REGIONS).codes.astype(np.int64)
    quantity = rng.integers(1, 4, len(attempt_oi))
    payment_rng = np.random.default_rng(np.random.SeedSequence(config.seed).spawn(7)[6])
    gateways = payment_rng.choice(
        ["upi", "card", "netbanking"], n, p=controls.payment_method_weights
    )
    disruption_window = (day_index >= controls.intervention_start_day) & (
        day_index < controls.intervention_end_day
    )
    failure_rate = np.where(
        (gateways == controls.disrupted_gateway) & disruption_window,
        controls.disrupted_failure_probability,
        controls.payment_failure_probability,
    )
    if controls.second_start_day is not None:
        second_window = (day_index >= controls.second_start_day) & (
            day_index < controls.second_end_day
        )
        failure_rate = np.where(
            (gateways == controls.disrupted_gateway) & second_window,
            controls.second_failure_probability,
            failure_rate,
        )
    initial_failed = payment_rng.random(n) < failure_rate
    retried_attempt = initial_failed & (payment_rng.random(n) < controls.retry_probability)
    retry_failed = payment_rng.random(n) < controls.retry_failure_probability
    failed_attempt = initial_failed & (~retried_attempt | retry_failed)
    logistics_rng = np.random.default_rng(np.random.SeedSequence(config.seed).spawn(8)[7])
    transit_attempt = logistics_rng.integers(1, 10, n) + controls.delivery_extra_days
    feedback_rng = np.random.default_rng(np.random.SeedSequence(config.seed).spawn(10)[9])
    product_return_probability = np.clip(
        controls.return_probability * np.where(products.category.to_numpy() == "fashion", 1.5, 1),
        0,
        1,
    )
    if controls.return_disrupted_category is not None:
        product_return_probability = np.where(
            products.category.to_numpy() == controls.return_disrupted_category,
            controls.return_disrupted_probability,
            product_return_probability,
        )
    experience = {
        "customer_count": len(customers),
        "customer": ci,
        "baseline_factor": np.clip(
            customers.baseline_propensity.to_numpy()[ci]
            * np.select(
                [
                    customers.segment.to_numpy()[ci] == "loyal",
                    customers.segment.to_numpy()[ci] == "new",
                ],
                [1.3, 0.8],
                default=1.0,
            )
            * np.asarray(controls.regional_conversion_factors)[ri]
            / 2.6,
            0,
            1,
        ),
        "segment": customers.segment.to_numpy(),
        "time": ordered.asi8 // 10**9,
        "transit": transit_attempt,
        "initial_failed": initial_failed,
        "product_return_probability": product_return_probability,
        "return_draw": feedback_rng.random((n, 8)),
        "decision_draw": feedback_rng.random(n),
        "prior_score": np.zeros(n),
        "purchase_gap_days": np.full(n, np.nan),
        "engaged": np.ones(n, dtype=bool),
        "return_flags": [],
        "quota": quotas,
    }
    inventory_rng = np.random.default_rng(np.random.SeedSequence(config.seed).spawn(6)[5])
    (
        placed,
        lines,
        opening,
        replenishment,
        sold,
        closing,
        requested,
        fulfilled,
        unfulfilled,
        substituted,
        stockouts,
        attempt_requested,
        attempt_fulfilled,
        attempt_substituted,
        attempt_stockout,
    ) = inventory_ledger(
        pi,
        quantity,
        attempt_oi,
        ri,
        day_index,
        failed_attempt,
        inventory_rng,
        p,
        days,
        controls,
        experience=experience,
    )
    if not placed.any():
        raise ValueError("inventory prevented all order placements")
    sessions["purchase_attempt"] = False
    sessions["requested_units"] = 0
    sessions["fulfilled_units"] = 0
    sessions["substituted_units"] = 0
    sessions["unfulfilled_units"] = 0
    sessions["stockout_observed"] = False
    sessions["inventory_abandoned"] = False
    sessions["prior_experience"] = 0.0
    sessions["days_since_last_purchase"] = np.nan
    sessions.loc[selected, "prior_experience"] = experience["prior_score"]
    sessions.loc[selected, "days_since_last_purchase"] = experience["purchase_gap_days"]
    sessions.loc[selected, "purchase_attempt"] = experience["engaged"]
    sessions.loc[selected, "requested_units"] = attempt_requested
    sessions.loc[selected, "fulfilled_units"] = attempt_fulfilled
    sessions.loc[selected, "substituted_units"] = attempt_substituted
    sessions.loc[selected, "unfulfilled_units"] = attempt_requested - attempt_fulfilled
    sessions.loc[selected, "stockout_observed"] = attempt_stockout
    sessions.loc[selected, "inventory_abandoned"] = experience["engaged"] & ~placed
    sessions["converted_order_id"] = None
    selected, ci = selected[placed], ci[placed]
    selected_sessions = sessions.iloc[selected]
    ordered = ordered[placed]
    transit_selected = transit_attempt[placed]
    final_failure, retry = failed_attempt[placed], retried_attempt[placed]
    initial_failed, gateways = initial_failed[placed], gateways[placed]
    n = len(selected)
    order_id = ids(3, n)
    sessions.loc[selected, "converted_order_id"] = order_id
    attempt_to_order = np.cumsum(placed) - 1
    oi = np.array([attempt_to_order[a] for a, _, _ in lines], dtype=int)
    pi = np.array([product for _, product, _ in lines], dtype=int)
    quantity = np.array([qty for _, _, qty in lines], dtype=int)
    counts = np.bincount(oi, minlength=n)
    line_no = np.arange(len(oi)) - np.repeat(np.cumsum(counts) - counts, counts) + 1
    basket_sizes = counts
    orders = pd.DataFrame(
        {
            "order_id": order_id,
            "customer_id": customer_id[ci],
            "ordered_at": ordered,
            "status": np.where(final_failure, "cancelled", "completed"),
            "region": region[ci],
            "channel": selected_sessions.channel.to_numpy(),
        }
    )
    unit_paise = np.rint(prices[pi] * 100).astype(np.int64)
    line_gross = quantity * unit_paise
    discount_bps = round(controls.discount_rate * 10000)
    item_discount = np.where(
        rng.random(len(oi)) < controls.item_discount_probability,
        line_gross * discount_bps // 10000,
        0,
    )
    eligible = line_gross - item_discount
    order_subtotals = np.bincount(oi, weights=eligible, minlength=n).astype(np.int64)
    order_discount = np.where(
        rng.random(n) < controls.order_discount_probability,
        order_subtotals * discount_bps // 10000,
        0,
    )
    product = order_discount[oi] * eligible
    allocated = product // order_subtotals[oi]
    remainder = product % order_subtotals[oi]
    remaining_paise = order_discount - np.bincount(oi, weights=allocated, minlength=n).astype(
        np.int64
    )
    # Largest remainder, with line number as deterministic tie-breaker.
    ranking = np.lexsort((line_no, -remainder, oi))
    rank = np.empty(len(oi), dtype=np.int64)
    rank[ranking] = np.arange(len(oi)) - np.repeat(
        np.cumsum(basket_sizes) - basket_sizes, basket_sizes
    )
    allocated += rank < remaining_paise[oi]
    discount = item_discount + allocated
    orders["order_discount"] = order_discount / 100
    order_items = pd.DataFrame(
        {
            "order_id": order_id[oi],
            "line_no": line_no,
            "product_id": product_id[pi],
            "quantity": quantity,
            "unit_price": prices[pi],
            "unit_cost": products.unit_cost.to_numpy()[pi],
            "item_discount": item_discount / 100,
            "allocated_order_discount": allocated / 100,
            "discount": discount / 100,
        }
    )
    amount = np.bincount(oi, weights=line_gross - discount, minlength=n).astype(np.int64) / 100
    payments = pd.DataFrame(
        {
            "payment_id": ids(4, n + int(retry.sum())),
            "order_id": np.concatenate([order_id, order_id[retry]]),
            "attempted_at": pd.concat(
                [pd.Series(ordered), pd.Series(ordered[retry])],
                ignore_index=True,
            ),
            "gateway": np.concatenate([gateways, gateways[retry]]),
            "status": np.concatenate(
                [
                    np.where(initial_failed, "failed", "success"),
                    np.where(final_failure[retry], "failed", "success"),
                ]
            ),
            "amount": np.concatenate([amount, amount[retry]]),
        }
    )
    # Cancelled orders have no shipment and do not convert to completed orders.
    complete = ~final_failure
    shipment_count = int(complete.sum())
    transit = transit_selected[complete]
    shipped = ordered[complete] + pd.Timedelta(hours=controls.dispatch_hours)
    logistics = pd.DataFrame(
        {
            "shipment_id": ids(5, shipment_count),
            "order_id": order_id[complete],
            "shipped_at": shipped,
            "promised_at": shipped + pd.Timedelta(days=controls.promised_transit_days),
            "delivered_at": shipped + pd.to_timedelta(transit, unit="D"),
            "provider": rng.choice(["Carrier A", "Carrier B", "Carrier C"], shipment_count),
            "warehouse": np.array([f"WH-{r}" for r in region[ci[complete]]]),
        }
    )
    # Return outcomes were sampled when each eligible delivery was scheduled.
    return_mask = np.asarray(experience["return_flags"], dtype=bool)
    return_rows = np.flatnonzero(return_mask)
    ret_orders = order_id[oi[return_rows]]
    return_quantity = np.array([rng.integers(1, int(value) + 1) for value in quantity[return_rows]])
    refund = (
        (line_gross[return_rows] - discount[return_rows]) * return_quantity // quantity[return_rows]
    ) / 100
    delivery_times = (
        logistics.set_index("order_id").delivered_at.reindex(ret_orders).reset_index(drop=True)
    )
    returns = pd.DataFrame(
        {
            "return_id": ids(6, len(return_rows)),
            "order_id": ret_orders,
            "line_no": line_no[return_rows],
            "returned_at": delivery_times + pd.Timedelta(days=4),
            "quantity": return_quantity,
            "refund_amount": refund,
        }
    )
    # Dictionary-backed dimensions avoid materializing millions of repeated UUID strings.
    positions = np.arange(days * len(REGIONS) * p, dtype=np.int32)
    product_codes = positions % p
    region_codes = (positions // p) % len(REGIONS)
    day_codes = positions // (p * len(REGIONS))
    inventory = pd.DataFrame(
        {
            "product_id": pd.Categorical.from_codes(product_codes, categories=product_id),
            "region": pd.Categorical.from_codes(region_codes, categories=REGIONS),
            "day": np.datetime64(config.start) + day_codes.astype("timedelta64[D]"),
            "opening_units": opening.ravel(),
            "replenished_units": replenishment.ravel(),
            "sold_units": sold.ravel(),
            "closing_units": closing.ravel(),
            "substituted_demand_units": substituted.ravel(),
            "requested_units": requested.ravel(),
            "fulfilled_demand_units": fulfilled.ravel(),
            "unfulfilled_demand_units": unfulfilled.ravel(),
            "stockout_observations": stockouts.ravel(),
            "available_units": (opening + replenishment).ravel(),
        }
    )
    tables = {
        "customers": customers,
        "products": products,
        "orders": orders,
        "order_items": order_items,
        "payments": payments,
        "inventory": inventory,
        "marketing": marketing,
        "website_activity": sessions,
        "logistics": logistics,
        "returns": returns,
    }
    for name, field in {
        "customers": "created_at",
        "products": "created_at",
        "orders": "ordered_at",
        "payments": "attempted_at",
        "website_activity": "started_at",
        "logistics": "delivered_at",
        "returns": "returned_at",
    }.items():
        tables[name]["available_at"] = tables[name][field]
    # Session outcomes are known at the simulated purchase-decision time.
    tables["website_activity"]["available_at"] += pd.Timedelta(seconds=1)
    tables["order_items"]["available_at"] = ordered[oi]
    for name in ("inventory", "marketing"):
        tables[name]["available_at"] = pd.to_datetime(tables[name].day, utc=True) + pd.Timedelta(
            hours=18, minutes=30
        )
    return tables
