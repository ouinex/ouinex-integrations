# Security policy

## Reporting a vulnerability

Report it **in private**, by e-mail to **desk@ouinex.com**, or with the "Report a vulnerability" button of the Security tab of this project.
Suggested subject: `ouinex-integrations security report`.

Do not open a public issue or pull request for a vulnerability, and do not post it anywhere public before we have answered.

Please include:

- the tool and the file concerned, the version of the tool (Passivbot, OctoBot, vectorbt, Backtrader, Lumibot) and of `ccxt-ouinex`, and the Python version;
- what you did, what you expected and what happened, with the smallest example that shows it;
- the impact as you see it.

**Never send an API key, a password or a wallet address of yours.** If an example needs one, replace it with a made-up value.

We read every report, answer as soon as we can, and tell you when a fix is published.

## Supported versions

This repository has no versioned packages: only the latest state of the `main` branch receives fixes.

## What this repository contains

- **Guides, examples, configs and scripts** for third-party trading tools. Nothing here is installed automatically by cloning the repository.
- **Code that you copy or install into a third-party tool yourself**: a Passivbot exchange class and a patch for a Passivbot checkout, an OctoBot add-on (tentacle), a Backtrader adapter. Read it before you install it.
- **Example configs that place real orders** when you give them a key (`passivbot/configs/ouinex_live_*.json`, `octobot/config/ouinex_live_*.json`). They hold no key. Use a dedicated sub-wallet, an API key restricted to what the quick starts list (never a withdrawal, transfer or key-management permission), and the smallest size.
- The public-data check scripts read public, anonymous Ouinex market data over HTTPS and need no key.

## Keys

Keep API keys in the environment or in a file outside this repository (`api-keys.json` of a Passivbot checkout, `user/config.json` of OctoBot). The `.gitignore` of this repository excludes those names, but it cannot protect a key you paste into a tracked file. If a key leaves your machine, delete it in your account settings and create a new one.
