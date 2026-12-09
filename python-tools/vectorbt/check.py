"""Pass/fail checks for vectorbt + ccxt-ouinex (public data only). Exit code 0 = all passed."""
import sys
import numpy as np
import pandas as pd
import ccxt
import vectorbt as vbt

results = []
def check(name, fn):
    try:
        info = fn()
        results.append((name, True, info))
    except Exception as e:  # noqa
        results.append((name, False, f"{type(e).__name__}: {e}"))

def t_registered():
    assert hasattr(ccxt, "ouinex"), "ccxt.ouinex not registered (is ccxt-ouinex installed in this venv?)"
    return f"ccxt {ccxt.__version__}, vectorbt {vbt.__version__}"

def t_markets():
    ex = ccxt.ouinex(); m = ex.load_markets()
    assert "BTC/USD:USD" in m
    return f"{len(m)} markets, swap={sum(1 for v in m.values() if v['swap'])}"

DF = {}
def t_long():
    d = vbt.CCXTData.download("BTC/USD:USD", exchange="ouinex", timeframe="1h", limit=10000,
                              start="90 days ago UTC", end="now UTC", show_progress=False).get()
    DF["btc"] = d
    assert len(d) >= 2000, len(d)             # 90 d * 24 = 2160 minus venue feed holes
    assert d.index.is_monotonic_increasing and d.index.is_unique
    assert (d.index[0] - pd.Timestamp.now(tz="UTC")) < pd.Timedelta("-89 days")   # whole range covered, several 1000-bar pages
    g = d.index.to_series().diff().dropna()
    holes = g[g > pd.Timedelta("1h")]   # label = first bar AFTER the hole
    return f"{len(d)} bars {d.index[0]} -> {d.index[-1]}; venue feed holes: {[(str(i), str(v)) for i, v in holes.items()]}"

def t_volume_none():
    d = DF["btc"]
    assert d["Volume"].isna().all()
    assert d["Close"].dtype == float
    return "Volume column is all NaN (None -> astype(float)), OHLC float: no crash"

def t_backtest():
    c = DF["btc"]["Close"]
    f, s = vbt.MA.run(c, 10), vbt.MA.run(c, 50)
    pf = vbt.Portfolio.from_signals(c, f.ma_crossed_above(s), f.ma_crossed_below(s), init_cash=10_000, fees=0.0005, freq="1h")  # placeholder fee rate
    r = pf.total_return()
    assert np.isfinite(r)
    return f"{pf.trades.count()} trades, total return {r*100:.2f}%"

def t_volume_indicator():
    d = DF["btc"]
    obv = vbt.OBV.run(d["Close"], d["Volume"]).obv
    assert (obv == 0).all()   # NaN volume is silently read as 0: OBV is a flat zero line, no error
    return "OBV runs but is a flat 0 line (silent): volume indicators are meaningless, no crash"

def t_ohlc_indicator():
    d = DF["btc"]
    a = vbt.ATR.run(d["High"], d["Low"], d["Close"], 14).atr
    assert a.notna().sum() > 2000
    return "ATR (no volume) OK"

for n, f in [("ccxt.ouinex registered", t_registered), ("load_markets", t_markets), ("90d 1h pagination", t_long),
             ("Volume None handling", t_volume_none), ("MA-cross backtest", t_backtest),
             ("volume indicator (OBV)", t_volume_indicator), ("OHLC indicator (ATR)", t_ohlc_indicator)]:
    check(n, f)
for n, ok, info in results:
    print(("PASS " if ok else "FAIL ") + n + " :: " + str(info))
sys.exit(0 if all(r[1] for r in results) else 1)
