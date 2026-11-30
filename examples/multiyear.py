"""Download historical hourly DE-LU prices in monthly chunks and evaluate 2022–2024."""
import argparse
import hashlib
import json
from pathlib import Path
from time import sleep

import pandas as pd

from bess.commercial import Ageing, Costs, day_ahead
from bess.data import download, read_prices, validate_prices


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/long")
    parser.add_argument("--out", default="results/multiyear")
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--delay", type=float, default=15, help="Seconds between new downloads")
    args = parser.parse_args()
    if args.delay < 0:
        parser.error("--delay must be nonnegative")
    data, out = Path(args.data), Path(args.out)
    data.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    bounds = pd.date_range("2021-12-01", "2025-02-01", freq="MS", tz="UTC")
    frames, manifest = [], []
    for left, right in zip(bounds[:-1], bounds[1:]):
        folder = data / left.strftime("%Y-%m")
        complete = all((folder / name).is_file() for name in ("prices.csv", "raw.json", "metadata.json"))
        if args.download and not complete:
            print(f"Downloading {left:%Y-%m}", flush=True)
            download(folder, left.isoformat(), right.isoformat())
            sleep(args.delay)
        frame = read_prices(folder / "prices.csv")
        if frame.timestamp.iloc[0] != left or frame.timestamp.iloc[-1] + pd.Timedelta(hours=1) != right:
            raise ValueError(f"Incomplete month: {folder}")
        meta = json.loads((folder / "metadata.json").read_text())
        if hashlib.sha256((folder / "raw.json").read_bytes()).hexdigest() != meta["raw_sha256"]:
            raise ValueError(f"Raw hash mismatch: {folder}")
        manifest.append(dict(month=folder.name, metadata=meta,
                             csv_sha256=hashlib.sha256((folder / "prices.csv").read_bytes()).hexdigest()))
        frames.append(frame)
    frame = validate_prices(pd.concat(frames, ignore_index=True))
    rows = []
    for label, costs, ageing in [
        ("base", Costs(), Ageing()),
        ("no_fade", Costs(), None),
        ("high_cost", Costs(fee=3, wear=15), Ageing(calendar_per_year=.025, fade_per_efc=.00007)),
    ]:
        for policy, method in [("hold", "milp"), ("last", "milp"),
                               ("median", "milp"), ("median", "dp"), ("oracle", "milp")]:
            daily, summary = day_ahead(frame, "2022-01-01", "2025-01-01",
                                       costs=costs, ageing=ageing, policy=policy, method=method)
            daily.to_csv(out / f"{label}_{policy}_{method}.csv", index=False)
            rows.append(dict(scenario=label, **summary))
    pd.DataFrame(rows).to_csv(out / "summary.csv", index=False)
    (out / "provenance.json").write_text(json.dumps(manifest, indent=2))
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
