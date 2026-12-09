# Lumibot + Ouinex

Published and maintained by Ouinex. Not affiliated with, endorsed by or supported by Lumibot or Lumiwealth.

Written for: Lumibot 4.6.29 (Lumiwealth), ccxt >= 4.5.66, < 4.6 (brought by the connector install), Python 3.12.
This guide was last fully run with ccxt-ouinex 0.7.1; the commands below install `ccxt-ouinex==0.9.4`, so **run `python check.py` to confirm your setup**.
`check.py` checks the public-market-data path on your machine (no key, no order). The order path (a broker with leverage, positions, balance) was checked during development against a simulated exchange only, never against the real platform.

## 1. How Lumibot reaches an exchange (read in `lumibot/brokers/ccxt.py`, `data_sources/ccxt_data.py`, `tools/ccxt_*`)

* Generic CCXT path: `Ccxt` broker + `CcxtData` data source (live) and `CcxtBacktesting` (backtest). `config["exchange_id"]` is resolved
  with `getattr(ccxt, id)` / `ccxt.exchanges`. **No whitelist**: any id registered in `ccxt` works. `TRADING_BROKER=ouinex` +
  `OUINEX_API_KEY` / `OUINEX_API_SECRET` / `OUINEX_SANDBOX` env vars are derived automatically (`ccxt_exchange_catalog.py`).
* SYNCHRONOUS ccxt for REST. `ccxt.pro` is only used for optional streaming (`CcxtStream`); Ouinex has no Pro class, so Lumibot
  catches `NotSupported` and falls back to REST (`_live_read`).
* The config dict is passed straight to the exchange constructor, so `options` works.
* **Sandbox trap**: `CcxtData.__init__` does `set_sandbox_mode(True if "sandbox" not in config else config["sandbox"])`.
  For Ouinex that points at the DEMO hosts. Always set `"sandbox": False` (env route: `OUINEX_SANDBOX` unset = False).
* **Futures: YES for crypto perpetuals through the CCXT broker.** README "Futures: Yes" concerns other brokers, but this broker
  has its own contract code (read it): `Asset(symbol, asset_type="crypto_future")`, `get_asset()` maps any `market["contract"]` to
  `crypto_future`, positions come from `fetch_positions(params={"type": "swap"})`, contract exposure uses `contractSize`/`inverse`,
  `reduceOnly` is passed, `asset.leverage` calls `set_leverage`. It is not spot-only.

## 2. Install and run

```bash
uv venv --python 3.12 .venv && . .venv/bin/activate
uv pip install -r requirements.txt
uv pip install "ccxt-ouinex==0.9.4"
python check.py                 # public-data checks incl. a real daily backtest, no key
python backtest_example.py      # daily SMA backtest on Ouinex BTC/USD candles
```

## 3. Config that works

```python
CONFIG = {"exchange_id": "ouinex", "sandbox": False,
          "options": {"defaultLeverage": 3},              # connector option: leverage is mandatory on every order
          "apiKey": os.environ["OUINEX_API_KEY"], "secret": os.environ["OUINEX_API_SECRET"]}   # live only, never literals
asset = Asset("BTC/USD:USD", asset_type="crypto_future")  # the full ccxt symbol; or Asset("BTC", "crypto_future") + quote USD
```

Set the strategy quote asset to `Asset("USD", "crypto")` (the connector's balance key is `USD`, never `USDT`).
Orders: `self.create_order(asset, qty, "buy", order_type="market", quote=usd, custom_params={"leverage": 3})`.

## 4. What works

`check.py` runs these on your machine, on public data (no key):

| Item | Result |
|---|---|
| `ouinex` resolved by Lumibot's catalog | yes (needs the `.pth` autoload) |
| Markets / symbols | `crypto_future` BTC/USD:USD -> swap; `crypto` BTC + USD -> spot BTC/USD |
| Live `get_historical_prices` | `day` and `minute` bars |
| `get_quote` | works (bid/ask; the order book is the connector's one-shot websocket) |
| Backtest `CcxtBacktesting(exchange_id="ouinex")` | daily bars on the Ouinex BTC/USD candles: orders fill, a total return is reported |

Checked during development against a simulated exchange only (not by `check.py`, never against the real platform): a perpetual order reaches the connector with the right instrument and leverage.

## 5. What does not work, with the fix

* **Live `CcxtData` only has `minute` and `day`** (`TIMESTEP_MAPPING`): `timestep="1h"` raises `UnavailabeTimestep`. Use 1m (and
  aggregate yourself) or `day`.
* **Backtest granularity**: use `CcxtBacktesting.MIN_TIMESTEP = "day"`. With `"hour"` Lumibot fills on MINUTE bars and an hourly
  run left many orders pending (`selected minute bar ... does not match current sim dt`) after a long run. `"minute"` was not tested for a long range: it downloads one candle per minute (many requests, so slow; see the note on request pacing in [the python-tools README](../README.md)).
* **Backtest candles are spot**: `CcxtBacktestingData` builds `"BTC/USD"` from the two assets of the tuple, so it reads the spot
  series, not `BTC/USD:USD`.
* **`get_last_price()` returns `None`** unless `options.tickerLast = 'mid'` (0.8.2) is set (connector tickers have no `last` otherwise). Strategies that size from `get_last_price` get None.
  Workaround: take the close of `get_historical_prices(asset, 1, "minute")` or `get_quote(asset).bid/ask`.
* **Equity read fails when the wallet holds any non-USD asset**: `_get_balances_at_broker` values `BTC` via `fetch_ticker("BTC/USD")["last"]`
  and raises `ValueError: No usable CCXT valuation price` (seen on the simulated exchange with a BTC balance row). Same root cause: set `options.tickerLast = 'mid'`.
* **Leverage**: `Asset(..., leverage=3)` calls `set_leverage`: since 0.8.2 the connector has it (emulated, stored per symbol and sent with every order).
  Before 0.8.2 the order FAILED with `ArgumentsRequired`; `custom_params={"leverage": 3}` and `options.defaultLeverage` still work.
* **Volume is None**: the live `get_historical_prices(...).df["volume"]` is an `object` column of `None` (volume maths raises `TypeError`).
  Backtests are safe: Lumibot's own store does `to_numeric(...).fillna(0)` (`ccxt_data_store.py`), so volume is 0 there.
* **Spot orders**: `NotSupported` in the Python package 0.7.1; spot orders exist in the connector since 0.8.x (live validation pending), not re-tested here.
* **Orders not verified live**: the broker path was exercised against a simulated exchange, not the platform. That proves parameters and parsing, not execution.
* History: usable from 2025-12-01, so backtests cover only the months since then. The venue also returns older candles (to 2020): not exchange history, do not use them.
  Feed holes exist (BTC: a gap of a few days).

## 6. Recommended way

Perpetuals only (`crypto_future`, `BASE/USD:USD`), quote `USD`, `sandbox: False`, `options.defaultLeverage`, daily strategies for
backtests (`MIN_TIMESTEP="day"`), minute or day for live data, no volume filters, sizing from the close or `get_quote`, not `get_last_price`.
Set `options.tickerLast = 'mid'` and the leverage option before any live use (equity read and leverage handling), and test at the smallest size first: the order path has not been run against the real platform from Lumibot.
