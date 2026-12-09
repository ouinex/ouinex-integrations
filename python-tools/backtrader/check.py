# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Ouinex
"""Pass/fail checks for Backtrader + bt-ccxt-store + ccxt-ouinex, on public market data only: no key, no private call, no order.
Run it on your machine to confirm the setup. Exit 0 = all passed."""
import os
import sys
import warnings
warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import math
import backtrader as bt
import ccxt
from ccxtbt import CCXTStore, CCXTFeed
import ouinex_store as O

results = []
def check(name, fn):
    try:
        results.append((name, True, fn()))
    except Exception as e:
        import traceback; traceback.print_exc()
        results.append((name, False, f"{type(e).__name__}: {e}"))

class Count(bt.Strategy):
    def __init__(self): self.n = 0; self.vols = []
    def next(self): self.n += 1; self.vols.append(self.data.volume[0])

class CountVol(Count):
    def __init__(self): Count.__init__(self); self.acc = bt.ind.SMA(self.data.volume, period=5)

def run_feed(volume_fill, stock=False, days=90):
    O.reset_singleton()
    if stock:
        CCXTFeed._store = CCXTStore
        store = CCXTStore(exchange="ouinex", currency="USD", config={"enableRateLimit": True}, retries=3)
    else:
        store = O.make_store(volume_fill)
    c = bt.Cerebro(); c.adddata(O.history_feed(store, days=days)); c.addstrategy(Count if stock else CountVol)
    return c.run()[0]

def t_registered():
    assert hasattr(ccxt, "ouinex")
    return f"ccxt {ccxt.__version__}, backtrader {bt.__version__}"

def t_stock_breaks():
    s = run_feed(None, stock=True, days=3)
    assert s.n == 0, s.n
    return "stock CCXTFeed: 0 bars (every bar has volume None -> `None in ohlcv` -> dropped), no error"

def t_long_zero():
    s = run_feed(0.0)
    assert s.n >= 2000, s.n
    assert all(v == 0 for v in s.vols)
    return f"{s.n} bars through CCXTFeed with volume 0.0; SMA(volume,5) = {s.acc[0]!r} (flat, silent)"

def t_long_nan():
    s = run_feed(float("nan"))
    assert s.n >= 2000
    assert all(math.isnan(v) for v in s.vols)
    return f"{s.n} bars with volume NaN; SMA(volume,5) = {s.acc[0]!r} (NaN, visible)"

def t_backtest():
    import example_core
    return example_core.run()

def t_granularities():
    O.reset_singleton(); store = O.make_store()
    ok = [(tf, c) for (tf, c) in CCXTStore._GRANULARITIES if _ok(store, tf, c)]
    names = sorted(store.get_granularity(tf, c) for tf, c in ok)
    return "usable timeframes: " + ", ".join(names) + "  (bt map has 3m/2h/3h/6h/12h/3d/..., the venue has no such candle: ValueError)"

def _ok(store, tf, c):
    try: store.get_granularity(tf, c); return True
    except ValueError: return False

def t_balance_no_key():
    O.reset_singleton(); store = O.make_store()
    assert store._cash == 0 and store._value == 0       # store skips fetch_balance when no 'secret' in config
    try:
        store.exchange.fetch_balance()
    except ccxt.AuthenticationError as e:
        return "no key: store starts with cash 0 (it never calls fetch_balance); fetch_balance raises AuthenticationError before any request"
    raise AssertionError("fetch_balance without key should raise")

for n, f in [("ccxt.ouinex registered", t_registered), ("stock CCXTFeed (no workaround)", t_stock_breaks),
             ("90d 1h via CCXTFeed, volume=0", t_long_zero), ("90d 1h via CCXTFeed, volume=NaN", t_long_nan),
             ("SMA backtest (example)", t_backtest), ("timeframes", t_granularities), ("no-key store/balance", t_balance_no_key)]:
    check(n, f)
print()
for n, ok, info in results:
    print(("PASS " if ok else "FAIL ") + n + " :: " + str(info))
sys.exit(0 if all(r[1] for r in results) else 1)
