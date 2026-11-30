# BESS Arbitrage Benchmark

An installable Python computational optimization benchmark for battery arbitrage: physically feasible dynamic programming, binary MILP, independent dispatch validation, and chronological replay of real European electricity prices.

The repository combines a reproducible eight-day physical optimization benchmark with a **three-year commercial scenario evaluation (2022–2024; 1,096 delivery days)** using historical DE-LU day-ahead prices. It compares DP and MILP, pre-auction forecasts, transaction fees, economic wear provisions, capacity fade and financial downside risk. Results are simulated, not evidence of bankable trading returns.

## Reproduce

Python 3.12 is the recorded environment. From this repository:

```sh
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
python -m pip install --no-deps --no-build-isolation -e .
pytest -q
ruff check .
python examples/dispatch.py
bess evaluate
```

`bess evaluate` uses the committed historical snapshot and writes results locally. To retrieve it again, use `bess download`; this requires internet access and may encounter source rate limits. `bess study` independently runs the synthetic accuracy/scaling benchmark. Direct dependencies and the complete resolved environment are pinned; the lock is version-based, not hash-locked. Timing and solver tie-breaking can vary by platform.

## Recorded held-out results

Evaluation: **2024-03-30 00:00 UTC to 2024-04-07 00:00 UTC**, 192 hourly decisions. Development: March 27–29; March 24–26 supplies initial history. The split and policy configuration were declared before evaluation; no tuning was performed. Every method starts at 5 MWh and returns to 5 MWh each UTC midnight.

| Policy | Net profit (€) | Equivalent full cycles | Gap to daily foresight (€) |
|---|---:|---:|---:|
| Constant-energy hold (loss replacement) | -50.81 | 0.048 | 7,343.41 |
| Persistence forecast + MILP | -47.51 | 0.048 | 7,340.12 |
| Seasonal forecast + MILP | 5,958.83 | 16.991 | 1,333.78 |
| Seasonal forecast + DP (101 base states) | 5,954.20 | 16.967 | 1,338.41 |
| Daily perfect foresight + MILP | 7,292.61 | 15.513 | 0.00 |

Seasonal MILP gross revenue was €5,992.86 and throughput cost €34.03. All recorded aggregate terminal residuals were zero; the largest energy/power violations were floating-point scale (less than 1e-12). Forecast optimization and realized performance are different: a discretized policy can occasionally outperform MILP on realized prices without having a better forecast objective.

See [full metrics](results/backtest.csv), [dispatch audits](results), [environment and configuration](results/environment.json), and [accuracy/timing samples](results/grid_timing.csv). Timing is measured, not extrapolated: 3 repetitions at 10, 24 and 48 intervals for MILP and four DP grids. The 10-interval synthetic MILP net profit is €805.365829; DP error falls from €25.3160 at 21 states to €4.4355 at 161 states. These timings include an initial cold MILP call outside the recorded repetitions for the reference solution and are not process-cold measurements.


### Computational time and solution accuracy

The synthetic benchmark compares the two solvers on identical inputs at 10, 24 and 48 dispatch intervals. Times below are arithmetic means of three recorded end-to-end runs (milliseconds), not extrapolations. The objective gap is the MILP reference objective minus the DP objective in EUR.

| Horizon (intervals) | Method | DP base states | Mean end-to-end time (ms) | Objective gap to MILP (EUR) |
|---:|---|---:|---:|---:|
| 10 | MILP | — | 4.29 | 0.00 |
| 10 | DP | 21 | 0.70 | 25.32 |
| 10 | DP | 41 | 0.84 | 17.38 |
| 10 | DP | 81 | 1.79 | 8.75 |
| 10 | DP | 161 | 2.67 | 4.44 |
| 24 | MILP | — | 7.04 | 0.00 |
| 24 | DP | 21 | 0.60 | 52.63 |
| 24 | DP | 41 | 0.72 | 26.29 |
| 24 | DP | 81 | 1.27 | 13.64 |
| 24 | DP | 161 | 4.05 | 7.31 |
| 48 | MILP | — | 9.76 | 0.00 |
| 48 | DP | 21 | 0.96 | 118.47 |
| 48 | DP | 41 | 1.26 | 57.85 |
| 48 | DP | 81 | 2.49 | 30.08 |
| 48 | DP | 161 | 7.65 | 16.20 |

