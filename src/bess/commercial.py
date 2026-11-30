"""Scenario-based day-ahead dispatch; not an exchange execution simulator."""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from .data import validate_prices
from .model import Battery, replay
from .optimize import solve_dp, solve_milp


@dataclass(frozen=True)
class Costs:
    fee: float = 1.0
    wear: float = 5.0
    annual_opex: float = 30000.0
    capex: float = 3000000.0

    def __post_init__(self):
        if not all(np.isfinite(v) and v >= 0 for v in vars(self).values()) or self.capex == 0:
            raise ValueError("Invalid scenario costs")


@dataclass(frozen=True)
class Ageing:
    """Illustrative linear capacity fade; coefficients are not cell calibration."""
    calendar_per_year: float = 0.015
    fade_per_efc: float = 0.00004
    minimum_soh: float = 0.70

    def __post_init__(self):
        if not all(np.isfinite(v) for v in vars(self).values()):
            raise ValueError("Nonfinite ageing assumptions")
        if min(self.calendar_per_year, self.fade_per_efc) < 0 or not 0 < self.minimum_soh <= 1:
            raise ValueError("Invalid ageing assumptions")

    def next_soh(self, soh, hours, efc):
        return soh - self.calendar_per_year * hours / (365.25 * 24) - self.fade_per_efc * efc


def risk_metrics(surplus):
    x = np.asarray(surplus, dtype=float)
    if x.ndim != 1 or not len(x) or not np.isfinite(x).all():
        raise ValueError("Finite daily economic surplus values required")
    equity = np.r_[0., np.cumsum(x)]
    losses = -x
    n = max(1, int(np.ceil(.05 * len(x))))
    return dict(total_surplus_eur=float(x.sum()),
                drawdown_eur=float(np.max(np.maximum.accumulate(equity) - equity)),
                loss_days=int((x < 0).sum()),
                var95_eur=float(np.quantile(losses, .95)),
                es95_eur=float(np.sort(losses)[-n:].mean()), tail_days=n)


def day_ahead(frame, start_day, stop_day, battery=Battery(), costs=Costs(),
              policy="median", method="milp", lookback=28, ageing=None):
    """Freeze each local day's schedule at previous noon; assume full clearing."""
    df = validate_prices(frame)
    if not np.allclose(df.duration_hours, 1):
        raise ValueError("Historical hourly products only")
    if policy not in {"median", "last", "oracle", "hold"} or method not in {"dp", "milp"}:
        raise ValueError("Unknown policy or solver")
    if not isinstance(lookback, int) or lookback < 1:
        raise ValueError("Positive integer lookback required")
    start, stop = pd.Timestamp(start_day), pd.Timestamp(stop_day)
    if start >= stop or any(t.tzinfo is not None or t != t.normalize() for t in (start, stop)):
        raise ValueError("Use increasing local calendar dates")
    local = df.timestamp.dt.tz_convert("Europe/Berlin")
    df = df.assign(day=local.dt.tz_localize(None).dt.normalize(), hour=local.dt.hour)
    solver = solve_milp if method == "milp" else solve_dp
    soh = 1.0
    energy = battery.capacity / 2
    rows = []
    for day in pd.date_range(start, stop, inclusive="left"):
        delivery = df.loc[df.day == day]
        left = day.tz_localize("Europe/Berlin").tz_convert("UTC")
        right = (day + pd.Timedelta(days=1)).tz_localize("Europe/Berlin").tz_convert("UTC")
        if len(delivery) != (right-left).total_seconds()/3600 or delivery.timestamp.iloc[0] != left:
            raise ValueError(f"Incomplete delivery day: {day}")
        bid_day = day - pd.Timedelta(days=1)
        cutoff = (bid_day + pd.Timedelta(hours=12)).tz_localize("Europe/Berlin")
        known = df.loc[(df.day < bid_day) & (df.day >= bid_day - pd.Timedelta(days=lookback))]
        actual = delivery.price_eur_mwh.to_numpy(float)
        hours = delivery.duration_hours.to_numpy(float)
        priced = replace(battery, capacity=battery.capacity * soh,
                         throughput_cost=costs.wear + costs.fee)
        target = priced.capacity / 2
        if policy == "hold":
            c = target * (1-(1-battery.hourly_loss)**hours)/(battery.charge_efficiency*hours)
            d = np.zeros(len(hours))
            # Adjust first interval to reconcile carried inventory with the new target.
            delta = target - energy * (1 - battery.hourly_loss) ** hours[0]
            c[0] = max(delta, 0) / (battery.charge_efficiency * hours[0])
            d[0] = max(-delta, 0) * battery.discharge_efficiency / hours[0]
        else:
            if policy == "oracle":
                prediction = actual
            else:
                if known.empty:
                    raise ValueError("Insufficient pre-auction history")
                grouped = known.groupby("hour").price_eur_mwh
                hourly = grouped.median() if policy == "median" else grouped.last()
                prediction = delivery.hour.map(hourly).fillna(known.price_eur_mwh.median()).to_numpy()
            result = solver(prediction, hours, priced, energy, target)
            c, d = result.charge, result.discharge
        metrics = replay(actual, hours, priced, energy, target, c, d)
        throughput = float(np.sum((c+d)*hours))
        fee, wear = throughput*costs.fee, throughput*costs.wear
        fixed = costs.annual_opex*hours.sum()/(365.25*24)
        surplus = metrics["revenue_eur"] - fee - wear - fixed
        # Fade is applied between days; stored MWh are carried, never rescaled.
        efc = metrics["equivalent_full_cycles"] * soh  # reference nameplate capacity
        next_soh = soh if ageing is None else ageing.next_soh(soh, hours.sum(), efc)
        if ageing is not None and (next_soh < ageing.minimum_soh or target > battery.capacity * next_soh):
            raise ValueError("Ageing limit reached; replacement or retirement required")
        rows.append(dict(soh_start=soh, soh_end=next_soh, capacity_mwh=priced.capacity,
                         initial_energy_mwh=energy, final_energy_mwh=target,
                         nameplate_efc=efc, day=day.date().isoformat(), cutoff=cutoff.isoformat(),
                         policy=policy, method=method, hours=len(hours),
                         gross_eur=metrics["revenue_eur"], fee_eur=fee, wear_eur=wear,
                         fixed_opex_eur=fixed, economic_surplus_eur=surplus,
                         charge_mwh=float(np.sum(c*hours)), discharge_mwh=float(np.sum(d*hours)),
                         equivalent_full_cycles=metrics["equivalent_full_cycles"]))
        soh, energy = next_soh, target
    daily = pd.DataFrame(rows)
    summary = risk_metrics(daily.economic_surplus_eur)
    summary.update(days=len(daily), policy=policy, method=method, final_soh=soh,
                   period_surplus_on_capex=summary["total_surplus_eur"]/costs.capex)
    return daily, summary
