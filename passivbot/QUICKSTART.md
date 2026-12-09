# Quick start: Passivbot v8 (allow 30 to 60 minutes: it is a build)

Published and maintained by Ouinex. Not affiliated with, endorsed by or supported by the Passivbot project.

**WARNING: `configs/ouinex_live_long.json` and `ouinex_live_short.json` place real orders with leverage 5, up to half of the wallet exposed (`total_wallet_exposure_limit` 0.5) and two coins. Never run them unsupervised, never on the main wallet. `ouinex_live_sol_test.json` trades one coin on one side (SOL only, long side only, leverage 3, `total_wallet_exposure_limit` 0.38) but its first entry is larger (`initial_qty_pct` 0.35, about 13 % of the balance, against about 1 % per coin in the two other files), `unstuck` is disabled, and it has the same risk settings: no hard stop, it adds to losing positions, and realized loss is not limited. One coin and one side do not cap the loss. Use a dedicated sub-wallet funded with an amount you can afford to lose.**

**Which wallet?** One strategy can run on `MAIN`. Two or more strategies: one sub-wallet each (create them in the Ouinex app).

Be clear on the status before you start: Passivbot does not know Ouinex by itself. This folder adds an Ouinex exchange class to a copy of Passivbot (a patch plus two files), and uses the `ccxt-ouinex` connector. It was checked by offline tests, by backtests on Ouinex candles, and by **one short supervised live run on a test sub-wallet** (one coin, long side only, minimum size). Anything beyond that (other coins, shorts, two bots on one key, long unattended runs) is not validated. **This integration has no demo mode: it always talks to the live platform (the platform itself has a demo environment, but nothing here switches to it, and it was not tested).** So the first run is a backtest with no key, then a real run at the smallest size on a sub-wallet you keep for the test.

Read section 8 of [README.md](README.md) before a real run: the platform refuses a limit order too close to the market, and Passivbot prices some orders at the best bid or ask.

## 1. What you need

