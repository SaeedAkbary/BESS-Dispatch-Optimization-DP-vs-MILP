from time import perf_counter

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

from .model import Result, inputs, replay


def solve_dp(prices, hours, battery, initial=5.0, terminal=5.0, states=101):
    start = perf_counter()
    p, dt = inputs(prices, hours, battery, initial, terminal)
    if not isinstance(states, int) or states < 2:
        raise ValueError("At least two grid states required")
    grid = np.unique(np.r_[np.linspace(0, battery.capacity, states), initial, terminal])
    n, m = len(p), len(grid)
    value = np.full(m, -np.inf)
    value[np.searchsorted(grid, terminal)] = 0
    policy = np.zeros((n, m), dtype=int)
    setup = perf_counter()-start
    for t in range(n-1, -1, -1):
        delta = grid[None, :] - grid[:, None]*(1-battery.hourly_loss)**dt[t]
        c = np.maximum(delta, 0)/(battery.charge_efficiency*dt[t])
        d = np.maximum(-delta, 0)*battery.discharge_efficiency/dt[t]
        feasible = (c <= battery.power+1e-10) & (d <= battery.power+1e-10)
        rewards = (p[t]*(d-c)-battery.throughput_cost*(c+d))*dt[t]
        scores = np.where(feasible, rewards+value[None, :], -np.inf)
        policy[t] = np.argmax(scores, axis=1)
        value = np.max(scores, axis=1)
    idx = int(np.searchsorted(grid, initial))
    objective = float(value[idx])
    if not np.isfinite(objective):
        raise ValueError("No feasible grid path; refine grid or check physical reachability")
    c, d, energy = [], [], [initial]
    for t in range(n):
        idx = policy[t, idx]
        delta = grid[idx]-energy[-1]*(1-battery.hourly_loss)**dt[t]
        c.append(max(delta, 0)/(battery.charge_efficiency*dt[t]))
        d.append(max(-delta, 0)*battery.discharge_efficiency/dt[t])
        energy.append(grid[idx])
    end = perf_counter()
    result = Result(np.array(c), np.array(d), np.array(energy), objective,
                    "grid_optimal", None, setup, end-start-setup, end-start)
    replay(p, dt, battery, initial, terminal, result.charge, result.discharge, result.energy)
    return result


def solve_milp(prices, hours, battery, initial=5.0, terminal=5.0):
    start = perf_counter()
    p, dt = inputs(prices, hours, battery, initial, terminal)
    n = len(p)
    # Variables: charge[n], discharge[n], energy[n+1], charge_mode[n].
    size = 4*n+1
    objective = np.r_[(p+battery.throughput_cost)*dt,
                      (-p+battery.throughput_cost)*dt, np.zeros(2*n+1)]
    lower = np.zeros(size)
    upper = np.r_[np.full(2*n, battery.power), np.full(n+1, battery.capacity), np.ones(n)]
    lower[2*n] = upper[2*n] = initial
    lower[3*n] = upper[3*n] = terminal
    a = lil_matrix((3*n, size))
    lo, hi = np.full(3*n, -np.inf), np.zeros(3*n)
    for t in range(n):
        a[t, 2*n+t+1] = 1
        a[t, 2*n+t] = -(1-battery.hourly_loss)**dt[t]
        a[t, t] = -battery.charge_efficiency*dt[t]
        a[t, n+t] = dt[t]/battery.discharge_efficiency
        lo[t] = 0
        a[n+t, t], a[n+t, 3*n+1+t] = 1, -battery.power
        a[2*n+t, n+t], a[2*n+t, 3*n+1+t] = 1, battery.power
        hi[2*n+t] = battery.power
    constraint = LinearConstraint(a.tocsr(), lo, hi)
    setup = perf_counter()-start
    solution = milp(objective, integrality=np.r_[np.zeros(3*n+1), np.ones(n)],
                    bounds=Bounds(lower, upper), constraints=constraint,
                    options={"mip_rel_gap": 1e-9, "time_limit": 120})
    end = perf_counter()
    if not solution.success:
        raise ValueError(f"MILP did not prove optimality: {solution.message}")
    x = solution.x
    result = Result(x[:n], x[n:2*n], x[2*n:3*n+1], float(-solution.fun),
                    "optimal", float(solution.mip_gap), setup, end-start-setup, end-start)
    replay(p, dt, battery, initial, terminal, result.charge, result.discharge, result.energy)
    return result
