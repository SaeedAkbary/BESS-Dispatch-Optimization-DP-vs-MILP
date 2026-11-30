import io
import json

import pandas as pd
import pytest

from bess.data import download


def test_download_normalization_and_provenance(tmp_path, monkeypatch):
    payload = {"unix_seconds": [1704067200, 1704070800, 1704074400],
               "price": [-10, 50, 99], "unit": "EUR / MWh", "license_info": "CC BY 4.0 test fixture"}
    raw = json.dumps(payload).encode()
    monkeypatch.setattr("bess.data.urlopen", lambda *a, **k: io.BytesIO(raw))
    frame = download(tmp_path, "2024-01-01T00:00Z", "2024-01-01T02:00Z")
    assert len(frame) == 2
    assert frame.price_eur_mwh.tolist() == [-10, 50]
    metadata = json.loads((tmp_path/"metadata.json").read_text())
    assert metadata["rows"] == 2
    assert (tmp_path/"raw.json").read_bytes() == raw


def test_download_refuses_restricted_license(tmp_path, monkeypatch):
    monkeypatch.setattr("bess.data.urlopen", lambda *a, **k:
                        io.BytesIO(json.dumps({"license_info": "private use"}).encode()))
    with pytest.raises(ValueError, match="license"):
        download(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_committed_real_snapshot():
    from pathlib import Path

    from bess.data import read_prices
    root = Path(__file__).resolve().parents[1]
    frame = read_prices(root/"data/historical/prices.csv")
    assert len(frame) == 336
    assert frame.timestamp.iloc[0] == pd.Timestamp("2024-03-24T00:00Z")
    assert (frame.price_eur_mwh < 0).any()


def test_rate_limit_retry(monkeypatch):
    from urllib.error import HTTPError

    from bess.data import fetch_raw

    calls = iter([HTTPError("https://example.com", 429, "limited", {"Retry-After": "45"}, None),
                  io.BytesIO(b"ok")])
    delays = []

    def request(*args, **kwargs):
        item = next(calls)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr("bess.data.urlopen", request)
    monkeypatch.setattr("bess.data.sleep", delays.append)
    assert fetch_raw("https://example.com") == b"ok"
    assert delays == [45]


def test_retry_budget(monkeypatch):
    from urllib.error import HTTPError

    from bess.data import fetch_raw

    def request(*args, **kwargs):
        raise HTTPError("https://example.com", 429, "limited", {"Retry-After": "900"}, None)

    monkeypatch.setattr("bess.data.urlopen", request)
    with pytest.raises(RuntimeError, match="retry budget"):
        fetch_raw("https://example.com")