* macOS or Linux, `git`, **Python 3.12 or 3.14** (Passivbot v8 accepts only these two), and the Rust toolchain for Passivbot's backtester.
* An Ouinex account on the **live** platform and a **dedicated sub-wallet** funded with an amount you can afford to lose (the bot's order size scales with the balance).
* This folder (`passivbot/` of the repository); the connector `ccxt-ouinex` is installed from PyPI (version 0.9.2 or newer: the key check of step 4 needs it).

## 2. Install

```bash
# 1. Passivbot, at the version the patch was made for
git clone https://github.com/enarjord/passivbot.git ~/passivbot && cd ~/passivbot
git checkout 772abadc10a5bbf258a84aa8209a9084699fa1bd
python3.14 -m venv venv && . venv/bin/activate
pip install -e ".[full]"
PYTHONPATH=src python -c "from rust_utils import source_fingerprint, stamp_compiled_extensions, sync_installed_extension_into_src as s; s(); stamp_compiled_extensions(source_fingerprint())"
# 2. the Ouinex connector (install it AFTER Passivbot: Passivbot pins its own ccxt and websockets, the connector accepts both)
pip install "ccxt-ouinex==0.9.4"
# 3. the Ouinex class and the wiring patch (safe to run twice)
python /path/to/ouinex-integrations/passivbot/scripts/install.py ~/passivbot
```

Replace `/path/to/` with where you cloned this repository. The last command says `patch applied` and lists the files it copied.

## 3. Demo first

This Passivbot integration has no demo mode (it always talks to the live platform), so do these two steps in order:

1. **A backtest on Ouinex candles** (public data, no key, nothing sent): see step 5, part A.
2. **A real run on one coin**: one coin (SOL), long only, leverage 3, on the sub-wallet kept for the test, a few minutes, watched by you.

Ouinex candles start on 2025-12-01 and come without volume (volume is not provided by default); the shipped configs already allow for it.

## 4. API key

1. In your Ouinex account settings, create an API key. Type `trader`, short expiry, and an IP allow-list with the address of this machine.
2. Tick the whole **Derivatives** family (`derivatives_instruments`, `open_derivatives_orders`, `closed_derivatives_orders`, `create_derivatives_order`, `cancel_derivatives_order`, `estimate_derivatives_order`, `open_derivatives_positions`, `closed_derivatives_positions`, `update_open_derivatives_position`, `derivatives_funding_history`) plus `accounts_balances` and `wallets` (to address the wallet by its name). **Nothing else.** Never a withdrawal, transfer, conversion or key-management permission.
3. Check it, in the same environment (live platform, so no `--demo`):

Type the key and the secret with `read -rs`: the value you type is not displayed and does not stay in the shell history (`export NAME=value` would leave it there).

```bash
read -rs OUINEX_API_KEY && export OUINEX_API_KEY
read -rs OUINEX_API_SECRET && export OUINEX_API_SECRET
python -m ccxt_ouinex doctor --wallet my-test-wallet
```

4. Passivbot reads its keys from a file named `api-keys.json` in the folder you run it from. Create `~/passivbot/api-keys.json` (it stays there, never in a shared folder, never committed). `api-keys.json.example` in this folder shows the shape with placeholders; for the SOL example config the entry looks like this:

```json
{
  "ouinex_test": {
    "exchange": "ouinex",
    "apiKey": "PASTE-THE-KEY",
    "secret": "PASTE-THE-SECRET",
    "quote": "USD",
    "options": {"walletId": "my-test-wallet"},
    "cancel_orphan_orders": false
  }
}
```

`walletId` is the sub-wallet's name (or its id). The entry name `ouinex_test` is the `user` the SOL example config uses.

## 5. First run

**A. Backtest, no key** (from the `passivbot/` folder of this repository, Passivbot's environment active):

```bash
passivbot backtest configs/ouinex_backtest.json -dp
```

It downloads public Ouinex candles through the connector and runs two coins (BTC, ETH) over a recent period, with a fictitious starting balance. It checks the plumbing, not a result: the fees in the file are assumptions, replace them with your own.

**B. Live, one coin and one side** (SOL, long only, `execution_delay_seconds` 7: do not raise it above about 8, the bot would then never send an order). This file has no hard stop, it adds to losing positions and realized loss is not limited (see the warning at the top and section 4 of [README.md](README.md)): one coin and one side do not cap the loss, and the first entry is about 13 % of the balance: fund the sub-wallet accordingly.

```bash
cp /path/to/ouinex-integrations/passivbot/configs/ouinex_live_sol_test.json ~/passivbot/ouinex_live.json
cd ~/passivbot && . venv/bin/activate
python src/main.py ouinex_live.json
```

**This places real orders on the account of the key you gave it.**

## 6. Is it working?

* The log shows the wallet's balance, and the short side as disabled. No `malformed open order` error, no `FatalBotException`.
* An entry order rests at the best bid; then a fill line (`entry_initial_normal_long`), then the close orders rest above it.
* The files `caches/ouinex/order_registry_ouinex_test.json` and `pnl_ledger_ouinex_test.json` appear (no secret in them).
* Orders show in the sub-wallet, not in `MAIN`.
* The connector paces itself at 4 requests a second by default (its own pace, not a platform limit); the platform protects itself against bursts (`RateLimitExceeded`), and whether it counts per key is not verified, so budget as if the bots on one key shared it. Passivbot reads the account at every cycle, so **run nothing else on the same key at the same time**, and never a second Passivbot.

## 7. Stop

`Ctrl+C` once. The bot stops cleanly but **leaves its orders on the book**, and they stay there for ever. Then, in your Ouinex account: cancel the bot's open orders one by one by id (never a cancel-all, the wallet may hold other orders), and close the position by hand if you want to be flat. Order matters: **stop the bot first. Never close the position by hand while the bot runs**: a close order still resting could open a position the other way before the bot cancels it.

## 8. Something failed?

```bash
python -m ccxt_ouinex doctor --wallet my-test-wallet --report report.txt
```

Send `report.txt` to desk@ouinex.com, with the last lines of the Passivbot log. **Never send a key or a secret**, and not `api-keys.json`. If one leaves your machine, delete it in the account settings and create a new one.

If the bot runs but sends nothing: check `execution_delay_seconds` (5 or 7), and that the hourly volatility span in your config is covered by clean candle history (600 hours worked). Full reference: [README.md](README.md).
