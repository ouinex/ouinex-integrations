# ouinex-integrations

Integrations of the Ouinex perpetuals with third-party trading tools: Passivbot, OctoBot, and guides for vectorbt, Backtrader and Lumibot.

Published and maintained by Ouinex. Not affiliated with, endorsed by or supported by any of these projects. Provided as is, without warranty. Licences differ by folder: see the Licences section.

All of them go through the Ouinex connector for CCXT, [`ccxt-ouinex`](https://github.com/ouinex/ccxt-ouinex) (`pip install "ccxt-ouinex==0.9.4"`), which this repository does not modify. For TradingView alerts and MetaTrader, see [`ouinex-bridge`](https://github.com/ouinex/ouinex-bridge). This repository is **GitHub only**: there is no package on PyPI.

**Read this first.** Nothing here has been validated beyond what each section below says. The order paths have seen at most one short supervised run on a test sub-wallet at the smallest size. Use a dedicated sub-wallet funded with an amount you can afford to lose, an API key without withdrawal rights, and watch the first run yourself. You alone are responsible for every order a bot sends.

## Passivbot: [passivbot/](passivbot/)

An Ouinex exchange class, a wiring patch for a Passivbot v8 checkout, example configs and helper scripts, to run Passivbot on the Ouinex perpetuals. Start with [passivbot/QUICKSTART.md](passivbot/QUICKSTART.md).

* **Tested level:** offline tests of the class (not published): 38 of 40 pass without Passivbot's Rust extension, the 2 others need it (a full run with the extension built passed earlier); backtests on Ouinex candles; one short supervised live run on a test sub-wallet (one coin, long side only, minimum size). Shorts, two instances on one key and long unattended runs are not validated.
* **Known limit:** the platform refuses a limit order too close to the market, and Passivbot prices some orders at the best bid or ask: those orders are refused until the market moves. See section 8 of the README.
* **Licence:** MIT.

## OctoBot: [octobot/](octobot/)

An OctoBot tentacle (add-on) that declares the Ouinex perpetuals to OctoBot, plus simulator and example profiles. Start with [octobot/QUICKSTART.md](octobot/QUICKSTART.md).

* **Tested level:** 9 offline tests of the tentacle pass with `octobot-trading` 2.5.13 (not published); OctoBot's simulator on public data (OctoBot 3.0.0-beta3 and 2.1.1); one short supervised live run on a test sub-wallet (one perpetual, a minimum-size DCA buy; the mode keeps buying at its interval while OctoBot runs). Everything else is not validated.
* **Known limits:** OctoBot's stop loss is local only (the platform does not hold it); the platform refuses a take profit that is too close to the market, and what OctoBot does after such a refusal has not been verified.
* **Licence:** LGPL-3.0-or-later.

## Python tools: [python-tools/](python-tools/)

Guides, examples and a small adapter for three CCXT-based tools. Start with [python-tools/README.md](python-tools/README.md).

* [vectorbt](python-tools/vectorbt/GUIDE.md): candles for vectorbt backtests. **Licence:** MIT.
* [Backtrader](python-tools/backtrader/GUIDE.md): Backtrader with bt-ccxt-store, with an adapter that fixes the empty feed. **Licence:** GPL-3.0-or-later.
* [Lumibot](python-tools/lumibot/GUIDE.md): the Lumibot `Ccxt` broker and `CcxtBacktesting` on Ouinex candles. **Licence:** GPL-3.0-or-later.
* **Tested level:** the guides were last fully run with `ccxt-ouinex` 0.7.1, on public data. The documents here install 0.9.4: **run the `check.py` of the tool you use to confirm your setup.** It checks the public-market-data path on your machine, with no key and no order. The order path was checked during development against a simulated exchange, never against the real platform from these tools.

## Licences

The root licence is MIT ([LICENSE](LICENSE)). Three folders carry their own licence file, because the code in them runs on top of, or subclasses, GPL or LGPL code:

| Folder | Licence | Why |
|---|---|---|
| everything else, including [passivbot/](passivbot/) and [python-tools/vectorbt/](python-tools/vectorbt/) | MIT | Passivbot is public domain (The Unlicense). vectorbt (Apache-2.0 with the Commons Clause) is only imported by the scripts, never redistributed here |
| [octobot/](octobot/) | LGPL-3.0-or-later ([COPYING.LESSER](octobot/COPYING.LESSER), [COPYING](octobot/COPYING)) | the tentacle subclasses `RestExchange` of OctoBot-Trading (LGPL-3.0) |
| [python-tools/backtrader/](python-tools/backtrader/) | GPL-3.0-or-later ([COPYING](python-tools/backtrader/COPYING)) | the adapter subclasses classes that run on backtrader (GPL-3.0); bt-ccxt-store itself is MIT |
| [python-tools/lumibot/](python-tools/lumibot/) | GPL-3.0-or-later ([COPYING](python-tools/lumibot/COPYING)) | the scripts import Lumibot (GPL-3.0); the conservative choice |

## Security

Report a vulnerability in private to desk@ouinex.com; see [SECURITY.md](SECURITY.md). Never send an API key. Contributions: see [CONTRIBUTING.md](CONTRIBUTING.md).

Copyright (c) 2026 Ouinex.
