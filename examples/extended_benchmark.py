"""Repeated solver benchmarks on synthetic price regimes; Linux peak RSS."""
import argparse
import csv
import json
import os
import platform
import resource
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import scipy

from bess.model import Battery, replay
from bess.optimize import solve_dp, solve_milp


def prices_for(n, regime):
    rng = np.random.default_rng(2026)
    t = np.arange(n) / 4
    base = 65 + 35 * np.sin(2 * np.pi * (t - 13) / 24)
    if regime == "volatile":
        return base + rng.normal(0, 35, n)
    if regime == "negative_spikes":
        return base + rng.normal(0, 10, n) - 120 * (rng.random(n) < 0.15)
    return base


def worker(n, regime, states, repeats):
    p = prices_for(n, regime)
    dt = np.full(n, 0.25)
    battery = Battery(throughput_cost=6)
    solver = solve_dp if states else solve_milp
    kwargs = {"states": states} if states else {}
    rows = []
    for repeat in range(-1, repeats):
        start = perf_counter()
        try:
            result = solver(p, dt, battery, **kwargs)
            elapsed = perf_counter() - start
            audit = replay(p, dt, battery, 5, 5, result.charge,
                           result.discharge, result.energy)
            if abs(audit["net_profit_eur"] - result.objective) > 1e-5:
                raise ValueError("Objective mismatch")
            row = dict(status=result.status, objective=result.objective,
                       wall_ms=elapsed * 1000, solver_gap=result.gap, error="")
        except ValueError as exc:
            row = dict(status="failed", objective=None, wall_ms=None,
                       solver_gap=None, error=str(exc))
        if repeat >= 0 or row["status"] == "failed":
            rows.append(dict(intervals=n, regime=regime, states=states,
                             repeat=repeat, **row))
        if row["status"] == "failed":
            break
    # Linux ru_maxrss includes interpreter, imports, warm-up and all runs.
    return dict(rows=rows, peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", nargs=3)
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument("--output", default="results/extended_benchmark")
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("repeats must be positive")
    if args.worker:
        n, regime, states = args.worker
        print(json.dumps(worker(int(n), regime, int(states), args.repeats)))
        return
    if sys.platform != "linux":
        parser.error("Run on Linux for consistent peak RSS units")
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    raw, summary = [], []
    horizons = [96] if args.quick else [96, 192, 336, 672]
    grids = [0, 81] if args.quick else [0, 81, 161, 321, 641]
    regimes = ["daily"] if args.quick else ["daily", "volatile", "negative_spikes"]
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1")
    for n in horizons:
        for regime in regimes:
            reference = None
            for states in grids:
                command = [sys.executable, __file__, "--worker", str(n), regime,
                           str(states), "--repeats", str(args.repeats)]
                try:
                    proc = subprocess.run(command, env=env, capture_output=True,
                                          text=True, check=True, timeout=600)
                    data = json.loads(proc.stdout)
                except (subprocess.SubprocessError, ValueError) as exc:
                    data = dict(rows=[], peak_rss_mib=None)
                    error = str(exc)
                else:
                    error = "; ".join(r["error"] for r in data["rows"] if r["error"])
                rows = data["rows"]
                raw.extend(rows)
                valid = [r for r in rows if r["objective"] is not None and
                         r["status"] in {"optimal", "grid_optimal"}]
                complete = len(valid) == args.repeats
                values = [r["objective"] for r in valid]
                times = [r["wall_ms"] for r in valid]
                objective = float(np.median(values)) if complete else None
                if states == 0:
                    reference = objective
                gap = reference - objective if reference is not None and objective is not None else None
                summary.append(dict(intervals=n, regime=regime,
                                    method="DP" if states else "MILP", states=states,
                                    completed=len(valid), requested=args.repeats,
                                    median_ms=float(np.median(times)) if complete else None,
                                    p95_ms=float(np.percentile(times, 95)) if complete else None,
                                    objective_eur=objective, gap_eur=gap,
                                    peak_process_rss_mib=data["peak_rss_mib"], error=error))
                print(json.dumps(summary[-1]), flush=True)
                for name, records in (("summary", summary), ("raw", raw)):
                    if records:
                        with (out / (name + ".csv")).open("w", newline="") as handle:
                            writer = csv.DictWriter(handle, fieldnames=list(records[0]))
                            writer.writeheader()
                            writer.writerows(records)
    (out / "environment.json").write_text(json.dumps(
        dict(python=sys.version, numpy=np.__version__, scipy=scipy.__version__,
             platform=platform.platform(), processor=platform.processor(),
             repeats=args.repeats, duration_hours=0.25, seed=2026,
             thread_environment={k: env[k] for k in ("OMP_NUM_THREADS",
                 "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}), indent=2))
    if any(r["completed"] != r["requested"] or r["error"] for r in summary):
        raise SystemExit("Extended benchmark incomplete; inspect summary.csv and raw.csv")


if __name__ == "__main__":
    main()
