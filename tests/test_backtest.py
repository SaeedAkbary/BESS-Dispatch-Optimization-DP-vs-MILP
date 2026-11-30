import numpy as np
import pandas as pd
import pytest

from bess import Battery
from bess.backtest import backtest, forecast
from bess.data import validate_prices


@pytest.fixture
def frame():
    # Explicitly synthetic offline fixture; never a historical-data claim.
    return pd.DataFrame(dict(timestamp=pd.date_range("2024-03-27", periods=120, freq="h", tz="UTC"),
                             duration_hours=np.ones(120), price_eur_mwh=np.tile([-10, 20, 80, 5], 30)))


def test_cutoff(frame):
    cutoff = frame.timestamp.iloc[72]
    targets = frame.timestamp.iloc[72:96]
    expected = forecast(frame, targets, cutoff)
    changed = frame.copy()
    changed.loc[changed.index >= 48, "price_eur_mwh"] = 999999
    assert forecast(changed, targets, cutoff) == pytest.approx(expected)


def test_carry_and_prefix_invariance(frame):
    start, stop = "2024-03-30T00:00Z", "2024-04-01T00:00Z"
    metrics, audit = backtest(frame, Battery(), start, stop, "dp", states=21)
    changed = frame.copy()
    changed.loc[changed.timestamp >= pd.Timestamp(start), "price_eur_mwh"] = 8888
    _, second = backtest(changed, Battery(), start, stop, "dp", states=21)
    assert [r["charge_mw"] for r in audit] == pytest.approx([r["charge_mw"] for r in second])
    for left, right in zip(audit, audit[1:]):
        assert left["final_energy_mwh"] == right["initial_energy_mwh"]
    assert metrics["terminal_residual_mwh"] < 1e-8
    assert metrics["decisions"] == 48


@pytest.mark.parametrize("problem", ["duplicate", "gap", "nan", "naive", "overlap"])
def test_invalid_prices(frame, problem):
    bad = frame.copy()
    if problem == "duplicate":
        bad.loc[1, "timestamp"] = bad.timestamp.iloc[0]
    elif problem == "gap":
        bad = bad.drop(index=2)
    elif problem == "nan":
        bad.loc[1, "price_eur_mwh"] = np.nan
    elif problem == "naive":
        bad["timestamp"] = bad.timestamp.dt.tz_localize(None)
    else:
        bad.loc[1, "duration_hours"] = 2
    with pytest.raises(ValueError):
        validate_prices(bad)


def test_dst(frame):
    frame["timestamp"] = frame.timestamp.dt.tz_convert("Europe/Berlin")
    assert len(validate_prices(frame)) == 120
