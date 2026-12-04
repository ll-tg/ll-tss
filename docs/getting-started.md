# Getting started

## Requirements

Use Python 3.15 or newer. TSS uses the official `libsql` Python client and requires Internet access at startup to load the external Telegram schema.

## Install

```bash
python3.15 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

## Create a bot

Create `bot.tss`:

```tss
bot {
    token: env("TELEGRAM_BOT_TOKEN");
    update_mode: polling;
}

start {
    on: command("/start");
    send_message.text: "Hello from TSS";
}
```

Run it without importing the framework:

```bash
export TELEGRAM_BOT_TOKEN="your-token"
python -m tssbot run bot.tss --memory
```

Use persistent libSQL storage by omitting `--memory`. Validate before running:

```bash
python -m tssbot validate bot.tss
python -m tssbot inspect bot.tss --json
python -m tssbot doctor bot.tss
```

Never commit a bot token. Rotate a token that has been exposed in a chat, terminal transcript, or log.
