import hashlib
import json
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from time import sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import pandas as pd


def validate_prices(frame):
    required = {"timestamp", "duration_hours", "price_eur_mwh"}
    if not required <= set(frame.columns) or frame.empty:
        raise ValueError("Nonempty timestamp/duration/price table required")
    df = frame.copy()
    # Reject naive strings instead of silently assigning UTC.
    if any(pd.Timestamp(t).tzinfo is None for t in df.timestamp):
        raise ValueError("Every timestamp must have an explicit timezone")
    df["timestamp"] = pd.to_datetime(df.timestamp, utc=True)
    if not df.timestamp.is_monotonic_increasing or df.timestamp.duplicated().any():
        raise ValueError("Timestamps must be strictly increasing and unique")
    values = df[["duration_hours", "price_eur_mwh"]].to_numpy(float)
    if not np.isfinite(values).all() or (values[:, 0] <= 0).any():
        raise ValueError("Invalid prices or durations")
    actual = np.diff(df.timestamp.astype("int64"))/3.6e12
    if not np.allclose(actual, values[:-1, 0], atol=1e-9, rtol=0):
        raise ValueError("Gap, overlap or interval-duration mismatch")
    return df.reset_index(drop=True)


def fetch_raw(url, attempts=5):
    """Retry transient HTTP failures, honoring Retry-After within a bounded budget."""
    for attempt in range(attempts):
        try:
            with urlopen(url, timeout=90) as response:
                return response.read()
        except HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504} or attempt == attempts - 1:
                raise
            delay = 30 * 2**attempt
            retry = exc.headers.get("Retry-After") if exc.headers else None
            if retry:
                try:
                    wait = float(retry)
                except ValueError:
                    try:
                        wait = (parsedate_to_datetime(retry) - datetime.now(timezone.utc)).total_seconds()
                    except (ValueError, TypeError):
                        wait = 0
                delay = max(delay, wait)
            if delay > 600:
                raise RuntimeError("Server requests a wait beyond retry budget; retry later") from exc
            print(f"HTTP {exc.code}; retrying after {delay:.0f}s", flush=True)
            sleep(delay)
    raise RuntimeError("No download attempts configured")


def download(directory, start="2024-03-24T00:00Z", end="2024-04-07T00:00Z"):
    """DE-LU hourly historical slice, UTC half-open range; no gap interpolation."""
    begin, stop = pd.Timestamp(start), pd.Timestamp(end)
    if begin.tzinfo is None or stop.tzinfo is None or stop <= begin:
        raise ValueError("Explicit timezone and increasing bounds required")
    url = "https://api.energy-charts.info/price?" + urlencode({
        "bzn": "DE-LU", "start": int(begin.timestamp()), "end": int(stop.timestamp())})
    raw = fetch_raw(url)
    payload = json.loads(raw)
    license_info = payload["license_info"]
    if "CC BY 4.0" not in license_info:
        raise ValueError("Unexpected license: no data written; review redistribution terms")
    if payload["unit"].replace(" ", "") != "EUR/MWh":
        raise ValueError("Unexpected price unit")
    df = pd.DataFrame({"timestamp": pd.to_datetime(payload["unix_seconds"], unit="s", utc=True),
                       "price_eur_mwh": payload["price"]})
    df = df[(df.timestamp >= begin) & (df.timestamp < stop)].copy()
    # This importer deliberately supports historical hourly data only. Do not infer
    # a missing hour as a longer settlement interval.
    df["duration_hours"] = 1.0
    df = validate_prices(df)
    if df.timestamp.iloc[0] != begin or df.timestamp.iloc[-1]+pd.Timedelta(hours=1) != stop:
        raise ValueError("Response does not cover requested half-open interval")
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    (target/"raw.json").write_bytes(raw)
    df.to_csv(target/"prices.csv", index=False)
    metadata = dict(source="Fraunhofer ISE Energy-Charts / Bundesnetzagentur SMARD",
                    url=url, market="DE-LU day-ahead", timezone="UTC", market_timezone="Europe/Berlin",
                    unit=payload["unit"], license_info=license_info, start=start, end_exclusive=end,
                    retrieved_at=datetime.now(timezone.utc).isoformat(), rows=len(df),
                    raw_sha256=hashlib.sha256(raw).hexdigest(),
                    transformation="UTC half-open filter; explicit historical hourly intervals; no imputation")
    (target/"metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return df


def read_prices(path):
    return validate_prices(pd.read_csv(path))
