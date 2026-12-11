# Quick start: OctoBot (allow 45 to 90 minutes: it is a source install)

Published and maintained by Ouinex. Not affiliated with, endorsed by or supported by OctoBot or Drakkar-Software.

**Which wallet?** One strategy can run on `MAIN`. Two or more strategies: one sub-wallet each (create them in the Ouinex app).

Be clear on the status before you start: OctoBot does not know Ouinex by itself. You install the `ccxt-ouinex` connector in OctoBot's environment, plus a small Ouinex add-on (a "tentacle", in OctoBot's words) that this folder provides. It was checked in OctoBot's simulator (public data, no key), and by **one short live run on a test sub-wallet** (one perpetual, one minimum-size trade, DCA mode, OctoBot 3.0.0-beta3 from source). **There is no demo option tested.** So the first run is the simulator with no key, then a real run at the smallest size on a sub-wallet kept for the test.

Read section 6 of [README.md](README.md) before a real run. **OctoBot's stop loss is kept locally by OctoBot (it is not sent to the platform): once OctoBot is stopped, a position has no stop at the platform.** What OctoBot does after a refused take profit has not been verified. **Run it only on a test sub-wallet, supervised, and stop OctoBot (Ctrl+C) when the test is over: in DCA mode it keeps buying.**

## 1. What you need

* macOS or Linux, `git`, `uv`, **Python 3.13** or newer.
* **Node.js 24 with `npm`**: installing OctoBot's default add-ons builds its web interface with `npm`, and that interface asks for Node.js 24 (the `nodejs` package of Ubuntu 24.04, version 18, is too old and makes the install fail). Install it from https://nodejs.org/en/download, then check that `node -v` prints `v24`.
* For the real run: an Ouinex account on the **live** platform and a **dedicated sub-wallet** funded with an amount you can afford to lose.
* This folder (`octobot/` of the repository); the connector `ccxt-ouinex` is installed from PyPI.

## 2. Install

```bash
# OctoBot 3.0.0-beta3, from source
git clone --depth 1 --branch 3.0.0-beta3 https://github.com/Drakkar-Software/OctoBot.git && cd OctoBot
uv venv -p 3.13 .venv
: > /tmp/octobot_req.txt
for p in agents async_channel backtesting binary commons copy evaluators flow node protocol services sync tentacles_manager trading; do
  for f in requirements.txt full_requirements.txt; do [ -f packages/$p/$f ] && echo "-r $PWD/packages/$p/$f" >> /tmp/octobot_req.txt; done; done
printf -- "-r $PWD/requirements.txt\n-r $PWD/full_requirements.txt\n" >> /tmp/octobot_req.txt
# OctoBot pins cython 0.29.32, which breaks its database layer: replace that pin with cython 3.1 or newer (an override, not an extra requirement)
echo "cython>=3.1" > /tmp/octobot_overrides.txt
uv pip install --python .venv/bin/python -r /tmp/octobot_req.txt --override /tmp/octobot_overrides.txt
# the connector: --no-deps is REQUIRED (OctoBot brings its own copy of ccxt; without it the real ccxt overwrites it)
uv pip install --python .venv/bin/python --no-deps "ccxt-ouinex==0.9.4"
uv pip install --python .venv/bin/python websockets pytest pytest-asyncio
# OctoBot's default add-ons, then the Ouinex one: they need the PYTHONPATH of the monorepo (absolute paths, from the OctoBot folder)
export PYTHONPATH="$PWD:$PWD/packages/agents:$PWD/packages/async_channel:$PWD/packages/backtesting:$PWD/packages/binary:$PWD/packages/commons:$PWD/packages/copy:$PWD/packages/evaluators:$PWD/packages/flow:$PWD/packages/node:$PWD/packages/protocol:$PWD/packages/services:$PWD/packages/sync:$PWD/packages/tentacles:$PWD/packages/tentacles_manager:$PWD/packages/trading"
.venv/bin/python start.py tentacles -p tentacles_default_export.zip -d packages/tentacles
ALLOW_UNSIGNED_TENTACLES=true .venv/bin/python start.py tentacles -i --all --location output/any_platform.zip
sh /path/to/ouinex-integrations/octobot/scripts/install_tentacle.sh "$PWD" .venv/bin/python
```

Replace `/path/to/` with where you cloned this repository. **`PYTHONPATH`**: the `export` line above must be set in the shell before the last three commands (keep the same shell, and the OctoBot folder as current folder). Check the result: `.venv/bin/python /path/to/ouinex-integrations/octobot/scripts/check_octobot_sees_ouinex.py` prints one line per check, all `OK`, no key needed.

The simpler route, OctoBot 2.1.1 from PyPI, was checked in the simulator only (not live): README section 3.

## 3. Demo first

No demo path exists for this tool. Instead:

