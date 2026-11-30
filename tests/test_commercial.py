import numpy as np
import pandas as pd
import pytest

from bess.commercial import Ageing, Costs, day_ahead, risk_metrics
from bess.model import Battery


@pytest.fixture
def prices():
    t = pd.date_range("2024-03-20", "2024-04-04", freq="h", tz="UTC", inclusive="left")
    return pd.DataFrame(dict(timestamp=t, duration_hours=1.,
                             price_eur_mwh=np.where(t.hour < 12, -20., 100.)))


def test_risk():
    result = risk_metrics([10, -5, -8, 2])
    assert result["total_surplus_eur"] == -1
    assert result["drawdown_eur"] == 13
    assert result["es95_eur"] == 8
    assert result["loss_days"] == 2


def test_costs_and_dst(prices):
    costs = Costs(fee=2, wear=4, annual_opex=8766, capex=100000)
    daily, summary = day_ahead(prices, "2024-03-30", "2024-04-02", costs=costs)
    assert list(daily.hours) == [24, 23, 24]
    assert daily.fixed_opex_eur.sum() == pytest.approx(71)
    throughput = daily.charge_mwh + daily.discharge_mwh
    np.testing.assert_allclose(daily.fee_eur, 2*throughput)
    np.testing.assert_allclose(daily.wear_eur, 4*throughput)
    np.testing.assert_allclose(daily.economic_surplus_eur,
                               daily.gross_eur - daily.fee_eur - daily.wear_eur - daily.fixed_opex_eur)
    assert summary["period_surplus_on_capex"] == pytest.approx(daily.economic_surplus_eur.sum()/costs.capex)


@pytest.mark.parametrize("method", ["milp", "dp"])
def test_no_delivery_price_leakage(prices, method):
    args = ("2024-03-30", "2024-03-31")
    first, _ = day_ahead(prices, *args, method=method)
    changed = prices.copy()
    changed.loc[changed.timestamp >= pd.Timestamp("2024-03-28T23:00Z"),
                "price_eur_mwh"] = 9999.
    second, _ = day_ahead(changed, *args, method=method)
    for name in ["charge_mwh", "discharge_mwh", "fee_eur", "wear_eur"]:
        assert first[name].iloc[0] == pytest.approx(second[name].iloc[0])
    assert first.gross_eur.iloc[0] != second.gross_eur.iloc[0]


def test_oracle_and_hold(prices):
    battery = Battery()
    args = ("2024-03-30", "2024-04-02")
    normal, _ = day_ahead(prices, *args, battery=battery)
    oracle, _ = day_ahead(prices, *args, battery=battery, policy="oracle")
    hold, _ = day_ahead(prices, *args, battery=battery, policy="hold")
    assert (oracle.economic_surplus_eur >= normal.economic_surplus_eur - 1e-6).all()
    assert (hold.discharge_mwh == 0).all()


def test_reject_incomplete_day(prices):
    with pytest.raises(ValueError, match="Incomplete"):
        day_ahead(prices, "2024-04-05", "2024-04-06")
    with pytest.raises(ValueError):
        Costs(fee=-1)


def test_ageing_carry(prices):
    daily, summary = day_ahead(prices, "2024-03-30", "2024-04-02", ageing=Ageing())
    assert (daily.soh_end < daily.soh_start).all()
    np.testing.assert_allclose(daily.initial_energy_mwh.iloc[1:],
                               daily.final_energy_mwh.iloc[:-1])
    np.testing.assert_allclose(daily.capacity_mwh, 10 * daily.soh_start)
    assert summary["final_soh"] == daily.soh_end.iloc[-1]


def test_ageing_limit(prices):
    with pytest.raises(ValueError, match="Ageing limit"):
        day_ahead(prices, "2024-03-30", "2024-03-31",
                  ageing=Ageing(calendar_per_year=1, minimum_soh=.999))


def test_calendar_only():
    assert Ageing(calendar_per_year=.02, fade_per_efc=0).next_soh(
        1, 365.25 * 24, 100) == pytest.approx(.98)
