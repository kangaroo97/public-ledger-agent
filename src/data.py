"""Data layer: ETH hourly OHLCV from free no-key public APIs.

Primary: Binance klines. Fallback: Kraken OHLC.
Raw responses are cached under data/ as a public market-data snapshot.
"""
import json
import os
import time
import urllib.request

BINANCE_URL = "https://api.binance.com/api/v3/klines?symbol=ETHUSDT&interval=1h&limit=1000"
KRAKEN_URL = "https://api.kraken.com/0/public/OHLC?pair=ETHUSD&interval=60"

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(REPO_ROOT, "data")


def _fetch(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "public-ledger/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _parse_binance(raw: bytes):
    rows = json.loads(raw)
    if isinstance(rows, dict) and "code" in rows:  # error payload, e.g. restricted location
        raise RuntimeError(f"Binance error: {rows.get('msg', rows)}")
    bars = []
    for r in rows:
        bars.append({
            "ts": int(r[0]) // 1000,
            "open": float(r[1]), "high": float(r[2]), "low": float(r[3]),
            "close": float(r[4]), "volume": float(r[5]),
        })
    return bars


def _parse_kraken(raw: bytes):
    payload = json.loads(raw)
    if payload.get("error"):
        raise RuntimeError(f"Kraken error: {payload['error']}")
    result = payload["result"]
    key = [k for k in result if k != "last"][0]
    bars = []
    for r in result[key]:
        bars.append({
            "ts": int(r[0]),
            "open": float(r[1]), "high": float(r[2]), "low": float(r[3]),
            "close": float(r[4]), "volume": float(r[6]),
        })
    return bars


def fetch_bars(cache: bool = True):
    """Return (bars, source_name). Tries Binance, falls back to Kraken."""
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        raw = _fetch(BINANCE_URL)
        bars = _parse_binance(raw)
        source = "binance"
    except Exception as e:
        print(f"[data] Binance unavailable ({e}); falling back to Kraken")
        raw = _fetch(KRAKEN_URL)
        bars = _parse_kraken(raw)
        source = "kraken"
    if cache:
        path = os.path.join(DATA_DIR, f"eth_1h_{source}_raw.json")
        with open(path, "wb") as f:
            f.write(raw)
        meta = {"source": source, "fetched_at_unix": int(time.time()), "n_bars": len(bars)}
        with open(os.path.join(DATA_DIR, "snapshot_meta.json"), "w") as f:
            json.dump(meta, f, indent=2)
    bars.sort(key=lambda b: b["ts"])
    return bars, source


def load_cached():
    """Load bars from the cached snapshot (for offline reproducibility)."""
    meta_path = os.path.join(DATA_DIR, "snapshot_meta.json")
    with open(meta_path) as f:
        meta = json.load(f)
    raw_path = os.path.join(DATA_DIR, f"eth_1h_{meta['source']}_raw.json")
    with open(raw_path, "rb") as f:
        raw = f.read()
    bars = _parse_binance(raw) if meta["source"] == "binance" else _parse_kraken(raw)
    bars.sort(key=lambda b: b["ts"])
    return bars, meta["source"]


if __name__ == "__main__":
    bars, source = fetch_bars()
    print(f"source={source} n_bars={len(bars)}")
    print("first:", bars[0])
    print("last: ", bars[-1])
