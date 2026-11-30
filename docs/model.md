# Model and numerical contract

For grid-side charge `c[t] >= 0` and discharge `d[t] >= 0` (MW), duration `dt[t]` (hours), stored energy `e[t]` (MWh):

```text
e[t+1] = (1-loss_per_hour)^dt[t] e[t]
         + eta_charge c[t] dt[t] - d[t] dt[t] / eta_discharge
profit = sum_t (price[t] (d[t]-c[t]) - wear (c[t]+d[t])) dt[t]
0 <= e[t] <= capacity; 0 <= c[t], d[t] <= power
c[t] * d[t] = 0; e[0] = initial; e[T] = terminal
```

Loss is applied to beginning-of-interval inventory; within-interval flows occur after that loss under this discrete convention. It is not a continuous-time distributed-flow model. Prices are EUR/MWh and wear is EUR per MWh of **grid-side absolute throughput**. Defaults: capacity 10 MWh, power 5 MW, both efficiencies .95, hourly fractional loss .001, wear .10 EUR/MWh, endpoints 5 MWh. There are no minimum stable powers or ramp constraints. Negative prices are allowed; binary mutual exclusion prevents artificial simultaneous cycling.

Equivalent full cycles = sum of cell-side charged plus discharged MWh / (2 × capacity). Calendar losses are not counted as cycling. This is explicitly a throughput definition, not rainflow counting or a lifetime estimate.

## DP

At every step the candidate energy set contains a uniform grid plus exact initial and terminal states. For each pair `(e, e_next)`, invert the energy equation to calculate a unique signed flow, reject power-infeasible pairs, and maximize immediate profit plus continuation value backward from the exact terminal state. The initial state is not projected. Terminal-unreachable nodes have value negative infinity. Complexity O(T S²) time, O(S² + T S) memory. All durations may differ.

The returned path is physically feasible to numerical tolerance, but constrained by the candidate energy set. Grid infeasibility is distinguished in the error message; it is not a proof of physical infeasibility. Use MILP for that comparison. Nested base grids yield non-decreasing optimal objectives; arbitrary successive grid sizes need not. No continuum error rate is claimed.

## MILP and validation

Mode `z[t]` is binary, `c[t] <= P z[t]`, `d[t] <= P(1-z[t])`. SciPy `milp` solves with HiGHS, relative gap target 1e-9 and time limit 120 seconds. Only a successful optimal exit is returned; infeasible, unbounded, limit and solver errors raise with the solver message. Result gap is the solver's reported relative MIP gap. DP gap is null (no continuum bound from DP alone).

The scalar replay independently reconstructs energy, settlement revenue, throughput cost and cycles from actual dispatch. It reports maximum power, energy, simultaneous-flow, terminal and reported-trajectory residuals and rejects any above 1e-6 in their respective units. DP transition checks allow 1e-10 MW roundoff. Endpoint input validation permits 1e-9 MWh roundoff so physical carry-over slightly below zero is not rounded/reset. No financial decision should depend on these tolerances.

Setup timing covers input validation and construction (including DP grid/policy allocation). Solve timing includes DP recursion and path recovery or the SciPy solver call (including its internal preprocessing). Result total excludes independent replay. The external benchmark end-to-end timer includes setup, solve, and automatic replay, but excludes imports and disk writes. Three in-process repetitions are descriptive samples, not statistical performance evidence.
