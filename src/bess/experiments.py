import hashlib
import importlib.metadata
import json
import platform
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from .backtest import backtest
from .data import read_prices
from .model import Battery, replay
from .optimize import solve_dp, solve_milp


def study(output):
    """Nested energy grids; repeated cold-call timings, no performance claims."""
    rows = []
    battery = Battery()
    sample = np.array([35, 20, -1.46, -5, 8, 42, 65, 25, -2, 50])
    for horizon in (10, 24, 48):
        prices = np.resize(sample, horizon)
        reference = solve_milp(prices, np.ones(horizon), battery)
        for method, states in [("milp", 0), ("dp", 21), ("dp", 41), ("dp", 81), ("dp", 161)]:
            for repeat in range(3):
                started = perf_counter()
                result = (solve_milp(prices, np.ones(horizon), battery) if method == "milp" else
                          solve_dp(prices, np.ones(horizon), battery, states=states))
                elapsed = perf_counter()-started
                metrics = replay(prices, np.ones(horizon), battery, 5, 5,
                                 result.charge, result.discharge, result.energy)
                rows.append(dict(horizon=horizon, method=method, states=states, repeat=repeat,
                                 setup_seconds=result.setup_seconds, solve_seconds=result.solve_seconds,
                                 end_to_end_seconds=elapsed, solver_status=result.status,
                                 solver_gap=result.gap, gap_to_milp_eur=reference.objective-result.objective,
                                 **metrics))
    pd.DataFrame(rows).to_csv(output, index=False)


def evaluate(csv, output):
    target = Path(output)
    target.mkdir(parents=True, exist_ok=True)
    frame = read_prices(csv)
    battery = Battery()
    # Predeclared chronological split. No tuning or policy selection on held-out data.
    splits = {"development": ("2024-03-27T00:00Z", "2024-03-30T00:00Z"),
              "held_out": ("2024-03-30T00:00Z", "2024-04-07T00:00Z")}
    rows = []
    for split, (start, end) in splits.items():
        for method, prediction in [("hold", "seasonal"), ("milp", "persistence"),
                                    ("milp", "seasonal"), ("dp", "seasonal"),
                                    ("foresight", "seasonal")]:
            metrics, audit = backtest(frame, battery, start, end, method, prediction, states=101)
            rows.append(dict(split=split, start=start, end_exclusive=end, **metrics))
            pd.DataFrame(audit).to_csv(target/f"{split}_{method}_{prediction}_dispatch.csv", index=False)
    results = pd.DataFrame(rows)
    for split in splits:
        mask = results.split == split
        subset = results[mask]
        hold = float(subset.loc[subset.method == "hold", "net_profit_eur"].iloc[0])
        upper = float(subset.loc[subset.method == "foresight", "net_profit_eur"].iloc[0])
        results.loc[mask, "difference_from_hold_eur"] = subset.net_profit_eur-hold
        results.loc[mask, "shortfall_to_daily_foresight_eur"] = upper-subset.net_profit_eur
    results.to_csv(target/"backtest.csv", index=False)
    provenance = dict(battery=asdict(battery), python=platform.python_version(),
                      platform=platform.platform(), processor=platform.processor(),
                      versions={name: importlib.metadata.version(name) for name in ("numpy", "scipy", "pandas")},
                      input_sha256=hashlib.sha256(Path(csv).read_bytes()).hexdigest(),
                      dp_states=101, forecast_availability_delay_hours=24, splits=splits,
                      terminal="50% capacity at each UTC midnight", tuning="none",
                      interpretation="stylized price-taking economic replay, not executable market trading")
    (target/"environment.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    study(target/"grid_timing.csv")
    return results
