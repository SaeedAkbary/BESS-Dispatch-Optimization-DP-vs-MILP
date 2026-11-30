"""Run the commercial replay on a supplied hourly historical CSV."""
import argparse
import json
from pathlib import Path

import pandas as pd

from bess.commercial import Costs, day_ahead
from bess.data import read_prices


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default="data/historical/prices.csv")
    parser.add_argument("--start", default="2024-03-30")
    parser.add_argument("--stop", default="2024-04-07")
    parser.add_argument("--out", default="results/commercial")
    args = parser.parse_args()
    frame = read_prices(args.csv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for fee, wear in [(0, 0), (1, 5), (3, 15)]:
        costs = Costs(fee=fee, wear=wear)
        for policy, method in [("hold", "milp"), ("last", "milp"),
                               ("median", "milp"), ("median", "dp"), ("oracle", "milp")]:
            daily, summary = day_ahead(frame, args.start, args.stop, costs=costs,
                                       policy=policy, method=method)
            daily.to_csv(out / f"fee{fee}_wear{wear}_{policy}_{method}.csv", index=False)
            rows.append(dict(fee=fee, wear=wear, **summary))
    pd.DataFrame(rows).to_csv(out / "summary.csv", index=False)
    (out / "assumptions.json").write_text(json.dumps(dict(
        start=args.start, stop_exclusive=args.stop, csv=args.csv,
        capex=Costs().capex, annual_opex=Costs().annual_opex,
        market="DE-LU", schedule="previous local noon; assumed full clearing",
        note="Illustrative costs; not exchange tariffs or investment advice"), indent=2))
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
