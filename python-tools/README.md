# Python CCXT tools on Ouinex

Published and maintained by Ouinex. Not affiliated with, endorsed by or supported by vectorbt, Backtrader, bt-ccxt-store or Lumibot.

Guides, examples and a small adapter to use three CCXT-based Python tools with the Ouinex connector [`ccxt-ouinex`](https://github.com/ouinex/ccxt-ouinex) (not modified here). Provided as is, without warranty.

## Tested level, said plainly

* The guides were **last fully run with `ccxt-ouinex` 0.7.1**, Python 3.12, on public data. The documents here install `ccxt-ouinex==0.9.4`: **run `check.py` of the tool you use to confirm your setup**, it checks the public-market-data path on your machine (no key, no order). Some findings below describe the behaviour of the connector at the time (for example the `last` price of a ticker, the leverage handling, spot orders); if a check fails with a newer connector, the connector probably changed. Tell us at desk@ouinex.com.
* **The order path** (a broker placing a perpetual order, leverage handling, balance read) was checked during development against a *simulated exchange* (an offline stand-in for the platform), never against the real platform from these tools. That stand-in is not published, so `check.py` does not cover it: it checks the public-data path only.
* No tool here was run with an API key. No script here places an order; the guides show the parameters for your own orders, and that path was never run against the real platform from these tools.

| Folder | Tool | Version the guide was written for | Licence of the folder |
|---|---|---|---|
| `vectorbt/` | `vbt.CCXTData` | vectorbt 1.0.0, ccxt 4.5.90 | MIT |
| `backtrader/` | Backtrader + bt-ccxt-store | backtrader 1.9.78.123 + bt-ccxt-store (pinned to a commit, see its requirements file), ccxt 4.5.90 | GPL-3.0-or-later |
| `lumibot/` | Lumibot `Ccxt` broker + `CcxtBacktesting` | Lumibot 4.6.29, ccxt >= 4.5.66, < 4.6 (brought by the connector install) | GPL-3.0-or-later |

Each folder has a `GUIDE.md` (install, config, what works, what does not), `requirements.txt`, an example and `check.py` (pass/fail, exit code 0 = all passed). "Passed" means the finding is reproduced, including the limits documented below.

## Compatibility matrix

Legend: **works**, **config** (works with tool-side config or a small adapter in this folder), **connector** (needs a connector change), **no** (not possible).

| Capability | vectorbt | Backtrader + bt-ccxt-store | Lumibot |
|---|---|---|---|
| Exchange `ouinex` resolved (no whitelist, no ccxt pin) | works | works | works |
| `load_markets` | works | works | works |
| Perpetual symbols `BASE/USD:USD` | works | works | works (`crypto_future`) |
| OHLCV 90 d of 1h, pagination | works (`limit=10000`: the connector serves up to 10000 bars per call by default) | **config**: the stock feed loads 0 bars and never paginates; `ouinex_store.py` fixes both | live: only `minute`/`day`; backtest: **config** (`MIN_TIMESTEP="day"`) |
| Backtest on Ouinex candles | works | works (adapter) | works (daily; candles are the SPOT series) |
| `volume = None` | NaN column, no crash; volume indicators silently flat 0 | **config**: every bar dropped without a fill; fixed by `options.ohlcvVolume` | live: object column of None; fixed by `options.ohlcvVolume`; backtest: Lumibot fills 0 |
| Broker path | n/a (no broker) | config (leverage in `params`); not run against the real platform | config (`defaultLeverage` or `custom_params`); not run against the real platform |
| Leverage parameter | n/a | **config**: `params.leverage`, `set_leverage` (emulated) or `options.defaultLeverage` | works: `Asset(leverage=)` calls the emulated `set_leverage` |
| Spot orders | n/a | exist in the connector (live validation pending); not re-tested here | exist in the connector (live validation pending); not re-tested here |
| Balance shape (`USD` key, no `USDT`) | n/a | **config**: `currency='USD'` | **config**: quote asset `USD` |
| `get_last_price` / ticker `last` | n/a | not used | **config**: `options.tickerLast = 'mid'` fills `last`; without it `last` is None and breaks sizing and the equity read |
| Ticks / trades | n/a | no (`fetch_trades` missing) | `get_trades` no |
| Streaming | n/a | n/a | no `ccxt.pro` class: Lumibot falls back to REST |
| Funding, liquidation price | not modelled | not modelled | not modelled |
| History start 2025-12-01 (backtests < 1 year) | yes | yes | yes |

Notes common to all three:

* History starts on 2025-12-01 (the platform's go-live), so a backtest covers only the months since then. The candle endpoint still answers for earlier dates: those are reference prices, not trading on the platform, do not use them.
* The candle feed has holes (a few days for BTC, plus short gaps): all three tools silently continue over them.
* Request volume: 90 d of 1h is 3 requests, 90 d of 1m is about 130. The connector paces itself at 4 requests a second by default (its own pace, not a platform limit); the platform protects itself against bursts (`RateLimitExceeded`); whether it counts per key is not verified, so budget as if bots on one key shared it, and keep few pairs.
* The connector has spot private orders and the options `ohlcvVolume`, `tickerLast` and `defaultLeverage`. A check written for an older connector can fail by design when it asserts the old behaviour.

## Volume = None: what each tool does, and the connector option

| Tool | Behaviour |
|---|---|
| vectorbt | `astype(float)` gives a column of NaN. No crash. `OBV` returns a flat 0 line, identical for NaN and for 0 (silent). |
| bt-ccxt-store | `if None in ohlcv: continue` drops every bar: 0 bars, no error. With 0.0 or NaN: all bars load; `SMA(volume)` is 0.0 or NaN. |
| Lumibot live | `df["volume"]` is an `object` column of None (arithmetic raises `TypeError`). The backtest path coerces to 0 itself. |

Dropping the column is impossible: a CCXT OHLCV row is a fixed 6-list and tools unpack six values. `0` reads as "no trade happened" and passes silently into volume filters and indicators. `None` is the honest CCXT convention for "unknown" but breaks one tool outright. `NaN` is the same honesty as None in a numeric type: it loads in pandas as float and propagates visibly (NaN indicators, empty plots) instead of lying. The connector therefore keeps `None` by default and offers the exchange option `options['ohlcvVolume']` with values `None` (default), `'nan'` or `0`. It is an exchange option (not a per-call parameter) because vectorbt, bt-ccxt-store and Lumibot all let you pass an exchange `config`/`options`, while Lumibot hard-codes `params={}` in `fetch_ohlcv`. With the option on, volume is still "unknown", not zero.

## Connector changes that were needed (now in the connector)

1. `options.tickerLast = 'mid'`: `fetch_ticker`/`fetch_tickers` fill `last` with the mid price. Otherwise `last` is None: Lumibot `get_last_price()` returns None and its equity read raises `ValueError` as soon as the wallet holds one spot asset.
2. `options.ohlcvVolume`, as above.
3. `set_leverage(leverage, symbol)`, emulated: the platform has no such endpoint, so the value is stored per symbol and sent with each order when `params.leverage` is absent.
4. Spot private orders in the Python package (live validation pending).

Still open: the fill `price`/`average` returned by market orders (bt-ccxt-store stores `ret_ord['price']`, None, as the position price), and `fetch_trades` (ticks for Backtrader, `get_trades` for Lumibot).

## Reproduce

Each folder: create a fresh virtual environment (Python 3.12), `pip install -r requirements.txt`, `pip install "ccxt-ouinex==0.9.4"`, `python check.py`.

## Licence

`vectorbt/`: MIT, (c) 2026 Ouinex (the root `LICENSE`; vectorbt is only imported, never redistributed here). `backtrader/` and `lumibot/`: GPL-3.0-or-later, (c) 2026 Ouinex, each folder with its own `COPYING`: the Backtrader adapter subclasses classes that run on backtrader (GPL-3.0), and the Lumibot scripts import Lumibot (GPL-3.0), so the conservative choice is the same licence.
