# Passivbot on Ouinex

New here? Start with [QUICKSTART.md](QUICKSTART.md).

Published and maintained by Ouinex. Not affiliated with, endorsed by or supported by the Passivbot project.

An exchange class, a wiring patch and a few helper scripts to run **Passivbot v8** on the Ouinex perpetuals through the [`ccxt-ouinex`](https://github.com/ouinex/ccxt-ouinex) connector. Provided as is, without warranty (MIT licence). You alone are responsible for every order a bot sends.

Passivbot checkout the patch was made for: `enarjord/passivbot` @ `772abadc10a5bbf258a84aa8209a9084699fa1bd` (`8.2.0.dev0`; Python 3.12 or 3.14, ccxt 4.5.66, Rust toolchain for the backtester).

## 1. Tested level, in one table

| Item | Status |
|---|---|
| Ouinex class written to the supported-connector standard of Passivbot (not its generic mode) | done |
| One-way positions (long OR short per coin), `hedge_mode=false` | works; in a backtest no coin ever held both sides |
| Two sub-wallets = two instances (long-only on A, short-only on B) | works in a backtest, **not validated live** |
| Public candles into Passivbot's candle store, backtests on Ouinex candles | works (BTC, ETH, SOL; CFDs through the downloader of this folder) |
| Offline tests of the class (stubbed client, no network) | 38 of 40 pass **without** Passivbot's compiled Rust extension; the 2 others need it, and the earlier full run with the extension built passed. The tests are not published: they stay with the maintainers |
| Live trading | **one short, supervised run on a test sub-wallet: one coin, long side only, minimum size.** Entry, close orders, restart with a position open and the stop-the-bot cases were exercised. Nothing beyond that is validated: other coins, shorts, two instances on one key, long unattended runs |

Known limits that matter before you run it live are in section 8 (and the risk of the three shipped live configs in section 4): Passivbot prices some orders at the best bid or ask, and the platform refuses a limit order that is too close to the market.

## 2. How Passivbot v8 takes an exchange (read from its source)

* `src/exchanges/<venue>.py` holds a `CCXTBot` subclass (generic base `src/exchanges/ccxt_bot.py`). Hooks are `_do_*`, `_normalize_*`, `_build_*`, `can_*`.
* **Wiring**, none of it automatic: a branch in `setup_bot()` (`passivbot.py`), `EXCHANGE_BOT_CLASSES` and `_build_fetcher_for_bot()` (`fill_events_manager.py`), `get_bot_class()` (`ccxt_contracts.py`), an entry in `broker_codes.hjson` (`null` is allowed; a missing entry is a hard `KeyError`), `get_quote()` (`utils.py`), `ORDER_CHURN_GATE_SUPPORTED_EXCHANGES`.
* **Supported production connectors**: a connector-specific bot class **and** a connector-specific fill fetcher (realized PnL, unstuck accounting and the equity hard-stop replay need real fills). Other venues run through the generic `CCXTBot`, outside that boundary.
* **WebSocket**: `create_ccxt_sessions()` builds a `ccxt.pro.<id>` client when `ws_enabled`. The Python connector has no `ccxt.pro` class, so `ws_enabled = False`: order updates are REST polling. This is a supported mode of the base class.
* **Position mode**: `Passivbot.hedge_mode` is an exchange capability. The effective mode is `live.hedge_mode AND capability`. `live.hedge_mode=false` is also the v8 schema default.
* **Order tracking**: Passivbot stamps every order with a `custom_id` that embeds an order-type marker. Reconciliation, ownership ("is this order mine, or manual?") and fill classification read it back from the exchange. The strict reconciler path also requires, per open order: an exchange order id, a remaining quantity, a **price**, a position side and a close-only boolean.
* **Backtests**: `backtest.exchanges: [...]` downloads 1m candles through the ccxt client, or reads `backtest.ohlcv_source_dir`. Market metadata (steps, min qty, leverage) comes from `load_markets`.

## 3. What the Ouinex class does, and why

| Passivbot need | Ouinex fact | Choice |
|---|---|---|
| hedge capability | one position per instrument and per wallet, an opposite order reduces it | `hedge_mode = False` |
| websocket | no Python `ccxt.pro` class | `ws_enabled = False`, REST polling |
| `set_leverage`, position mode, margin mode | none; leverage is a parameter of each order, cross per wallet | both config hooks are no-ops; every order carries `leverage` |
| leverage value | the platform rejects an order whose leverage differs from the open position's | `live.leverage` capped at the instrument max, **or the position's own leverage when one is open** |
| reduce-only | emulated by the connector (capped at the position, never flips) | `reduceOnly=True` sent on Passivbot's close orders |
| `positionSide`, `clientOrderId`, `postOnly`, `timeInForce` | ignored by the connector | not sent; `time_in_force: post_only` logs a warning (not enforced) |
| quote / balance | `BASE/USD:USD`, balance under `USD` | `quote = "USD"` (patched into `get_quote`) |
| candle volume | `None` | `AsyncOuinex.fetch_ohlcv` turns `None` into `0.0` (Passivbot drops every row whose volume is not a float) |
| min cost | not published | Passivbot's fallback |
| open-order price | `None` for a resting limit after a process restart | restored from the registry (below) |
| client order id | none on derivatives | persisted registry (below) |
| fills | one emulated trade per executed order, no realized PnL | `OuinexFetcher` (below) |
| wallets | `options.walletId` (name or id) | read from the `api-keys.json` entry; `all` refused; one INFO line at start-up if the wallet is MAIN |

### No client order id: how Passivbot's order tracking copes

Passivbot sends a `custom_id`; the connector drops it; the platform never returns it. Left alone, every resting order would look **manual** (no marker) and a restart would find resting limits with **no price**, which Passivbot's strict snapshot rejects ("malformed open order").

`OuinexOrderRegistry` is a small JSON file `caches/ouinex/order_registry_<user>.json` (atomic writes, no secret, bounded to 5 000 entries / 45 days):

* after each successful `create_order`: `order id -> {custom_id, price, position side, close-only flag, symbol}`;
* `_normalize_open_orders` re-attaches `clientOrderId`, `price`, `position_side` and the close-only flag, so Passivbot sees its own orders with their markers, across restarts;
* an order **not** in the registry (manual, or registry lost) gets its semantics from one-way netting (opposite to the position = close, otherwise entry), no marker, so Passivbot treats it as manual and never cancels it as its own;
* an unregistered **limit order with no price** cannot be reconciled and is never invented: by default the bot stops with `FatalBotException` listing the ids; with `"cancel_orphan_orders": true` in that user's `api-keys.json` entry the class cancels them at start. That is the only write the class ever initiates on its own, and it is opt-in.

A network cut during `create_order` (order sent, no answer) stays the connector's job: it never resends and reconciles by instrument, side and quantity. The registry only learns of an order once `create_order` returns its id.

### Fills and realized PnL (`ouinex_fill_events.py`)

The platform has no trades endpoint and no PnL per order; `ccxt-ouinex` emulates one trade per executed order. `OuinexFetcher` builds Passivbot fill events and computes the realized PnL itself by replaying the wallet's orders through an average-cost inventory (one-way netting, per instrument):

* persisted in `caches/ouinex/pnl_ledger_<user>.json` so an incremental refresh keeps the entry price of a position opened earlier; the first run replays from the platform go-live (2025-12-01);
* a partially filled order is applied as a delta (cumulative executed quantity minus what was applied), event id `<order>+<cumulative>`;
* a flip is booked on the side that was closed, the remainder reopens at the fill price;
* PnL excludes fees (reported in `fees`) and funding (accumulated on the position and settled at close; not visible per fill);
* `pb_order_type` comes from the registry; a fill from an unregistered order is `unknown`.

**History is read in 3-day slices.** The platform can return an incomplete list, with no error, when a history is read over a long period. The connector `ccxt-ouinex` 0.9.1 or later therefore reads every history with `since` in 3-day slices, and Passivbot refuses to start with an older connector (it checks the `history_tiles` marker and says which version is needed). A ledger stored by an earlier version may have been built from incomplete reads. Such a ledger carries no `history_reader` field: at the first start it is copied aside (`pnl_ledger_<user>.json.bak-<UTC timestamp>`, never deleted), the whole history is read again from 2025-12-01 and the ledger is rebuilt with `"history_reader": "tiles-3d"`. The next starts leave it alone.

Limits: the fill price of a limit order is its limit price (the platform returns the order price once filled); partial-fill timing is the order's last update; the exchange position stays the truth, the ledger only feeds PnL accounting.

### Which wallet?

One strategy may run on the main wallet. As soon as there are several strategies, each one runs in its own sub-wallet (free and instant to create in the Ouinex application). The platform keeps one position per instrument and per wallet and nets everything that wallet does into it, so separate strategies on one wallet would share positions, stops, leverage and margin.
Passivbot treats every position on the coins it is configured to trade as its own: do not trade those coins by hand in the same wallet. Hand trading on OTHER coins of the wallet is fine.
Margin and liquidation are shared by the whole wallet. See the [`ccxt-ouinex` README](https://github.com/ouinex/ccxt-ouinex#before-you-send-an-order), section "Before you send an order".

## 4. The hedge-mode question

**Hedge mode is not needed and not available on one wallet.** Passivbot v8 runs with `live.hedge_mode=false` (the default): it never holds a long and a short on the same coin, which is exactly Ouinex's netting.

* **Long only, or short only, per instance**: disable a side with `n_positions: 0` and `total_wallet_exposure_limit: 0` for that side (and an empty coin list for that side under `live`). v8 supports it (`configs/ouinex_live_long.json`, `configs/ouinex_live_short.json`).
* **Both sides on one wallet**: allowed in one-way form (a coin is long or short, never both; different coins can be on different sides).
* **Substitute for hedge mode: two sub-wallets, two instances.** Wallet A runs the long-only config, wallet B the short-only config; each is a separate `passivbot live` process with its own `api-keys.json` user (own `options.walletId`), own config, own caches. The same instrument in two wallets is two separate positions, margin is reserved per wallet, liquidation is per wallet. Passivbot has no notion of "paired" instances; each only sees its own wallet. Consequences: two balances (capital split by you), two request streams (section 8), and **no netting benefit**: both legs consume margin and pay fees.
* The backtester refuses `live.hedge_mode=true` for Ouinex (patched, `build_backtest_payload`): a hedge backtest would hold both sides on one coin, which the platform cannot do.

**WARNING: the risk of `configs/ouinex_live_long.json`, `configs/ouinex_live_short.json` and `configs/ouinex_live_sol_test.json`.** In the three files (read from the files) there is **no hard stop** (`hsl.enabled: false`, for `bot.long`, `bot.short` and `bot.hsl`); the strategy **adds to losing positions** (`trailing_martingale`, `entry.double_down_factor` 0.73); and `live.max_realized_loss_pct` is 1.0, which means **no limit on realized loss**. The only bound on the risk is `total_wallet_exposure_limit`:

* `ouinex_live_long.json` / `ouinex_live_short.json`: 0.5 on the active side (two coins, `n_positions` 2), 0 on the other, `live.leverage` 5, `unstuck` enabled (`loss_allowance_pct` 0.001001), first entry `initial_qty_pct` 0.0276;
* `ouinex_live_sol_test.json`: 0.38 on the long side (one coin, `n_positions` 1), 0 on the short side, `live.leverage` 3, `unstuck` **disabled** on the long side, first entry `initial_qty_pct` 0.35. Passivbot sizes the first entry from the balance, the coin's exposure limit and `initial_qty_pct`: with these values the first SOL order is about 13 % of the wallet balance, against about 1 % per coin in the two other files. On a small balance the instrument's minimum order size takes over and the first entry is larger. This file is not the smallest one: it is the one with one coin and one side.

A position that keeps moving against the bot is held and increased, not cut: you can lose most of the wallet. Use these files only on a dedicated sub-wallet funded with an amount you can afford to lose, supervised, after reading Passivbot's own documentation of these settings. `ouinex_live_sol_test.json` trades one coin on one side (SOL only, long side only, `live.leverage` 3, `total_wallet_exposure_limit` 0.38 on the long side and 0 on the short side) but it has the same three properties: no hard stop (`hsl.enabled: false`), it adds to losing positions (`double_down_factor` 0.73), and realized loss is not limited (`max_realized_loss_pct` 1.0). Its `unstuck` block is `enabled: false` on the long side (the active one) and `true` on the short side (switched off by `n_positions: 0`). One coin and one side do not cap the loss. They are examples to read, not a recommended setup.

## 5. Install

```bash
# 1. Passivbot (Python 3.12 or 3.14 only; Rust toolchain for the backtester)
git clone https://github.com/enarjord/passivbot.git ~/passivbot && cd ~/passivbot
git checkout 772abadc10a5bbf258a84aa8209a9084699fa1bd
python3.14 -m venv venv && . venv/bin/activate
pip install -e ".[full]"
# the pip build does not stamp the Rust extension; the backtester requires the stamp:
PYTHONPATH=src python -c "from rust_utils import source_fingerprint, stamp_compiled_extensions, sync_installed_extension_into_src as s; s(); stamp_compiled_extensions(source_fingerprint())"

# 2. the Ouinex connector (auto-registers ccxt.ouinex / ccxt.async_support.ouinex)
pip install "ccxt-ouinex==0.9.4"

# 3. this folder: copies the class files and applies the wiring patch (idempotent)
python /path/to/ouinex-integrations/passivbot/scripts/install.py ~/passivbot
```

Passivbot asserts `ccxt==4.5.66` at import and pins `websockets==12.0`: install Passivbot first, then the connector (its range `ccxt>=4.5.66,<4.6`, `websockets>=12` accepts both pins, so a plain pip install leaves them alone).

What the wiring patch changes in Passivbot (10 files, about 50 lines): the `setup_bot` branch, the fill-fetcher factory and bot-class registry, `ccxt_contracts.get_bot_class`, `broker_codes.hjson` (`ouinex: null`, no broker agreement), `get_quote("ouinex") = "USD"`, `load_ccxt_instance` uses `AsyncOuinex`, first-timestamp discovery for Ouinex (`since=2025-12-01`, the default `since=1` returns nothing on this platform), 1-2 minute feed holes treated as tradable flat candles (as Passivbot already does for stock-perp source dirs), the one-way backtest guard, and `ouinex` in the churn-gate connector set (and the test that pins that set).

## 6. Backtest steps

```bash
. ~/passivbot/venv/bin/activate
# a) a four-scenario check (downloads public candles through the connector; no key)
python /path/to/ouinex-integrations/passivbot/scripts/run_backtests.py --workdir /tmp/pb_ouinex_bt --days 60 --coins BTC,ETH

# b) your own config: start from configs/ouinex_backtest.json
passivbot backtest /path/to/ouinex-integrations/passivbot/configs/ouinex_backtest.json -dp
```

Config points that matter on this platform (all set in `configs/ouinex_backtest.json`):

* `backtest.exchanges: ["ouinex"]`, `live.hedge_mode: false`;
* **no volume**: `backtest.volume_normalization: false`, forager `volume` weight `0`, `volume_drop_pct: 0`;
* **fees**: the rate your account pays depends on its fee group and level; the official schedule is on https://ouinex.com/en/fees. Passivbot needs the rates set by hand: `maker_fee_override` / `taker_fee_override` are required (the backtest stops with "missing taker fee" otherwise). The values in the example are assumptions: replace them with the rates of your own account;
* `btc_collateral_cap: 0` (margin is USDT, not BTC);
* history starts on 2025-12-01 (earlier dates return nothing usable);
* funding is not simulated (no public funding history).

Data notes: the 1m candles of BTC, ETH and SOL are available, with a few 1-2 minute holes in older months. Passivbot normally keeps only the longest gap-free run; the patch lets it fill the holes with flat candles. **CFDs** (gold, indices, stocks) return no bar while their market is closed, and Passivbot's candle manager reads an empty page as the end of data; use `scripts/download_ouinex_candles.py --fill-closed` and `backtest.ohlcv_source_dir` for them. Prefer crypto `perpetual` markets for first tests.

## 7. Offline tests

The offline tests of the class (stubbed client, no network) are not part of this repository. What they cover: class registry and `setup_bot` wiring, a REST-only one-way instance, `walletId='all'` refused, candle volume `None -> 0.0`, market metadata, order parameters, the identity registry across a restart, orphan handling, unregistered-order semantics under one-way netting, the strict reconciler snapshot, two instances not sharing state, ledger arithmetic (long, short, flip, persistence), the fetcher (PnL, `pb_order_type`, first run vs incremental, partial fills as deltas), complete history through a slicing stub, and the refusal of a connector without the `history_tiles` marker.

`scripts/public_smoke.py` is a check you can run yourself: it loads the public markets through the class, keeps the `BASE/USD:USD` linear swaps, derives steps and leverage, reads tickers and candles and builds an order parameter set. It uses public data only (a dummy `api-keys.json` entry is created in a temporary folder; the credentials are never sent). Run it from a Passivbot checkout with the Ouinex files installed.

## 8. What works, what does not

**Works (offline or on public data)**: market loading and filtering; per-market steps, min qty, max leverage; tickers (best bid/ask only); 1m candles; backtests; order parameter construction; order ownership across restarts through the registry; the strict reconciler contract; realized-PnL fills.

**Does not work / limits**

* **No client order id, no websocket**: orders are polled; freshness is bounded by `execution_delay_seconds`.
* **Request pacing.** The connector paces itself at 4 requests a second by default (its own pace, not a platform limit). The platform protects itself against bursts (`RateLimitExceeded`); whether it counts per key is not verified, so budget as if the bots on one key shared it, and keep few pairs. Passivbot reads the account at every cycle, so **do not run two instances on one key**: use one key (and one wallet) per bot. `execution_delay_seconds` above about 8 stops all order submission: Passivbot refuses to submit a plan whose account reads (balance, positions, open orders) are more than 10 s old, so the request rate cannot be lowered that way. The configs use `execution_delay_seconds: 7`, `max_concurrent_api_requests: 1`.
* **Minimum distance from the market.** The platform refuses a limit order closer than a number of ticks (per instrument) to the market (`PRICE_TOO_CLOSE_TO_MARKET`, an `InvalidOrder` in the connector: nothing is executed). Passivbot prices some orders AT the bid or ask: with `retracement_base_pct` 0 a close is `max(ask, position price x (1 + threshold))` (`passivbot-rust/src/closes.rs`), so once the market is past the threshold the close is placed at the ask; with `ema_gate_mode` `disabled` (the SOL example config) the initial entry is placed at the bid (`passivbot-rust/src/entries.rs`). The number of ticks is not published. Whenever the instrument's minimum distance is wider than the spread between the best bid and the best ask, such an order is refused: an entry priced at the bid is refused at every cycle (its price follows the bid), and a close priced at the ask is refused until the market has moved back by more than the minimum distance, which is the normal case of a profit-taking close in a fast move. No config parameter was found that moves these orders away from the bid or ask. Passivbot keeps no memory of a refusal: the order is planned again every cycle, each refusal costs a create request plus the re-read of balance, positions and open orders that follows every write, and each refused cycle counts as one write error. After enough errors within the hour Passivbot restarts the bot, and after more than `max_n_restarts_per_day` restarts in 24 hours it stops. That cadence is deduced from the code, not observed. **In practice, expect this class to be refused on any instrument whose minimum distance is wider than its spread**, and run it only on a test sub-wallet at the smallest size until you have seen how it behaves on your instrument.
* **Resting close orders are not reduce-only on the platform.** The connector caps `reduceOnly` at placement only. A close limit left on the book after the position is gone by other means (a market close, a manual close, another close order) would **open** a position in the opposite direction if it fills before Passivbot cancels it (next cycles). With the bot running, the orphan order is cancelled a few loop cycles after the position disappears (the window scales with `execution_delay_seconds`). With the bot stopped, a resting close order **stays on the book for ever**. Operational rule: **when you stop the bot, cancel its orders by id (never cancel-all, the wallet may hold others), and never close the position by hand while the bot runs.**
* **Post-only is not enforced**; fees are set by hand (see the fees point in section 6); funding is not in fills or backtests; no liquidation price.
* **Fill detail**: one emulated trade per order, price = order price; realized PnL is computed, not reported.
* **Volume features** (forager volume score, volume filters, normalisation) are unusable.
* **CFD markets** (stocks, indices, metals): closed-session gaps, whole-unit lots (gold: 1 oz minimum) and instruments the connector marks non-linear are poor first candidates.
* **Sub-wallets are created in the Ouinex application**; one wallet = one process; the connector needs the wallet-read permission to resolve a wallet by name, otherwise use the id.
* **The hourly volatility EMA span must be covered by clean history.** A very long span (for example 70 days) meets the holes of the candle feed and the strategy stays "unavailable" with no order and no error, even for a disabled side. A span of 600 hours worked.

### Products quoted in another currency

Some Ouinex perpetuals are quoted in a currency other than the settlement currency (USD): the European and Asian indices, some single stocks and the forex crosses. **Passivbot does not trade them with this class**: the class is `self.quote = "USD"` and Passivbot only keeps `BASE/USD:USD` linear swaps. Passivbot sizes its orders in coins from a balance in the quote currency, so a EUR-priced coin would be sized as if one EUR were one USD; making Passivbot convert is a change of its core, not of this connector. Use the [Freqtrade adapter](https://github.com/ouinex/ccxt-ouinex) or the [TradingView executor](https://github.com/ouinex/ouinex-bridge) of the connector for these products.

## 9. What a live validation on a test account must check

Supervised, smallest sizes, a dedicated sub-wallet funded with an amount you can lose, key without withdrawal rights. Passivbot's own rule applies: authenticated actions only with your explicit decision.

1. `passivbot live` starts: wallet resolved, balance read equals the wallet's, no `malformed open order` error, no fatal at start.
2. One entry limit rests: registry file written; **kill the process and restart**: the order is read back with its price and marker, not re-created, not cancelled as foreign, no duplicate.
3. Registry deleted while an order rests: the bot stops with the orphan message (default), or cancels it with `cancel_orphan_orders: true`.
4. Entry fills, then the close grid rests: `reduceOnly` accepted; see section 8 for what happens to a close limit when the position disappears.
5. Adding to an open position with another `live.leverage`: confirm the platform's "leverage mismatch" and that the position's own leverage is reused.
6. Fill events: realized PnL of a full cycle matches the platform's closed-position PnL (before funding) within fees; a partial fill of a resting order produces a delta event, not a duplicate.
7. Request budget: count requests per minute for one instance, then two instances on one key; check no `RateLimitExceeded` appears.
8. Two-wallet pattern: long-only on A, short-only on B, same coin: two positions, two margins.
9. Network cut during `create_order` (disconnect for a few seconds): no resend, recovered or surfaced as an error.
10. Stop the bot with an open position: restart cleanly, positions and orders consistent.

Items 3, 5, 6 (against the platform's own figure), 7 (two instances), 8 and 9 have **not** been covered by the supervised run mentioned in section 1.

## 10. Generic `CCXTBot` mode with Ouinex, without this class

Run on an unpatched checkout with public data and dummy credentials:

1. `setup_bot` fails at once: `KeyError: broker code registry has no entry for exchange 'ouinex'` (add `ouinex: null` to `broker_codes.hjson`);
2. then `AttributeError: module 'ccxt.pro' has no attribute 'ouinex'` (the generic bot builds a websocket client);
3. with both workarounds it starts as a `CCXTBot` with **quote USDT and `hedge_mode = True`**: no eligible market (Ouinex symbols are `BASE/USD:USD`), the balance read fails, the exchange would be told to hedge;
4. open orders have `position_side = "both"`, no price after a restart, no marker: rejected or treated as manual;
5. live fill events: `ValueError: Unsupported exchange 'ouinex' for live fill events`, so realized PnL, unstuck accounting and the equity hard stop cannot run;
6. backtests: first-timestamp discovery (`since=1`) returns nothing, candles with volume `None` are all dropped, no fee data.

So the generic mode does not reach a first order. The dedicated class is the minimum.

## 11. Connector changes that would help

1. **Order identity in the connector**: keep the price and an optional client tag per order id in a persisted store, or have the platform store a client order id. Today every consumer re-implements the registry done here.
2. **Real trade and PnL data**: a per-fill list (price, quantity, fee, realized PnL). It would remove the replayed ledger and the delta heuristics.
3. **Reduce-only on resting orders**: a server-side flag, or a connector guard. It would remove the flip risk of section 8.
4. **A Python `ccxt.pro`-style class** (`watch_orders`, optionally `watch_positions`): lower latency and far fewer requests (the connector paces itself at 4 requests a second by default; the platform protects itself against bursts and whether it counts per key is not verified).
5. **Candle volume and `last`**: publish a volume and a last price in tickers; an option to fill empty minutes with flat candles; CFD paging that skips closed windows instead of returning an empty page.
6. **Fees through the API** (`maker`/`taker` per fee group; the schedule is on https://ouinex.com/en/fees) and a **public funding history**, so backtests need no hand-set fees and can include funding.

## 12. Files

| Path | Role |
|---|---|
| `src/exchanges/ouinex.py` | `OuinexBot`, `AsyncOuinex`, `OuinexOrderRegistry` |
| `src/exchanges/ouinex_fill_events.py` | `OuinexFetcher`, `PnlLedger` |
| `patches/0001-wire-ouinex-into-passivbot.patch` | wiring into Passivbot (base commit above) |
| `scripts/install.py` | copy and apply, idempotent, `--check` |
| `scripts/run_backtests.py` | four-scenario backtest check (public data) |
| `scripts/download_ouinex_candles.py` | public candles into `ohlcv_source_dir`, `--fill-closed` for CFDs |
| `scripts/public_smoke.py` | the class against the public API (no key) |
| `configs/ouinex_live_sol_test.json` | **WARNING: one coin and one side (SOL only, long side only, leverage 3, `total_wallet_exposure_limit` 0.38), but a larger first entry than the two other files (`initial_qty_pct` 0.35, about 13 % of the balance), `unstuck` disabled, no hard stop (`hsl.enabled: false`), adds to losing positions (`double_down_factor` 0.73), no realized-loss limit (`max_realized_loss_pct` 1.0): see section 4. Supervised, on a dedicated sub-wallet, with an amount you can afford to lose.** |
| `configs/ouinex_backtest.json` | example backtest config (no secret). The fee rates in the configs (`maker_fee_override`, `taker_fee_override`) are placeholders: set your account's rates. |
| `configs/ouinex_live_long.json`, `configs/ouinex_live_short.json` | **WARNING: real orders, leverage 5, up to half of the wallet exposed (`total_wallet_exposure_limit` 0.5), two coins, no hard stop (`hsl.enabled: false`), adds to losing positions (`double_down_factor` 0.73), no realized-loss limit (`max_realized_loss_pct` 1.0): see section 4. Never unsupervised, never on the main wallet. `ouinex_live_sol_test.json` trades one coin on one side, with a larger first entry and the same risk settings.** No secret inside |
| `api-keys.json.example` | two users, two wallets (placeholders only) |

Not published: the offline tests, the scripts that drove the supervised live run (they placed real orders) and the raw outputs of the checks. To go live, run Passivbot itself as in the quick start.

Never put a key in this folder: `api-keys.json` stays in the Passivbot checkout.

## Licence

MIT, (c) 2026 Ouinex (see the `LICENSE` file at the root of this repository). Passivbot itself is released into the public domain (The Unlicense).
