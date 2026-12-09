# Backtrader + bt-ccxt-store + Ouinex

Published and maintained by Ouinex. Not affiliated with, endorsed by or supported by Backtrader or bt-ccxt-store.

Written for: backtrader 1.9.78.123, bt-ccxt-store 1.0 (Dave-Vallance, pinned to commit `390bd304bf71391d58d23b53fe15dc6d02318307`, see `requirements.txt`), ccxt 4.5.90, Python 3.12.
This guide was last fully run with ccxt-ouinex 0.7.1; the commands below install `ccxt-ouinex==0.9.4`, so **run `python check.py` to confirm your setup**.
`check.py` checks the public-market-data path on your machine (no key, no order). The order path (a broker with leverage) was checked during development against a simulated exchange only, never against the real platform.

## 1. How the store reaches the exchange (read in `ccxtbt/*.py`)

* `CCXTStore(exchange, currency, config, retries, debug, sandbox)`: `getattr(ccxt, exchange)(config)`. SYNCHRONOUS ccxt.
  Any exchange id that `ccxt` exposes works (no whitelist). No pinned ccxt (`install_requires=['backtrader','ccxt']`).
  It is a SINGLETON (MetaSingleton): the first `CCXTStore(...)` wins, later constructor arguments are ignored.
* `CCXTStore.__init__` calls `fetch_balance()` ONLY if `'secret' in config`; `balance['free'][currency]`, `balance['total'][currency]`.
  Without key it starts with cash 0 and never touches a private method.
* `CCXTFeed` (data): `store.fetch_ohlcv(symbol, timeframe, since, limit, params)`, bars read as `[ts, o, h, l, c, v]`.
* `CCXTBroker`: `create_order(symbol, type, side, amount, price, params)`, `fetch_order`, `cancel_order`, `fetch_open_orders`,
  `balance`. No futures logic at all (no leverage, no positions read, no short/margin accounting): it treats the exchange as spot.

## 2. Install

```bash
uv venv --python 3.12 .venv && . .venv/bin/activate
uv pip install -r requirements.txt            # then the pinned git install of bt-ccxt-store described in that file
uv pip install "ccxt-ouinex==0.9.4"
python check.py     # public-data checks, no key
python example.py   # 90 days 1h BTC/USD:USD SMA cross
```

## 3. THREE things break with stock bt-ccxt-store (all handled by `ouinex_store.py`, copy it)

(`ouinex_store.py` is under the GPL-3.0-or-later, like the rest of this folder: see `COPYING`.)

1. **Stock `CCXTFeed` loads ZERO bars, silently.** `_fetch_ohlcv` has `if None in ohlcv: continue` and the connector returns
   `volume = None`: every bar is dropped, the strategy just never runs (`check.py` shows it: 0 bars). `OuinexCCXTStore.fetch_ohlcv`
   fills the volume (0.0 default, or NaN) before the feed sees it.
2. **No pagination.** `_fetch_ohlcv` asks ONCE (its loop never moves `since`): a history is capped at `ohlcv_limit` bars (20 by
   default, 1000 max accepted by the platform = 41 days of 1h). `OuinexCCXTStore.fetch_ohlcv` pages 1000 bars at a time, so
   `ohlcv_limit=1_000_000` loads everything up to now (about 2,000 bars for 90 days of 1h).
3. **Two stores.** `CCXTBroker` and `CCXTFeed` both build the BASE `CCXTStore`; a subclass would be ignored and the broker
   would create a second, stock exchange object. `make_store()` makes the base singleton return the subclass instance.

## 4. Use

```python
from ouinex_store import make_store, history_feed
store = make_store(volume_fill=0.0)               # or float('nan'); config={'options': {'defaultLeverage': 3}} for trading
cerebro = bt.Cerebro(); cerebro.broker.setcash(10_000)
cerebro.adddata(history_feed(store, "BTC/USD:USD", days=90, minutes=60))
```

`volume_fill`: **0.0** makes `volume` look like "nobody traded" (a silent lie; volume indicators give 0). **NaN** is honest
(indicators give NaN, visible) and also passes `None in ohlcv`. Prefer NaN unless a library chokes on it.

Live/paper broker (no key here, so offline): `CCXTBroker` reads cash/value from the store, `currency` must be **`USD`** (the
connector reports USDT margin as USD; there is no `USDT` key). Orders need leverage: `self.buy(size=..., params={'leverage': 3})`
(bt-ccxt-store forwards `params`), or `config={'options': {'defaultLeverage': 3}}`. Without either: `ArgumentsRequired`.

## 5. What works / what does not

What `check.py` shows on your machine (public data, no key): `ouinex` is registered in ccxt; the stock `CCXTFeed` loads 0 bars; the adapter loads about 90 days of 1h bars with volume 0.0 or NaN; the example SMA backtest runs; the usable timeframes are listed; the store starts with cash 0 and no balance read when no key is given.

| Item | Result |
|---|---|
| `store.get_granularity` | usable: `1m 5m 15m 30m 1h 4h 8h 1d 1w 1M`. bt's map has `3m 2h 3h 6h 12h 3d ...` -> `ValueError` (the platform has no such candle); the platform's `10m` is not in bt's map |
| 90 d 1h through `CCXTFeed` | about 2,000 bars with the adapter, 0 without |
| SMA backtest (`bt.Cerebro` backtest broker, paper money) | runs (`PercentSizer` with `percents=95` (the example's own choice); bt's default size is 1 unit = 1 BTC) |
| `CCXTBroker` paper path | checked during development against a simulated exchange only, never against the real platform: `create_margin_order` sent with leverage 3, order `Completed`, balance read. Not covered by `check.py` |
| Missing leverage | `ArgumentsRequired`; fixed by `params.leverage` or `defaultLeverage` (same development check) |
| Spot order | `NotSupported` in connector 0.7.1; spot orders exist in the connector since 0.8.x (live validation pending), not re-tested here |

Remaining problems, no fix in the tool's config:

* **`CCXTBroker._submit` swallows EVERY error** (`except:` then `return None`). A refused order (no leverage, no funds, bad
  symbol) looks like "no order": the strategy gets `None`. Log `store.create_order` yourself while testing.
* **Position price is None after a market fill** (`pos.price` None): bt-ccxt-store uses `create_order()['price']`, None for a
  market order. Do not use bt's position/PnL for live accounting: read `fetch_positions` from the exchange.
* **bt-ccxt-store models spot only**: no short side accounting, no margin, no funding, no liquidation. Use it for signal
  generation and simple long/flat perpetual trading; shorts and leverage accounting are your responsibility.
* **Ticks (`TimeFrame.Ticks`)** use `fetch_trades`, not implemented by the connector: impossible.
* The project is unmaintained since 2021 (works on Python 3.12 with `datetime.utcfromtimestamp` deprecation warnings).
* `ohlcv_limit` above 1000 only works through `OuinexCCXTStore` (it pages). Never use the stock feed with a large limit.
* History: usable from 2025-12-01, so backtests cover only the months since then. The candle feed has holes (BTC: a gap of a few days): bt just continues across them. Earlier candles are returned by the endpoint (to 2020) but are not
  exchange history; do not use them.

## 6. Recommended way

Perpetuals only (`BASE/USD:USD`), `currency='USD'`, `OuinexCCXTStore` with `volume_fill=nan`, explicit `leverage` in every
order, `ohlcv_limit` large with the paging store, `fromdate >= 2025-12-01`, price-only indicators. For live trading prefer
Freqtrade (see the connector) over bt-ccxt-store: its broker is spot-shaped and hides errors.
