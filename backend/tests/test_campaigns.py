from datetime import date

import pandas as pd
import pytest

from app.datasets.campaigns import Campaign, simulate_campaigns


def test_spend_changes_observed_funnel_and_is_reproducible():
    start, end = date(2023, 1, 1), date(2023, 7, 1)
    low = Campaign("search-north", "search", "North", start, end, 100, 1)
    high = Campaign("search-north", "search", "North", start, end, 400, 1)
    a = simulate_campaigns([low], start, end, 42)
    b = simulate_campaigns([high], start, end, 42)
    pd.testing.assert_frame_equal(a, simulate_campaigns([low], start, end, 42))
    assert b.impressions.sum() > a.impressions.sum()
    assert b.paid_sessions.sum() > a.paid_sessions.sum()
    assert b.acquisitions.sum() > a.acquisitions.sum()
    assert (b.organic_sessions == a.organic_sessions).all()
    assert (a.acquisitions <= a.paid_sessions + a.organic_sessions).all()
    assert not a.equals(simulate_campaigns([low], start, end, 43))


def test_campaign_dates_and_independent_streams():
    start, end = date(2023, 1, 1), date(2023, 2, 1)
    a = Campaign("a", "social", "West", date(2023, 1, 10), end, 100, 1)
    b = Campaign("b", "search", "North", start, end, 200, 2)
    one = simulate_campaigns([a], start, end, 7)
    both = simulate_campaigns([b, a], start, end, 7)
    pd.testing.assert_frame_equal(one, both[both.campaign_id == "a"].reset_index(drop=True))
    assert (one.loc[one.day < a.start, ["spend", "impressions", "paid_sessions"]] == 0).all().all()
    assert one.organic_sessions.sum() > 0
    assert simulate_campaigns([], start, end, 7).empty


def test_invalid_campaign_inputs():
    start, end = date(2023, 1, 1), date(2023, 2, 1)
    with pytest.raises(ValueError):
        Campaign("", "search", "North", start, end, 1, 1)
    with pytest.raises(ValueError):
        Campaign("a", "search", "North", end, start, 1, 1)
    with pytest.raises(ValueError):
        Campaign("a", "search", "North", start, end, float("inf"), 1)
    c = Campaign("a", "search", "North", start, end, 1, 1)
    with pytest.raises(ValueError):
        simulate_campaigns([c, c], start, end, 1)
    with pytest.raises(ValueError):
        simulate_campaigns([c], end, start, 1)
    with pytest.raises(ValueError):
        simulate_campaigns([c], start, end, 1, acquisition_probability=2)