1. **The simulator** (OctoBot's paper trading on real Ouinex public prices, no key, no order). Note: it does not model Ouinex margin, so do not read profit or margin from it.
2. **A real run at the smallest size**: one perpetual (SOL), a buy of 0.15 SOL (the minimum), leverage 3, on the sub-wallet kept for the test.

## 4. API key

1. In your Ouinex account settings, create an API key. Type `trader`, short expiry, and an IP allow-list with the address of this machine.
2. Tick the whole **Derivatives** family (`derivatives_instruments`, `open_derivatives_orders`, `closed_derivatives_orders`, `create_derivatives_order`, `cancel_derivatives_order`, `estimate_derivatives_order`, `open_derivatives_positions`, `closed_derivatives_positions`, `update_open_derivatives_position`, `derivatives_funding_history`) plus `accounts_balances` and `wallets` (to address the wallet by its name). **Nothing else.** Never a withdrawal, transfer, conversion or key-management permission.
3. Check it (live platform, so no `--demo`), with the connector's environment:

Type the key and the secret with `read -rs`: the value you type is not displayed and does not stay in the shell history (`export NAME=value` would leave it there).

```bash
read -rs OUINEX_API_KEY && export OUINEX_API_KEY
read -rs OUINEX_API_SECRET && export OUINEX_API_SECRET
.venv/bin/python -m ccxt_ouinex doctor --wallet my-test-wallet
```

## 5. First run

**A. Simulator, no key** (from the OctoBot folder):

```bash
mkdir -p user/profiles/ouinex_sim
cp /path/to/ouinex-integrations/octobot/config/ouinex_sim_profile.json user/profiles/ouinex_sim/profile.json
cp user/profiles/daily_trading/tentacles_config.json user/profiles/ouinex_sim/    # then set "Ouinex": true under "Trading" in that copy
# in user/config.json: "profile": "ouinex_sim" and "accepted_terms": true
ALLOW_UNSIGNED_TENTACLES=true .venv/bin/python start.py --standalone -nw -nt
```

**B. Real, smallest size. This places real orders on the account of the key you give OctoBot.** The two files of the example are `config/ouinex_live_profile.json` (one pair, `SOL/USD:USD`, trader on, futures, leverage 3) and `config/ouinex_live_DCATradingMode.json` (DCA, time based, market buys of 0.15 SOL: one when OctoBot starts, then another every 10080 minutes (7 days) for as long as OctoBot runs; each buy carries a take profit at +0.3 % (a limit order: the platform refuses a limit too close to the market, so do not set it lower), a stop loss at 3 % (local to OctoBot, see the warning below)). Put them in `user/profiles/ouinex_live/` (`profile.json`, and `specific_config/DCATradingMode.json`), with a `tentacles_config.json` copied from OctoBot's stock DCA profile and `"Ouinex": true` under `"Trading"`. In `user/config.json` (a file that stays on your machine; never share or commit it) set the profile and the account:

```json
"profile": "ouinex_live",
"accepted_terms": true,
"exchanges": {"ouinex": {"api-key": "PASTE-THE-KEY", "api-secret": "PASTE-THE-SECRET", "api-password": "", "enabled": true,
                         "exchange-type": "future", "options": {"walletId": "my-test-wallet", "defaultLeverage": 3}}}
```

Then run it. `FORCED_MARGIN_TYPE=cross` is needed: without it OctoBot asks for isolated margin at start and logs an error (the platform is cross per wallet):

```bash
FORCED_MARGIN_TYPE=cross ALLOW_UNSIGNED_TENTACLES=true .venv/bin/python start.py --standalone -nw -nt
```

## 6. Is it working?

* Simulator: OctoBot starts with the trader simulator, loads the Ouinex markets and shows a simulated buy within a few minutes (the profile trades `BTC/USD:USD`).
* Real run: the log says `Starting OctoBot with real trader on ouinex[future] trading SOL/USD:USD`, then `BUY_MARKET 0.15 ... Filled`, then a `SELL_LIMIT` take profit.
* The position and the orders are in the sub-wallet, not in `MAIN`. The connector paces itself at 4 requests a second by default (its own pace, not a platform limit); the platform protects itself against bursts (`RateLimitExceeded`) and whether it counts per key is not verified, so budget as if the bots on one key shared it. Keep few pairs.
* The log warns twice that funding rates are not supported: harmless.

**Stop-loss warning, read it.** OctoBot believes it has a stop loss on the platform and the platform has none: OctoBot's stop is kept locally by OctoBot (not sent to the platform) and only works while OctoBot runs. Once OctoBot is stopped, the position has no stop at the platform. Do not count on `use_stop_losses` here.

**It keeps buying.** The DCA mode buys once when it starts and then again every `minutes_before_next_buy` minutes (10080 = 7 days in this config) for as long as OctoBot runs; each buy carries a take profit. Stop OctoBot (Ctrl+C) when the test is over.

## 7. Stop

`Ctrl+C` once. OctoBot stops cleanly but **leaves its orders on the book**: the take profit stays. In your Ouinex account, cancel the bot's open orders one by one by id (never a cancel-all, the wallet may hold other orders), and close the position by hand if you want to be flat.

## 8. Something failed?

```bash
.venv/bin/python -m ccxt_ouinex doctor --wallet my-test-wallet --report report.txt
```

Send `report.txt` to desk@ouinex.com, with the OctoBot log lines around the error. **Never send a key or a secret**, and not `user/config.json`. If one leaves your machine, delete it in the account settings and create a new one.

Known traps (README section 6): `import ccxt_ouinex` before `import ccxt` skips the registration; `cython` older than 3.1 breaks OctoBot's database layer. Full reference: [README.md](README.md).
