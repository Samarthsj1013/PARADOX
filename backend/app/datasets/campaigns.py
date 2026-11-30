"""Seeded campaign funnel used by the synthetic snapshot generator."""

import hashlib
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd
from scipy.stats import binom, poisson


@dataclass(frozen=True)
class Campaign:
    campaign_id: str
    channel: str
    region: str
    start: date
    end: date
    daily_spend: float
    effectiveness: float

    def __post_init__(self):
        if not self.campaign_id or not self.channel or not self.region:
            raise ValueError("campaign identifiers must be nonempty")
        if self.end <= self.start or self.daily_spend < 0 or self.effectiveness < 0:
            raise ValueError("invalid campaign dates, spend or effectiveness")
        if not np.isfinite(self.daily_spend) or not np.isfinite(self.effectiveness):
            raise ValueError("campaign parameters must be finite")


def simulate_campaigns(
    campaigns,
    start,
    end,
    seed,
    *,
    organic_sessions_per_day=20,
    acquisition_probability=0.25,
    spend_factors=None,
):
    """Generate daily stochastic impressions, traffic and acquisitions.

    Paid exposure responds to the square root of spend. Random draws are stable
    for a campaign ID and date across matched-seed intervention runs. Organic
    traffic is reported separately and does not depend on campaign spend.
    """
    if end <= start or organic_sessions_per_day < 0 or not np.isfinite(organic_sessions_per_day):
        raise ValueError("invalid simulation range or organic traffic")
    if not 0 <= acquisition_probability <= 1:
        raise ValueError("invalid acquisition probability")
    if spend_factors is not None and (
        len(spend_factors) != (end - start).days
        or not np.isfinite(spend_factors).all()
        or (np.asarray(spend_factors) < 0).any()
    ):
        raise ValueError("invalid daily spend factors")
    if len({c.campaign_id for c in campaigns}) != len(campaigns):
        raise ValueError("campaign ids must be unique")
    rows = []
    for campaign in sorted(campaigns, key=lambda c: c.campaign_id):
        digest = hashlib.sha256(campaign.campaign_id.encode("utf-8")).digest()
        key = int.from_bytes(digest[:8], "little")
        streams = np.random.SeedSequence([seed, key]).spawn(4)
        rng = [np.random.default_rng(stream) for stream in streams]
        days = [start + timedelta(days=offset) for offset in range((end - start).days)]
        spend = np.array(
            [campaign.daily_spend if campaign.start <= day < campaign.end else 0.0 for day in days]
        )
        if spend_factors is not None:
            spend = np.round(spend * spend_factors, 2)
        response = campaign.effectiveness * np.sqrt(spend)
        exposure = poisson.ppf(rng[0].random(len(days)), response * 20).astype(int)
        paid = binom.ppf(rng[1].random(len(days)), exposure, 0.04).astype(int)
        organic = poisson.ppf(rng[2].random(len(days)), organic_sessions_per_day).astype(int)
        acquired = binom.ppf(
            rng[3].random(len(days)), paid + organic, acquisition_probability
        ).astype(int)
        rows.extend(
            zip(
                days,
                [campaign.campaign_id] * len(days),
                [campaign.channel] * len(days),
                [campaign.region] * len(days),
                spend,
                exposure,
                paid,
                organic,
                acquired,
                strict=True,
            )
        )
    return pd.DataFrame.from_records(
        rows,
        columns=[
            "day",
            "campaign_id",
            "channel",
            "region",
            "spend",
            "impressions",
            "paid_sessions",
            "organic_sessions",
            "acquisitions",
        ],
    )
