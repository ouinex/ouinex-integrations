# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Ouinex
"""Pass/fail checks for Lumibot + ccxt-ouinex, on public market data (including a real, small historical backtest): no key,
no private call, no order. Run it on your machine to confirm the setup. Exit 0 = all passed."""
import os
import sys
import warnings
warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("LUMIBOT_CACHE_FOLDER", os.path.join(HERE, ".cache"))
import ccxt
import lumibot
from lumibot.data_sources import CcxtData
from lumibot.entities import Asset

results = []
def check(name, fn):
    try:
        results.append((name, True, fn()))
    except Exception as e:
        results.append((name, False, f"{type(e).__name__}: {str(e)[:200]}"))

PERP = Asset("BTC/USD:USD", asset_type="crypto_future")
USD = Asset("USD", asset_type="crypto")

def t_catalog():
    from lumibot.tools.ccxt_exchange_catalog import resolve_ccxt_exchange_id, build_ccxt_config_from_env
    assert resolve_ccxt_exchange_id("ouinex") == "ouinex"      # needs the connector's autoload (no whitelist in Lumibot)
    cfg = build_ccxt_config_from_env("ouinex", {})
    return f"lumibot {lumibot.__version__}, ccxt {ccxt.__version__}: 'ouinex' resolved from ccxt.exchanges; env config {cfg}"

def t_sandbox_default():
    demo = CcxtData({"exchange_id": "ouinex"}).api.urls["api"]["margin"]
    live = CcxtData({"exchange_id": "ouinex", "sandbox": False}).api.urls["api"]["margin"]
    assert "demo" in demo and "live" in live
    return f"no 'sandbox' key -> {demo} (DEMO hosts); sandbox False -> {live}"

D = {}
def t_markets_and_symbols():
    d = CcxtData({"exchange_id": "ouinex", "sandbox": False}); D["d"] = d
    assert d.get_market(PERP)["symbol"] == "BTC/USD:USD" and d.get_market(PERP)["swap"]
    assert d.get_market(Asset("BTC", asset_type="crypto_future"), USD)["symbol"] == "BTC/USD:USD"
    assert d.get_market(Asset("BTC", asset_type="crypto"), USD)["symbol"] == "BTC/USD"
    return f"{len(d.api.markets)} markets; crypto_future BTC/USD:USD resolves to the swap, crypto BTC+USD to spot"

def t_history():
    d = D["d"]; out = []
    for ts, n in (("day", 120), ("minute", 1500)):
        b = d.get_historical_prices(PERP, n, timestep=ts)
        assert len(b.df) == n
        out.append(f"{ts} x{n}")
    vol = b.df["volume"]
    return f"{', '.join(out)} OK; volume dtype={vol.dtype} values={set(vol)} (object column of None: volume maths would raise TypeError)"

def t_hour_not_available():
    try:
        D["d"].get_historical_prices(PERP, 100, timestep="1h")
    except Exception as e:
        return f"live CcxtData timestep '1h' -> {type(e).__name__} (only minute and day exist)"
    raise AssertionError("1h unexpectedly available")

def t_last_price():
    d = D["d"]
    assert d.get_last_price(PERP) is None
    q = d.get_quote(PERP)
    assert q.bid and q.ask
    return f"get_last_price() = None (connector ticker has no 'last'); get_quote() works: bid {q.bid} ask {q.ask} (order book via one-shot websocket)"

def t_backtest():
    import backtest_example as B
    from datetime import datetime
    from lumibot.backtesting import CcxtBacktesting
    CcxtBacktesting.MIN_TIMESTEP = "day"
    pair = (Asset("BTC", asset_type="crypto"), USD)
    results_, strat = B.SmaCross.run_backtest(
        CcxtBacktesting, datetime(2026, 1, 15), datetime(2026, 10, 20), exchange_id="ouinex", quote_asset=USD,
        budget=10_000, benchmark_asset=None, parameters={"asset": pair},
        show_plot=False, show_tearsheet=False, save_tearsheet=False, show_indicators=False, show_progress_bar=False)
    assert strat.orders_sent >= 2
    return f"daily backtest on Ouinex BTC/USD candles: {strat.orders_sent} orders filled, total_return {float(results_['total_return'])*100:.2f}%"

for n, f in [("exchange resolved by Lumibot", t_catalog), ("sandbox default", t_sandbox_default), ("markets / symbols", t_markets_and_symbols),
             ("historical prices (live data source)", t_history), ("1h timestep", t_hour_not_available), ("last price / quote", t_last_price),
             ("backtest on Ouinex candles", t_backtest)]:
    check(n, f)
print()
for n, ok, info in results:
    print(("PASS " if ok else "FAIL ") + n + " :: " + str(info))
sys.exit(0 if all(r[1] for r in results) else 1)
