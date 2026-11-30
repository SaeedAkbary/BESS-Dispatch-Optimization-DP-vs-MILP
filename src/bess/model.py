from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Battery:
    capacity: float = 10.0
    power: float = 5.0
    charge_efficiency: float = 0.95
    discharge_efficiency: float = 0.95
    hourly_loss: float = 0.001
    throughput_cost: float = 0.10

    def __post_init__(self):
        if not all(np.isfinite(v) for v in vars(self).values()):
            raise ValueError("Battery parameters must be finite")
        if self.capacity <= 0 or self.power <= 0 or self.throughput_cost < 0:
            raise ValueError("Invalid capacity, power or cost")
        if not (0 < self.charge_efficiency <= 1 and 0 < self.discharge_efficiency <= 1):
            raise ValueError("Efficiencies must be in (0, 1]")
        if not 0 <= self.hourly_loss < 1:
            raise ValueError("Hourly loss must be in [0, 1)")


@dataclass
class Result:
    charge: np.ndarray
    discharge: np.ndarray
    energy: np.ndarray
    objective: float
    status: str
    gap: float | None
    setup_seconds: float
    solve_seconds: float
    total_seconds: float


def inputs(prices, hours, battery, initial, terminal):
    p, dt = np.asarray(prices, float), np.asarray(hours, float)
    if p.ndim != 1 or not len(p) or p.shape != dt.shape:
        raise ValueError("Prices and durations must be nonempty one-dimensional arrays")
    if not np.all(np.isfinite(p)) or not np.all(np.isfinite(dt)) or np.any(dt <= 0):
        raise ValueError("Finite prices and positive durations required")
    if not all(np.isfinite(x) and -1e-9 <= x <= battery.capacity+1e-9 for x in (initial, terminal)):
        raise ValueError("Endpoint outside energy bounds")
    return p, dt


def replay(prices, hours, battery, initial, terminal, charge, discharge, reported_energy=None):
    """Independent scalar physical reconstruction; raises on invalid dispatch."""
    p, dt = inputs(prices, hours, battery, initial, terminal)
    c, d = np.asarray(charge, float), np.asarray(discharge, float)
    if c.shape != p.shape or d.shape != p.shape or not np.all(np.isfinite([c, d])):
        raise ValueError("Invalid dispatch shape or values")
    energy = [float(initial)]
    for t in range(len(p)):
        energy.append(energy[-1] * (1 - battery.hourly_loss) ** dt[t]
                      + battery.charge_efficiency * c[t] * dt[t]
                      - d[t] * dt[t] / battery.discharge_efficiency)
    e = np.array(energy)
    residuals = {
        "power_violation_mw": float(max(0, -c.min(), -d.min(), c.max()-battery.power,
                                        d.max()-battery.power)),
        "energy_violation_mwh": float(max(0, -e.min(), e.max()-battery.capacity)),
        "simultaneous_mw": float(np.maximum(0, np.minimum(c, d)).max()),
        "terminal_residual_mwh": float(abs(e[-1]-terminal)),
        "trajectory_residual_mwh": (0.0 if reported_energy is None else
                                    float(np.max(np.abs(e-np.asarray(reported_energy))))),
    }
    if max(residuals.values()) > 1e-6:
        raise ValueError(f"Infeasible physical replay: {residuals}")
    revenue = float(np.sum(p * (d-c) * dt))
    cost = float(battery.throughput_cost * np.sum((c+d)*dt))
    return dict(revenue_eur=revenue, degradation_eur=cost, net_profit_eur=revenue-cost,
                equivalent_full_cycles=float(np.sum((battery.charge_efficiency*c
                    + d/battery.discharge_efficiency)*dt)/(2*battery.capacity)), **residuals)
