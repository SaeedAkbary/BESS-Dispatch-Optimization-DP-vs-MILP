from time import perf_counter

import numpy as np
import pandas as pd

from .data import validate_prices
from .model import replay
from .optimize import solve_dp, solve_milp


def forecast(history, targets, cutoff, kind="seasonal"):
    """Only observations whose interval END is at least 24h old are available."""
    available = history.timestamp + pd.to_timedelta(history.duration_hours, unit="h")
    available = available + pd.Timedelta(hours=24)
    known = history.loc[available <= cutoff]
    if known.empty:
        raise ValueError("Insufficient observed history at cutoff")
    if kind == "persistence":
        return np.full(len(targets), float(known.price_eur_mwh.iloc[-1]))
    if kind != "seasonal":
        raise ValueError("Unknown forecast")
    # Latest available observation of each UTC clock hour; robust to local DST.
    by_hour = known.groupby(known.timestamp.dt.hour).price_eur_mwh.last()
    return np.array([by_hour.get(t.hour, known.price_eur_mwh.iloc[-1]) for t in targets])


def backtest(frame, battery, start, stop, method="milp", forecast_kind="seasonal", states=101):
    """Hourly receding horizon, next UTC midnight terminal target; no state reset."""
    df = validate_prices(frame)
    begin, end = pd.Timestamp(start), pd.Timestamp(stop)
    if begin.tzinfo is None or end.tzinfo is None or begin >= end:
        raise ValueError("Invalid evaluation bounds")
    evaluation = df[(df.timestamp >= begin) & (df.timestamp < end)]
    if evaluation.empty or evaluation.timestamp.iloc[0] != begin:
        raise ValueError("Missing evaluation start")
    if evaluation.timestamp.iloc[-1]+pd.Timedelta(hours=float(evaluation.duration_hours.iloc[-1])) != end:
        raise ValueError("Missing evaluation end")
    if not np.allclose(evaluation.duration_hours, 1):
        raise ValueError("Rolling policy currently requires hourly intervals")
    if begin != begin.normalize() or end != end.normalize():
        raise ValueError("Use full UTC evaluation days")
    if method not in {"milp", "dp", "hold", "foresight"}:
        raise ValueError("Unknown dispatch method")
    initial = battery.capacity/2
    energy = initial
    charge, discharge, energies, audit = [], [], [initial], []
    started = perf_counter()
    for _, row in evaluation.iterrows():
        cutoff = row.timestamp
        boundary = min(cutoff.normalize()+pd.Timedelta(days=1), end)
        future = evaluation[(evaluation.timestamp >= cutoff) & (evaluation.timestamp < boundary)]
        prediction = (future.price_eur_mwh.to_numpy() if method == "foresight" else
                      forecast(df, future.timestamp, cutoff, forecast_kind))
        if method == "hold":
            c = energy*(1-(1-battery.hourly_loss)**row.duration_hours)
            c /= battery.charge_efficiency*row.duration_hours
            d = 0.0
        else:
            solver = solve_dp if method == "dp" else solve_milp
            kwargs = {"states": states} if method == "dp" else {}
            result = solver(prediction, future.duration_hours, battery, energy, initial, **kwargs)
            c, d = float(result.charge[0]), float(result.discharge[0])
        before = energy
        energy = energy*(1-battery.hourly_loss)**row.duration_hours
        energy += (battery.charge_efficiency*c-d/battery.discharge_efficiency)*row.duration_hours
        charge.append(c)
        discharge.append(d)
        energies.append(energy)
        audit.append(dict(timestamp=cutoff.isoformat(), initial_energy_mwh=before,
                          final_energy_mwh=energy, charge_mw=c, discharge_mw=d,
                          forecast_first_eur_mwh=float(prediction[0]),
                          information_cutoff=(cutoff-pd.Timedelta(hours=24)).isoformat(),
                          horizon_end=boundary.isoformat(),
                          solver_status="constant_energy" if method == "hold" else result.status,
                          solver_gap=None if method == "hold" else result.gap,
                          perfect_foresight=method == "foresight"))
        if cutoff+pd.Timedelta(hours=1) == boundary and abs(energy-initial) > 1e-6:
            raise ValueError("Daily terminal target missed")
    metrics = replay(evaluation.price_eur_mwh, evaluation.duration_hours, battery, initial,
                     initial, charge, discharge, energies)
    metrics.update(method=method, forecast=forecast_kind, decisions=len(evaluation),
                   runtime_seconds=perf_counter()-started)
    return metrics, audit