At 24 intervals, DP with 21 base states is approximately 11.8 times faster than MILP, but has a EUR 52.63 objective gap. With 161 base states, DP is approximately 1.7 times faster and the gap falls to EUR 7.31. At 48 intervals, the corresponding fine-grid speed advantage narrows to approximately 1.3 times. This illustrates the trade-off between computational time and discretization accuracy. These are small synthetic instances with three repetitions per configuration, not process-cold timings or evidence of universal runtime superiority. See the [raw timing measurements](results/grid_timing.csv).

## Extended solver performance benchmark (15-minute dispatch)

All 60 configurations completed 20 measured runs each (1,200 total), following one warm-up per configuration. The same 5 MW / 10 MWh battery and EUR 6/MWh throughput cost were used for both methods. Synthetic daily, volatile and negative-price-spike profiles use seed 2026; these are controlled stress tests, not historical market data. See [successful GitHub Actions run](https://github.com/SaeedAkbare/BESS-Arbitrage-Benchmark/actions/runs/46524925821) and [benchmark script](examples/extended_benchmark.py).

**Operational takeaway:** DP with 81 grid states offers lower median latency in 11 of 12 tested horizon/price combinations. MILP is faster than DP with 161 or more states in all 12 combinations. Increasing DP resolution improves objective accuracy but substantially increases runtime and, at the finest grid, peak process memory.

### Seven-day dispatch (672 quarter-hour intervals)

| Price regime | Solver | DP states | Median (ms) | P95 (ms) | Objective gap (%) | Peak RSS (MiB) |
|---|---|---:|---:|---:|---:|---:|
| daily | MILP | — | 100.38 | 101.99 | 0.00 | 110.92 |
| daily | DP | 81 | 54.55 | 55.23 | 0.29 | 87.32 |
| daily | DP | 161 | 168.20 | 170.99 | 0.19 | 89.65 |
| daily | DP | 321 | 736.08 | 752.94 | 0.14 | 95.73 |
| daily | DP | 641 | 3725.59 | 3824.29 | 0.10 | 119.14 |
| volatile | MILP | — | 144.77 | 146.33 | 0.00 | 105.36 |
| volatile | DP | 81 | 54.03 | 54.81 | 4.34 | 88.38 |
| volatile | DP | 161 | 165.90 | 168.07 | 2.43 | 89.89 |
| volatile | DP | 321 | 735.06 | 740.73 | 1.26 | 96.35 |
| volatile | DP | 641 | 3507.37 | 3628.43 | 0.68 | 119.36 |
| negative spikes | MILP | — | 121.49 | 124.47 | 0.00 | 105.98 |
| negative spikes | DP | 81 | 54.02 | 55.14 | 4.19 | 87.83 |
| negative spikes | DP | 161 | 166.39 | 170.12 | 2.88 | 89.88 |
| negative spikes | DP | 321 | 728.98 | 735.77 | 1.46 | 96.59 |
| negative spikes | DP | 641 | 3819.61 | 3870.14 | 0.73 | 118.92 |

For the volatile seven-day case, DP with 81 states takes 54.03 ms versus 144.77 ms for MILP, but sacrifices 4.34% of the reference objective. With 641 states, the gap falls to 0.68% while runtime rises to 3.51 seconds. For the smooth seven-day case, 81-state DP is already within 0.29% of MILP. Thus solver selection depends on the required accuracy and price regime, not just the horizon.

Runtimes are wall-clock measurements including the solver's internal physical validation, with 20 repetitions per configuration. P95 is an empirical percentile, not a latency guarantee. Peak RSS includes Python, native libraries and warm-up, not isolated solver allocations. These results concern one implementation of each solver on one runner, one battery and one synthetic realization per regime; they do not establish production latency or universal solver superiority. The three-year historical commercial replay is a separate experiment.

Reproduce on Linux with `python examples/extended_benchmark.py`. The [complete recorded summary](results/extended_benchmark/summary.csv) is retained in the repository. Individual timing samples and environment metadata are in the linked workflow artifact (subject to retention).

## Three-year commercial results at a glance

![Three-year economic surplus by strategy, including the non-tradable daily oracle](docs/figures/strategy-surplus.svg)

**€743,805** simulated economic surplus for median forecast + MILP in the base scenario; **88.19%** final modelled state of health. See [commercial methodology, assumptions and full results](#commercial-extension-scenario-based).

## Five key questions this repository answers

1. **How profitable could battery arbitrage be?**  
   Under the base-case assumptions, a 5 MW / 10 MWh battery using the median-price forecast and MILP generated EUR 743,805 in simulated economic surplus over 2022–2024 (24.79% of assumed CAPEX, not annualized or an IRR).

2. **How do DP and MILP compare?**  
   In the historical replay, median-profile DP generated EUR 741,550 versus EUR 743,805 for MILP. In the separate extended synthetic benchmark, 81-state DP had lower median runtime in 11 of 12 horizon/price combinations, while MILP was faster than DP with 161 or more states in all 12. For volatile seven-day dispatch, 81-state DP took 54.03 ms versus 144.77 ms for MILP, with a 4.34% objective gap; 641-state DP reduced the gap to 0.68% but took 3.51 seconds. Solver selection therefore depends on the required accuracy, price regime and computational budget. These findings apply to the tested implementations and environment.

3. **How much does forecast quality matter?**  
   Median-profile MILP outperformed last-profile MILP (EUR 618,029) and the hold strategy (a loss of EUR 109,350). The non-tradable daily perfect-foresight comparator generated EUR 972,065; it is not a global upper bound with endogenous ageing.

4. **How sensitive are returns to costs and battery ageing?**  
   Median-profile MILP surplus fell from EUR 781,217 without capacity fade to EUR 743,805 in the base case and EUR 366,500 under combined higher-cost and higher-fade assumptions. Base-case final state of health was 88.19%.

5. **What financial downside risk does the strategy face?**  
   Base-case median-profile MILP recorded 114 loss days out of 1,096 and a maximum cumulative economic-surplus drawdown of approximately EUR 809. The evaluation also calculates historical daily loss VaR and Expected Shortfall.

The commercial figures are historical simulation results under documented scenario assumptions, not realized trading returns or evidence of investment bankability. Computational timing and objective-gap results come from separate synthetic benchmarks. See [recorded multi-year results](#recorded-multi-year-results) and [accuracy/timing samples](results/grid_timing.csv).

## Mathematical formulation

Both solvers address the same deterministic finite-horizon battery arbitrage problem, with prescribed initial and terminal stored energy. In forecast-based replay the input prices are forecasts; the perfect-foresight comparator uses realized prices, and synthetic examples use prescribed price vectors.

### Sets and indices

All indices are zero-based, matching the Python implementation.

| Symbol | Definition |
|---|---|
| T | Number of dispatch intervals in one optimization horizon |
| 𝒯 = {0, …, T−1} | Dispatch intervals, indexed by t |
| 𝒦 = {0, …, T} | Energy-state boundaries, indexed by t in both solvers |
| S | Number of uniform DP base-grid points, with S ≥ 2 |
| j | Base-grid index, from 0 to S−1 |
| M | Number of distinct DP states after adding the endpoints |
| ℐ = {0, …, M−1} | DP grid index set; i is the current state index and ℓ the successor state index |

Interval t connects energy boundary t to boundary t+1. Thus there are T charging powers, T discharging powers, T MILP mode variables, and T+1 stored-energy values. The same time index t is used throughout; its domain depends on the quantity. No dispatch decision exists at t=T.

### Parameters

| Symbol | Definition | Unit |
|---|---|---|
| p<sub>t</sub> | Input price in interval t | EUR/MWh |
| h<sub>t</sub> | Positive duration of interval t | h |
| E<sub>max</sub> | Available battery capacity | MWh |
| P<sub>max</sub> | Symmetric charging/discharging power limit | MW |
| η<sub>c</sub>,η<sub>d</sub> | Charging and discharging efficiencies in (0,1] | dimensionless |
| λ | Fractional self-discharge per hour in [0,1) | dimensionless |
| ρ<sub>t</sub> | Interval energy retention factor | dimensionless |
| κ | Nonnegative grid-side throughput cost | EUR/MWh |
| E<sub>init</sub>,E<sub>term</sub> | Prescribed initial and terminal energy | MWh |

The retention factor is ρ<sub>t</sub> = (1−λ)<sup>h<sub>t</sub></sup>, with duration expressed numerically in hours. All time-dependent input parameters are defined for t ∈ 𝒯.

### Decision variables

| Symbol | Definition | Domain |
|---|---|---|
| c<sub>t</sub> | Grid-side charging power, t ∈ 𝒯 | Nonnegative continuous, MW (derived from the selected transition in DP) |
| d<sub>t</sub> | Grid-side discharging power, t ∈ 𝒯 | Nonnegative continuous, MW (derived from the selected transition in DP) |
| e<sub>t</sub> | Stored energy at boundary t ∈ 𝒦 | Continuous in MILP; grid-valued in DP, MWh |
| z<sub>t</sub> | MILP charging mode, t ∈ 𝒯; 1 permits charging, 0 permits discharging | Binary |
| i<sub>t</sub> | Selected DP energy-state index, t ∈ 𝒦 | Integer in ℐ (determined by the DP policy) |

### Mixed-integer linear programming (MILP)

Maximize predicted arbitrage revenue minus variable throughput costs:

```math
\max_{\boldsymbol{c},\boldsymbol{d},\boldsymbol{e},\boldsymbol{z}}
\quad \sum_{t=0}^{T-1}
\left[p_t(d_t-c_t)-\kappa(c_t+d_t)\right]h_t
```

subject to

```math
\begin{aligned}
e_{t+1}&=\rho_t e_t+\eta_{\mathrm{c}}c_t h_t
-\frac{d_t h_t}{\eta_{\mathrm{d}}}
&&\forall t\in\mathcal{T},\\
0\le e_t&\le E_{\max} &&\forall t\in\mathcal{K},\\
0\le c_t&\le P_{\max}z_t &&\forall t\in\mathcal{T},\\
0\le d_t&\le P_{\max}(1-z_t) &&\forall t\in\mathcal{T},\\
z_t&\in\{0,1\} &&\forall t\in\mathcal{T},\\
e_0&=E_{\mathrm{init}},\\
e_T&=E_{\mathrm{term}}.
\end{aligned}
```

The energy bound uses the boundary set 𝒦, including t=T; power and mode constraints use the dispatch set 𝒯, ending at t=T−1. Self-discharge applies to beginning-of-interval inventory. Binary mode constraints prohibit simultaneous charging and discharging while permitting idle operation. SciPy/HiGHS minimizes the negative of the stated objective.

### Dynamic programming (DP)

Construct the base grid and augment it with the prescribed endpoints:

```math
\mathcal{G}=
\left\{\frac{j E_{\max}}{S-1}:j=0,\ldots,S-1\right\}
\cup\{E_{\mathrm{init}},E_{\mathrm{term}}\}.
```

After sorting and removing duplicates, denote its elements by g<sub>i</sub>, indexed by ℐ, where M is the number of distinct grid points. Define endpoint indices i<sub>init</sub> and i<sub>term</sub> uniquely by g<sub>i<sub>init</sub></sub> = E<sub>init</sub> and g<sub>i<sub>term</sub></sub> = E<sub>term</sub>.

At stage t, the state is current grid index i (energy g<sub>i</sub>); the decision is successor index ℓ (energy g<sub>ℓ</sub>). For each t ∈ 𝒯 and i,ℓ ∈ ℐ, define the implied flows:

```math
\begin{aligned}
\delta_{t,i,\ell}&=g_{\ell}-\rho_t g_i,\\
c_{t,i,\ell}&=\frac{\max\{\delta_{t,i,\ell},0\}}{\eta_{\mathrm{c}}h_t},\\
d_{t,i,\ell}&=\frac{\eta_{\mathrm{d}}\max\{-\delta_{t,i,\ell},0\}}{h_t}.
\end{aligned}
```

For every t ∈ 𝒯 and i ∈ ℐ, define the admissible successor set; the stage reward is defined for each candidate successor ℓ ∈ ℐ:

```math
\begin{aligned}
\mathcal{A}_t(i)&=\{\ell\in\mathcal{I}:
c_{t,i,\ell}\le P_{\max},\
d_{t,i,\ell}\le P_{\max}\},\\
r_{t,i,\ell}&=\left[p_t(d_{t,i,\ell}-c_{t,i,\ell})
-\kappa(c_{t,i,\ell}+d_{t,i,\ell})\right]h_t.
\end{aligned}
```

Let V<sub>t,i</sub> be the maximum remaining objective (EUR) at time boundary t ∈ 𝒦 and grid index i ∈ ℐ. The terminal condition is

```math
V_{T,i}=
\begin{cases}
0,&i=i_{\mathrm{term}},\\
-\infty,&i\ne i_{\mathrm{term}},
\end{cases}
\qquad \forall i\in\mathcal{I}.
```

The backward Bellman recursion is

```math
V_{t,i}=\max_{\ell\in\mathcal{A}_t(i)}
\{r_{t,i,\ell}+V_{t+1,\ell}\},
\qquad t=T-1,\ldots,0,\quad i\in\mathcal{I}.
```

A state with no feasible continuation to the prescribed terminal energy has value −∞ (including an empty admissible set). If V<sub>0,i<sub>init</sub></sub> is finite, it is the optimal grid objective; otherwise the grid problem is infeasible. Recover the optimal path with i<sub>0</sub> = i<sub>init</sub> and

```math
\begin{aligned}
i_{t+1}&\in\mathcal{A}_t(i_t),\\
V_{t,i_t}&=r_{t,i_t,i_{t+1}}+V_{t+1,i_{t+1}},\\
c_t&=c_{t,i_t,i_{t+1}},\\
d_t&=d_{t,i_t,i_{t+1}},\\
e_t&=g_{i_t}\qquad (t\in\mathcal{K}).
\end{aligned}
```

The first four lines apply to every t ∈ 𝒯. The code selects one maximizing successor and allows a numerical power tolerance of 10<sup>−10</sup> MW. The transition equations enforce mutual exclusion without a binary variable and conserve modeled energy without rounding the successor. DP is optimal on its finite grid, not necessarily on the continuous feasible set. With identical inputs and feasible grid paths, its objective is no greater than the MILP optimum, up to numerical tolerance.

### Application to the commercial replay

Let Q be the number of local delivery days, 𝒬 = {0, …, Q−1} the delivery-day index set, and q ∈ 𝒬 a delivery-day index. Let T<sub>q</sub> be the number of intervals on day q (23, 24 or 25 for the historical hourly products). Define the day-specific dispatch and energy-boundary sets:

```math
\begin{aligned}
\mathcal{T}_q&=\{0,\ldots,T_q-1\},\\
\mathcal{K}_q&=\{0,\ldots,T_q\}.
\end{aligned}
```

 Daily quantities carry both day and interval indices: forecast p<sub>q,t</sub>, realized price π<sub>q,t</sub>, duration h<sub>q,t</sub>, dispatch c<sub>q,t</sub>,d<sub>q,t</sub> (all for t ∈ 𝒯<sub>q</sub>), and boundary energy e<sub>q,t</sub> for t ∈ 𝒦<sub>q</sub>. The interval index t counts chronological delivery intervals, not clock-hour labels, including on daylight-saving transition days. The daily solver uses κ=f+w, where f is the trading fee and w is the economic wear provision (EUR/MWh of grid-side throughput). Annual fixed OPEX is F (EUR/year).

The realized economic surplus for day q is

```math
B_q=\sum_{t\in\mathcal{T}_q}
\left[\pi_{q,t}(d_{q,t}-c_{q,t})-(f+w)(c_{q,t}+d_{q,t})\right]h_{q,t}
-\frac{F\sum_{t\in\mathcal{T}_q}h_{q,t}}{365.25\times24}.
```

The reported period surplus is B<sub>0</sub> + … + B<sub>Q−1</sub>. Fixed OPEX is independent of dispatch and therefore excluded from the solver objective.

Let E<sub>nom</sub> be nameplate capacity and H<sub>q</sub> be state of health at the start of day q. Available capacity is E<sub>max,q</sub> = E<sub>nom</sub> × H<sub>q</sub> for q ∈ 𝒬. The health trajectory is indexed by q=0,…,Q so that H<sub>Q</sub> denotes the final state of health after the last delivery day. The daily energy boundary conditions are

```math
\begin{aligned}
e_{0,0}&=\tfrac12 E_{\mathrm{nom}},\\
e_{q,T_q}&=\tfrac12 E_{\max,q}
&&q=0,\ldots,Q-1,\\
e_{q+1,0}&=e_{q,T_q}
&&q=0,\ldots,Q-2.
\end{aligned}
```

The initial state of health is H<sub>0</sub>=1. Each daily MILP or DP uses the same single-horizon equations above with T=T<sub>q</sub>, E<sub>max</sub>=E<sub>max,q</sub>, E<sub>init</sub>=e<sub>q,0</sub> and E<sub>term</sub>=e<sub>q,T<sub>q</sub></sub>. Capacity is updated between daily solves using the optional ageing model described below; stored MWh are carried without rescaling. Ageing, CAPEX and risk metrics are not jointly optimized over the multi-year horizon.

Implementation: [DP and MILP solvers](src/bess/optimize.py), [physical replay](src/bess/model.py), and [commercial replay](src/bess/commercial.py).

## Benchmark design

- Charge/discharge powers are grid-side MW; state is MWh. Losses scale with interval duration, and charging/discharging are mutually exclusive.
- DP chooses exact state-to-state flows and never rounds successor energy. Initial and terminal energies are explicitly included, even off-grid. Feasible grid solutions are lower bounds on continuous perfect-information optima; a coarse grid can be infeasible when the continuous problem is feasible.
- MILP uses SciPy's bundled HiGHS with continuous energy/power and binary operating modes. Non-optimal exits are rejected. Status, relative MIP gap and independent residuals are retained.
- Rolling dispatch uses the same forecasts for DP and MILP, acts for one interval, then carries actual physical energy forward. Future realized prices are accessible only to the separately labelled foresight comparator.
- Conservative information availability is interval end + 24 hours. Seasonal forecasts repeat the latest available price for each UTC clock hour; persistence repeats the last available observation. Historical publication/revision archives are unavailable, so this is an explicit simulation assumption, not a point-in-time vendor-data guarantee.

Read [model](docs/model.md), [data provenance](docs/data.md), and [backtest protocol](docs/backtest.md). Core functionality lives in `src/bess`; the executable example imports the package. CI runs offline correctness tests, lint, and the example.

## Commercial extension (scenario-based)

A separate pre-auction day-ahead replay commits the complete German local delivery-day
schedule at the preceding local noon using only prices from delivery days before
the bidding day. It supports 23/24/25-hour historical delivery days, assumes full
clearing at archived prices, and applies explicit per-MWh trading fees and wear
charges plus pro-rata fixed operating expenses. Compare rolling hourly medians,
last-observation profiles, hold, and a separately identified daily perfect-foresight
comparator using DP and MILP (not a global upper bound with endogenous ageing).

```sh
python examples/commercial.py
# For a longer hourly snapshot, supply its CSV and local date bounds:
python examples/commercial.py --csv data/long/prices.csv --start 2022-02-01 --stop 2025-01-01
```

The runner writes daily economic-surplus tables, scenario summaries and assumptions. Current output fields are `economic_surplus_eur`, `total_surplus_eur` and `period_surplus_on_capex`; these replace the former cash-labelled fields in older artifacts.
Summary metrics include economic surplus relative to assumed CAPEX (period, not annualized), loss days,
maximum cumulative economic-surplus drawdown and historical daily loss VaR/expected shortfall. Tail
estimates from the eight-day example are illustrative only. Default CAPEX
(EUR 3 million), annual fixed OPEX (EUR 30,000), fee (EUR 1/MWh) and wear
(EUR 5/MWh) are assumptions, not verified market tariffs or vendor quotations.
Sensitivity scenarios also use zero and higher variable costs. Wear is a
linear economic proxy, not a physical aging model or actual cash payment.
No debt, tax, investment NPV, imbalance, partial fills, grid charges,
intraday trading or historical price vintages are modeled in the short example.
The daily terminal inventory constraint remains in force. The archived hourly
product is not a representation of current quarter-hour trading.

### Multi-year evaluation and ageing

```sh
python examples/multiyear.py --download
```

This fixed protocol evaluates local delivery dates 2022-01-01 through
2024-12-31, with December 2021 warm-up and a 28-day rolling forecast
window. Monthly downloads preserve raw responses and source metadata;
the runner validates contiguous hourly coverage and records hashes.
It produces daily and aggregate scenario tables. No tuning on evaluation
outcomes is performed. Network errors and incomplete coverage fail explicitly.

The optional ageing model reduces nameplate state of health by 1.5 percentage
points per year plus 0.004 percentage points per nameplate equivalent full
cycle in the base scenario. A higher-fade sensitivity and a no-fade control
are included. These are illustrative parameters, not chemistry-specific
estimates. Capacity updates between delivery days, carrying stored MWh
rather than rescaling inventory. The model stops at its retirement threshold
(70% SOH by default); replacement is not simulated. The daily oracle is
clairvoyant within each day, not a global upper bound when ageing is endogenous.
The wear charge remains a separate economic provision; it is not an actual
cash payment. The model does not resolve temperature, depth-of-discharge
effects, nonlinear ageing or cell-level physics.

### Recorded multi-year results

GitHub Actions [run 46515132412](https://github.com/SaeedAkbare/BESS-Arbitrage-Benchmark/actions/runs/46515132412)
completed successfully, including lint, tests, both examples and the historical
job. Results below are rounded from the recorded job output (source commit
`04252b7edd23df4c816e4dd42406db352366c87f`). The run's
[multi-year artifact](https://github.com/SaeedAkbare/BESS-Arbitrage-Benchmark/actions/runs/46515132412/artifacts/15425336857)
contains the generated tables and downloaded snapshots; Actions artifacts expire.

Evaluation: 1,096 local delivery days (2022–2024), 5 MW / 10 MWh nameplate.
Base scenario: EUR 1/MWh fee, EUR 5/MWh wear provision, EUR 30,000/year
fixed OPEX, EUR 3 million assumed CAPEX, and illustrative capacity fade.

| Policy | Three-year economic surplus (EUR, rounded) | Final SOH | Loss days |
|---|---:|---:|---:|
| Hold | -109,350 | 95.47% | 1096 |
| Last profile + MILP | 618,029 | 88.59% | 172 |
| Median profile + MILP | 743,805 | 88.19% | 114 |
| Median profile + DP | 741,550 | 88.18% | 113 |
| Daily oracle + MILP | 972,065 | 88.59% | 19 |

![Economic surplus across no-fade, base and higher-cost/higher-fade scenarios](docs/figures/cost-sensitivity.svg)

![Final modelled battery state of health across the three scenarios](docs/figures/battery-health.svg)

Figures use rounded values from the successful workflow linked above. They show aggregate results, not independently reconstructed daily trajectories.

For median MILP, the no-fade scenario returned EUR 781,217 and the
higher-cost/higher-fade scenario EUR 366,500. Base-case period surplus
divided by assumed CAPEX is 24.79% (not annualized, not IRR).
Maximum cumulative daily economic-surplus drawdown is approximately EUR 809.
The wear provision is not an actual cash payment; these are scenario economics,
not realized trading returns. The oracle is not an attainable policy or
a global upper bound with endogenous ageing. The archive is not vintage data,
and full auction clearing is assumed. The figures do not establish bankability.


## Scope and future extensions

The original eight-day benchmark alone cannot establish robustness. The commercial extension adds a three-year replay, scenario fees and a pre-auction schedule, but does not model actual bid acceptance, imbalance settlement, network charges, liquidity, availability or market impact. A historical day-ahead-price replay is not an executable market strategy. The throughput cost is an illustrative linear wear proxy, not a calibrated lifetime model.

1. Extend the completed three-year evaluation to other markets and newer periods, with a predeclared policy-selection protocol and uncertainty estimates.
2. Add interval-aware rolling policies and a verified 15-minute historical adapter; the optimization core already supports variable durations, while this importer/backtest deliberately accepts hourly data only.
3. Archive publication/revision vintages and implement market-specific bidding and settlement mechanics.
4. Calibrate cycle/calendar aging and add degradation sensitivity studies.
5. Add probabilistic forecasts and stochastic/robust control, with matched information and terminal treatment.
6. Extend the completed runtime and peak-memory benchmark to additional hardware, solver versions and implementations; add hash-locked supply-chain artifacts.

## Attribution and licensing

Inspired by [SaeedAkbary/BESS_DynamicProgramming_vs_MILP](https://github.com/SaeedAkbary/BESS_DynamicProgramming_vs_MILP), source revision `83823691195d0666942afe633e2dd629a1fe77d8`. The example price vector and battery assumptions retain that project's lineage. Its MIT license is preserved verbatim in [LICENSE](LICENSE); this implementation is independently organized.

Historical prices: **Bundesnetzagentur | SMARD.de, via Fraunhofer ISE Energy-Charts**, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Data are converted to UTC and filtered to the declared interval without imputation. Their license is separate from the software MIT license. See the exact response license and retrieval/hash information in [metadata](data/historical/metadata.json).
