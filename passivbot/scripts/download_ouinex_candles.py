#!/usr/bin/env python3
"""Download Ouinex 1m candles (PUBLIC data, no key) into Passivbot's ``backtest.ohlcv_source_dir`` layout.

    <out>/ouinex/1m/<COIN>/YYYY-MM-DD.npz      (key ``candles``: ts,o,h,l,c,bv ; ms timestamps)

Why a separate downloader when Passivbot can download through the connector itself? Passivbot's
candle manager treats an EMPTY page as "no more data". Ouinex returns no bar while a market is
closed (CFDs: weekends, session breaks), so a request that lands in a closed window returns an
empty page and stops the download. This script skips forward over empty pages, which makes CFDs
(XAU, indices, stocks) downloadable. Volume is not published by the venue: it is stored as 0.0.

    python download_ouinex_candles.py --out ./ohlcv_ouinex --coins BTC,ETH,XAU --days 60
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import time

import ccxt_ouinex
import numpy as np

DTYPE = np.dtype([("ts", "i8"), ("o", "f8"), ("h", "f8"), ("l", "f8"), ("c", "f8"), ("bv", "f8")])
MINUTE = 60_000
DAY = 86_400_000


def download(ex, symbol, start_ms, end_ms):
    rows, since = {}, start_ms
    while since < end_ms:
        page = ex.fetch_ohlcv(symbol, "1m", since=since, limit=10000)
        for r in page:
            if start_ms <= r[0] < end_ms:
                rows[r[0]] = (r[0], r[1], r[2], r[3], r[4], 0.0 if r[5] is None else r[5])
        # an empty page = closed market in that window: skip the whole window, do not stop
        since = (page[-1][0] + MINUTE) if page else since + 10000 * MINUTE
    return np.array([rows[k] for k in sorted(rows)], dtype=DTYPE)


def fill_closed(arr):
    """Flat candle (previous close, volume 0) for every minute without a bar: closed CFD sessions and the
    1-2 minute holes of the feed. Passivbot's source-dir loader needs a contiguous series."""
    if len(arr) == 0:
        return arr
    ts = np.arange(arr["ts"][0], arr["ts"][-1] + MINUTE, MINUTE, dtype="i8")
    out = np.zeros(len(ts), dtype=DTYPE)
    out["ts"] = ts
    idx = np.searchsorted(arr["ts"], ts, side="right") - 1  # last real bar at or before each minute
    real = arr["ts"][idx] == ts
    prev_close = arr["c"][idx]
    for k in ("o", "h", "l", "c"):
        out[k] = np.where(real, arr[k][idx], prev_close)
    out["bv"] = np.where(real, arr["bv"][idx], 0.0)
    return out


def write_days(arr, folder):
    os.makedirs(folder, exist_ok=True)
    days = arr["ts"] // DAY
    for d in np.unique(days):
        part = arr[days == d]
        name = dt.datetime.fromtimestamp(int(d) * 86400, dt.timezone.utc).strftime("%Y-%m-%d")
        np.savez_compressed(os.path.join(folder, f"{name}.npz"), candles=part)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--coins", default="BTC,ETH")
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--fill-closed", action="store_true",
                    help="fill minutes without a bar with flat candles (needed for CFDs with closed sessions)")
    a = ap.parse_args()
    ex = ccxt_ouinex.ouinex()
    ex.load_markets()
    end = int(time.time() * 1000) // DAY * DAY  # whole UTC days only
    start = end - a.days * DAY
    for coin in a.coins.split(","):
        symbol = f"{coin}/USD:USD"
        arr = download(ex, symbol, start, end)
        n_real = len(arr)
        if a.fill_closed:
            arr = fill_closed(arr)
        write_days(arr, os.path.join(a.out, "ouinex", "1m", coin))
        print(f"{symbol}: {n_real} real candles, {len(arr)} written, {a.days * 1440} minutes in the window")


if __name__ == "__main__":
    main()
