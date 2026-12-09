# vectorbt + Ouinex

vectorbt only CONSUMES candles (`vbt.CCXTData`). It has no broker: no orders, no keys, no leverage. What matters is
getting clean OHLCV out of the connector.

Published and maintained by Ouinex. Not affiliated with, endorsed by or supported by vectorbt.

Written for: vectorbt 1.0.0, ccxt 4.5.90, Python 3.12. This guide was last fully run with ccxt-ouinex 0.7.1; the commands below install
`ccxt-ouinex==0.9.4`, so **run `python check.py` to confirm your setup**. `check.py` checks the public-market-data path on your machine (no key, no order).

## 1. How vectorbt reaches the exchange

`vbt.CCXTData.download_symbol(symbol, exchange="binance", config=None, timeframe="1d", start, end, limit=500, ...)`
(`vectorbt/data/custom.py`):

* `exchange` is a string id resolved with `getattr(ccxt, exchange)` or an exchange OBJECT. Any id that `ccxt` exposes works:
  there is no whitelist. `ccxt_ouinex_autoload.pth` registers `ccxt.ouinex` when `ccxt` is imported, so `exchange="ouinex"` just works.
* SYNCHRONOUS ccxt only (`ccxt`, not `ccxt.async_support`). Spot or futures: whatever symbol you pass; vectorbt does not care.
* No pinned ccxt version (`ccxt>=4.0.14` is only in the `full-no-talib` extra), so our `ccxt>=4.5` is compatible.
* It checks `exchange.has["fetchOHLCV"]` and `timeframe in exchange.timeframes`, then pages with `fetch_ohlcv(symbol, since=..., limit=...)`
  moving `since` to the last bar received; it stops at the first page with no new bar.
* The frame has columns `Open High Low Close Volume` (capitalised), index = bar open time, UTC. `Volume` is cast with `astype(float)`.

## 2. Install

```bash
uv venv --python 3.12 .venv && . .venv/bin/activate
uv pip install --only-binary :all: -r requirements.txt     # Intel Mac: avoids the llvmlite source build
uv pip install "ccxt-ouinex==0.9.4"
python check.py                                            # public-data checks, exit 0 = all passed
python example.py                                          # 90 days of 1h BTC/USD:USD + SMA cross backtest
```

## 3. Use

```python
import vectorbt as vbt
data = vbt.CCXTData.download("BTC/USD:USD", exchange="ouinex", timeframe="1h", limit=10000,
                             start="90 days ago UTC", end="now UTC", show_progress=False)
close = data.get("Close")
pf = vbt.Portfolio.from_signals(close, entries, exits, init_cash=10_000, fees=0.0005, freq="1h")  # 0.0005 is a placeholder: set your account's fee rate
```

Extra connector options go through `config` (only when you pass a string id): `config={"options": {...}, "enableRateLimit": True}`.

## 4. What works (shown by `check.py`)

| Item | Result |
|---|---|
| `load_markets` | works, the swaps are listed |
| 90 days of 1h `BTC/USD:USD` | about 2,000 bars in several pages of 1000, ascending, no duplicates |
| MA-cross `Portfolio.from_signals` on Ouinex closes | runs, trades are counted |
| ATR (uses H, L, C) | works |

**Seen during development (not checked by `check.py`)**: 1d candles from 2025-12-01 and 1h gold candles over 60 days loaded fine; a small `limit` on a CFD such as `XAU/USD:USD` (gold, indices) returns far fewer bars than requested, because vectorbt stops at the first window with no bar (the first weekend).

## 5. What does not, and what to do

* **Volume is None.** `astype(float)` turns it into a column of NaN: no crash. But vbt volume indicators do NOT warn:
  `vbt.OBV.run(close, volume)` returns a flat 0 line (identical with NaN and with 0). Do not use volume indicators on Ouinex data.
* **Use `limit=10000`.** The connector serves up to 10000 bars per call by default (`options.fetchOHLCVMaxLimit`; the platform honours more). vbt's default is 500: more requests, still correct on 24/7 markets.
  Keep 10000 (see the note under section 4 for the small-limit case on a CFD).
* **Venue feed holes.** The candles of `BTC/USD:USD` have a hole of a few days. The backtest
  simply jumps over it. `df.asfreq("1h")` shows holes; decide whether to ffill or to cut the range.
* **History.** The platform went live 2025-12-01: treat 2025-12-01 as the start of usable history, so a backtest covers only the
  months since then. The candle endpoint does answer for earlier dates (daily bars back to 2020 were returned),
  but those are not exchange history: do not train or claim anything on them. Pass `start="2025-12-01"` explicitly.
* **No funding, no leverage, no liquidation** in vectorbt: perpetual funding (hourly, signed) is not in the candles. A
  leveraged perpetual backtest here is a spot-like approximation.
* **Spot orders / private data**: not relevant (no broker), spot CANDLES are public: `BTC/USD` works as well as `BTC/USD:USD`.
* Request volume: 90 days of 1h is 3 requests; 90 days of 1m would be ~130 requests. The connector paces itself at 4 requests a second by default (its own pace, not a platform limit); the platform protects itself against bursts (`RateLimitExceeded`); whether it counts per key is not verified.
* vectorbt 1.0.0 needs `plotly<6` (import error otherwise).

## 6. Recommended way

Perpetual symbols (`BASE/USD:USD`), `timeframe` from `1m 5m 10m 15m 30m 1h 4h 8h 1d 1w 1M`, `limit=10000`, `start >= 2025-12-01`,
price-only strategies (no volume filter), fees set by hand (the 0.0005 of the examples is a placeholder: use your account's rate). For volume: see the connector change #2 in the top README.
