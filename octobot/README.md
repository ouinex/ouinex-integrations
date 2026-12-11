# OctoBot x Ouinex

New here? Start with [QUICKSTART.md](QUICKSTART.md).

Published and maintained by Ouinex. Not affiliated with, endorsed by or supported by OctoBot or Drakkar-Software.

An OctoBot add-on (a "tentacle") to run **OctoBot** on the Ouinex perpetuals through the [`ccxt-ouinex`](https://github.com/ouinex/ccxt-ouinex) connector. Provided as is, without warranty, under the LGPL-3.0-or-later (see the Licence section). You alone are responsible for every order a bot sends.

## Tested level

* **Offline tests of the tentacle**: 9 pass, with `octobot-trading` 2.5.13 (they needed a few dependencies that package does not declare: `jsonschema`, `aiosqlite`, `psutil`, `jinja2`, `pyyaml`, `aioboto3`). The tests are not published: they stay with the maintainers.
* **OctoBot's simulator on public data (no key, no order)**: OctoBot 3.0.0-beta3 (from source) and OctoBot 2.1.1 (from PyPI), Python 3.13: the exchange is found with no OctoBot patch, the markets load, `BTC/USD:USD` candles load, futures mode starts, simulated trades run without errors from Ouinex.
* **Live**: **one short supervised run on a test sub-wallet** (one perpetual, one minimum-size DCA buy, OctoBot 3.0.0-beta3 from source, REST polling). The first two runs exposed bugs of the tentacle, fixed since; the last one entered, rested a take-profit order and closed through it. Everything else is **not validated**: limit entries, several pairs, the short side, spot, a restart of OctoBot with a position open, partial fills, funding, long runs, trading modes other than DCA.
* **Known limits** are in section 6, in particular: OctoBot's stop loss is local only; the platform refuses a limit order too close to the market, and what OctoBot does after a refused take profit has **not** been verified.

## 1. How OctoBot selects an exchange (read from the source)

* Exchange id = the key of `exchanges` in the profile (`user/profiles/<id>/profile.json`), e.g. `"ouinex"`. The connector class is `getattr(ccxt.async_support, "ouinex")` (`ccxt_client_util.ccxt_exchange_class_factory`). The connector's `.pth` auto-registration puts it there: **no OctoBot patch**.
* A dedicated tentacle (`Trading/Exchange/<id>`, a `RestExchange` subclass) is optional, **but without one OctoBot only allows `spot`** (`exchange_util.get_supported_exchange_types` falls back to `[SPOT]`, `exchange_builder._ensure_exchange_compatibility` raises).
* Futures are enabled per exchange with `"exchange-type": "future"` in the profile. There is **no futures whitelist**: the only list is `DEFAULT_FUTURE_EXCHANGES` (default type for the UI), plus `TESTED_EXCHANGES` / `SIMULATOR_TESTED_EXCHANGES` (display only).
* REST only works: OctoBot imports `ccxt.pro`, but a generic exchange without a websocket tentacle polls over REST. No ccxt Pro class is needed.
* Candles: OctoBot needs OHLCV (any history length it asks, 1h/4h/1d for the default profiles) and a ticker or the last candle. It does not need volume to be non-zero, but it needs it to be a number (see section 5).

## 2. The ccxt pin

| OctoBot | ccxt it brings | The connector's `ccxt>=4.5` |
|---|---|---|
| 3.0.0-beta3 source (`packages/trading/requirements.txt`) | `octobot-ccxt==0.0.14`: a **repackaged ccxt fork that installs the module `ccxt`** | no conflict **only with `--no-deps`**: a plain `pip install ccxt-ouinex` resolves `ccxt>=4.5` against a distribution called `ccxt`, finds none, and installs the real ccxt over the fork's files |
| octobot-trading 2.5.13 (PyPI library) | `ccxt==4.5.28` exact | compatible |
| OctoBot 2.1.1 (PyPI app) | `ccxt==4.5.44` | compatible |

## 3. Install (fresh environment)

```bash
# OctoBot 3.0.0-beta3 from source (Python >= 3.13)
git clone --depth 1 --branch 3.0.0-beta3 https://github.com/Drakkar-Software/OctoBot.git && cd OctoBot
uv venv -p 3.13 .venv
# the monorepo has no single requirements file: install every package's
: > /tmp/octobot_req.txt
for p in agents async_channel backtesting binary commons copy evaluators flow node protocol services sync tentacles_manager trading; do
  for f in requirements.txt full_requirements.txt; do [ -f packages/$p/$f ] && echo "-r $PWD/packages/$p/$f" >> /tmp/octobot_req.txt; done; done
printf -- "-r $PWD/requirements.txt\n-r $PWD/full_requirements.txt\n" >> /tmp/octobot_req.txt
echo "cython>=3.1" > /tmp/octobot_overrides.txt    # an override replaces OctoBot's cython==0.29.32 pin: see section 6
uv pip install --python .venv/bin/python -r /tmp/octobot_req.txt --override /tmp/octobot_overrides.txt
# PYTHONPATH of the monorepo (absolute paths, run from the OctoBot folder; needed by the last three commands of this block)
export PYTHONPATH="$PWD:$PWD/packages/agents:$PWD/packages/async_channel:$PWD/packages/backtesting:$PWD/packages/binary:$PWD/packages/commons:$PWD/packages/copy:$PWD/packages/evaluators:$PWD/packages/flow:$PWD/packages/node:$PWD/packages/protocol:$PWD/packages/services:$PWD/packages/sync:$PWD/packages/tentacles:$PWD/packages/tentacles_manager:$PWD/packages/trading"
uv pip install --python .venv/bin/python --no-deps "ccxt-ouinex==0.9.4"   # --no-deps is REQUIRED (section 2)
uv pip install --python .venv/bin/python websockets pytest pytest-asyncio
# default tentacles (this builds OctoBot's web interface: needs Node.js 24 with npm, see the quick start), then ours
.venv/bin/python start.py tentacles -p tentacles_default_export.zip -d packages/tentacles
ALLOW_UNSIGNED_TENTACLES=true .venv/bin/python start.py tentacles -i --all --location output/any_platform.zip
sh /path/to/ouinex-integrations/octobot/scripts/install_tentacle.sh "$PWD" .venv/bin/python
```

OctoBot 2.1.1 (PyPI): `uv pip install --prerelease=allow octobot==2.1.1 "ccxt-ouinex==0.9.4" "starfish-protocol<2"` (the last pin works around a broken transitive `starfish-protocol` 3.0.0a72 import at start), `OctoBot tentacles --install --all`, then the same tentacle via `OctoBot tentacles -p x.zip -d <copy of tentacles/>` and `OctoBot tentacles -i --all --location <zip>` (what `install_tentacle.sh` does for source trees).

## 4. Config and simulator run

* `config/ouinex_sim_profile.json` -> `user/profiles/ouinex_sim/profile.json` (copy a stock profile folder such as `daily_trading` for the `tentacles_config.json`, then set `"Ouinex": true` under `Trading`). `user/config.json`: `"profile": "ouinex_sim"`, `"accepted_terms": true`.
* Run without web UI (no port bound): `python start.py --standalone -nw -nt` (source) / `OctoBot -nw -nt` (2.1.1).
* The profile is simulator only (`trader-simulator` enabled, `trader` disabled). **Never add keys to a repository file.**
* Public-data check inside the OctoBot environment: `python scripts/check_octobot_sees_ouinex.py` (no key, no order, one line per check, all `OK` expected). Run it from this folder.

## 5. What the tentacle does (and why)

`tentacles/Trading/Exchange/ouinex/`, packed and installed with OctoBot's own tentacle manager.

| Platform quirk | OctoBot behaviour without the tentacle | Tentacle |
|---|---|---|
| futures only | `ouinex does not support future trading. Supported exchange types are ['spot']` | `get_supported_exchange_types() = [FUTURE]` |
| OHLCV volume is `None` | `float() argument must be ... not 'NoneType'`: the **whole candle list is dropped, every timeframe, forever** | adapter sets volume to `0.0` |
| no public trade tape | ERROR + stack trace at start from the recent-trades poller | `get_recent_trades` returns `[]`, no request |
| funding rate not supported | WARNING `not supporting funding rate updates`, harmless | nothing (left visible) |
| futures contract (leverage, margin, position mode) unreadable | `SOL/USD:USD future contract doesn't exist, fetching it...` on EVERY order while no position is open (the stock RestExchange falls back on open positions) | `get_symbol_leverage` (connector's emulated value, else 1), `get_margin_type` = cross, `get_position_mode` = one-way, `get_contract_type` = linear perpetual, `set_symbol_position_mode` no-op |
| no `fetch_position` | ERROR `NotImplementedError` in OctoBot's position refresh after the first fill | `get_position` built from the positions list |
| sub-wallet / connector options | n/a | `exchanges.ouinex.options` of `config.json` (e.g. `walletId`, `defaultLeverage`), overridden by the environment variable `OUINEX_WALLET_ID` |
| leverage per order, reduce-only emulated, request pacing | n/a | nothing: handled inside the connector |

`SPOT` is deliberately not declared: spot orders exist in the connector and are not live-validated.

### Which wallet?

One strategy may run on the main wallet. As soon as there are several strategies, each one runs in its own sub-wallet (free and instant to create in the Ouinex application). The platform keeps one position per instrument and per wallet and nets everything that wallet does into it, so separate strategies on one wallet would share positions, stops, leverage and margin.
A strategy treats the positions on the instruments it trades as its own: do not trade those instruments by hand in the same wallet. Hand trading on OTHER instruments of the wallet is fine.
Margin and liquidation are shared by the whole wallet. See the [`ccxt-ouinex` README](https://github.com/ouinex/ccxt-ouinex#before-you-send-an-order), section "Before you send an order".

## 6. What works / what does not

Verified with public data in the simulator: the platform's exchange is found with no OctoBot patch, the markets load, `BTC/USD:USD` candles load, futures mode starts, a DailyTrading run took a simulated long, a DCA run (one market buy a minute) opened a simulated long perpetual position, with no error from Ouinex (on 2.1.1 the only errors were two `node_api_*` tentacles failing on `cython`, not Ouinex).

Not verified / known limits:

* Everything private through the simulator: balance, orders, positions, leverage, sub-wallet. The simulator never calls them.
* The simulator opens positions at "isolated x1" with no margin: it does not model Ouinex margin (cross, leverage per order). Do not read PnL or margin from it. Its fill price stayed constant between fills (taken from a candle, not a live tick).
* **Stop loss.** OctoBot did not call the platform for the stop loss: the chained `STOP_LOSS` goes straight to `OpenOrderState ... exchange id: None ... open on ouinex`, with no request, no error. No stop order was seen on the platform side. **OctoBot therefore believes a stop loss exists while the platform has none**: it is a local order that only works if OctoBot stays up and sends the close itself. Do not rely on `use_stop_losses` on Ouinex; the real protection is the position stop-loss / take-profit of the platform, which the tentacle does not drive.
* **Minimum distance for a take profit.** The platform imposes a minimum distance, per instrument, between a limit price and the market (the number of ticks is not published), measured when the order is placed, while OctoBot computes the take profit from the entry price. A take profit closer than that distance is refused (`GQL_ERR.ORDER.PRICE_TOO_CLOSE_TO_MARKET`, mapped by the connector to `InvalidOrder`: nothing is executed). Keep `exit_limit_orders_price_percent` well above the instrument's minimum distance (the example config uses 0.3, a percentage). **What OctoBot does after such a refusal has not been verified.**
* A resting take profit survives OctoBot being stopped: cancel it by id after stopping the bot.
* OctoBot starts by asking for ISOLATED margin and logs one ERROR when the platform says margin is cross per wallet. Set `FORCED_MARGIN_TYPE=cross` in the environment of OctoBot; the contract stays cross either way.
* Websocket: none, REST polling only; the connector paces itself at 4 requests a second by default; keep few pairs and long timeframes. The platform protects itself against bursts of requests (`RateLimitExceeded`); whether it counts per key is not verified, so budget as if the bots on one key shared it.
* Spot trading through OctoBot: not enabled.
* Environment traps: `cython==0.29.32` (pinned by OctoBot packages) breaks SQLAlchemy 2.1 (`annotation_typing`): replace it with `cython>=3.1` through an override, as in section 3 (passing `cython>=3.1` as an extra requirement makes the install unsolvable); the monorepo has no single requirements file; `import ccxt_ouinex` BEFORE `import ccxt` skips the auto-registration (the hook sees it already loading): import ccxt first (the check script does).

### Products quoted in another currency

Some Ouinex perpetuals are quoted in a currency other than the settlement currency (USD): the European and Asian indices, some single stocks and the forex crosses. The tentacle declares every symbol of the connector a `LINEAR_PERPETUAL` (`get_contract_type`), which tells OctoBot that margin and P&L are in the QUOTE currency. For `SOL/USD:USD` that is true; for an EUR-priced index it is not: the platform books margin, P&L, funding and fees in USD, while OctoBot would value the position in EUR. Sizing in OctoBot follows the portfolio value in its reference currency, so such a symbol would be sized and its P&L displayed off by the exchange rate. This comes from reading the tentacle code and the connector's market flags; it was not run. **Do not trade these products in OctoBot**; use the [Freqtrade adapter](https://github.com/ouinex/ccxt-ouinex) or the [TradingView executor](https://github.com/ouinex/ouinex-bridge) of the connector. Perpetuals quoted in USD (`BASE/USD:USD`) are unaffected.

## 7. What a live validation on a test account should check

Key restricted to the Derivatives family (see the connector's README), dedicated sub-wallet, `exchange-type: future`, `trader` enabled with the key encrypted by OctoBot (never in a repository), smallest sizes:

1. start-up with the key: markets, `fetch_balance` shape (`USD` from the USDT margin) read by OctoBot's portfolio, `fetch_positions` empty;
2. one market order: OctoBot supplies the leverage? (the connector needs `params.leverage` or `options.defaultLeverage`: set `ccxt_config` options in the profile's exchange config if OctoBot does not send it);
3. reduce-only close: OctoBot's close uses `reduceOnly`, check it caps at the position;
4. limit order, then cancel; OctoBot reads the order list every cycle: check the request rate stays low with one pair (the connector paces itself at 4 requests a second by default);
5. SL/TP: OctoBot places stop ORDERS, the platform only has SL/TP on the position (see section 6); test with `use_stop_losses: false` first;
6. funding and `fetch_trades` absent: confirm no trading mode depends on them.

## 8. The configs of the live profile

`config/ouinex_live_profile.json` (trader enabled, `exchange-type: future`, pair `SOL/USD:USD`, `options.defaultLeverage` 3) and `config/ouinex_live_DCATradingMode.json` (DCA, time based, `minutes_before_next_buy` 10080, market entry `0.15` SOL, `leverage` 3, take profit +0.3 % as a reduce-only limit order, stop loss 3 %, local only: see section 6) are the minimal real-order example. **How the DCA mode behaves: the DCA mode buys once when it starts and then again every `minutes_before_next_buy` minutes (10080, 7 days, in this config) for as long as OctoBot runs, so stop OctoBot (Ctrl+C) when the test is over; each buy carries a take profit.** OctoBot's stop loss is kept locally by OctoBot (it is not sent to the platform), so once OctoBot is stopped a position has no stop at the platform. They hold no secret: the key goes in `user/config.json`, which stays on your machine. Environment: `OUINEX_WALLET_ID=<WALLET-NAME>` (a sub-wallet name; without it the key's MAIN wallet is traded), `FORCED_MARGIN_TYPE=cross`.

**These two files place real orders on the account of the key you give OctoBot.** Not published: the scripts that drove the supervised live run (they placed real orders and counted requests). To go live, start OctoBot itself as in the quick start.

## 9. Files

| Path | Role |
|---|---|
| `tentacles/Trading/Exchange/ouinex/` | the tentacle (`ouinex_exchange.py`, `metadata.json`, `resources/ouinex.md`) |
| `tentacles/metadata.yaml` | tentacle package metadata |
| `scripts/install_tentacle.sh` | packs the tentacle and installs it with OctoBot's tentacle manager |
| `scripts/check_octobot_sees_ouinex.py` | public-data check inside an OctoBot environment (no key, no order) |
| `config/ouinex_sim_profile.json` | simulator profile (no key) |
| `config/ouinex_live_profile.json`, `config/ouinex_live_DCATradingMode.json` | minimal real-order example (see section 8) |
| `COPYING.LESSER`, `COPYING` | the LGPL-3.0 text and the GPL-3.0 text it incorporates |

## Licence

LGPL-3.0-or-later, (c) 2026 Ouinex. The tentacle subclasses `RestExchange` of OctoBot-Trading, which is LGPL-3.0, so this folder is under the same licence (the rest of the repository is MIT). The full texts are in `COPYING.LESSER` and `COPYING`.
