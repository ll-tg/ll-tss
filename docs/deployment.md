# Deployment

TSS can run directly under Python with systemd, a process supervisor, or a managed service. Docker is not part of the supported repository deployment path.

## Polling service

Install the package in a Python 3.15 virtual environment, set `TELEGRAM_BOT_TOKEN` and `TSS_DB_PATH`, then run:

```bash
python -m tssbot run /srv/tss/bot.tss
```

Use a process supervisor to restart the process after failure. Persistent state is stored in libSQL; `--memory` is intended only for temporary sessions.

## Webhook service

Use TLS termination in a reverse proxy and bind the application to a private interface where possible. Configure:

```tss
bot {
    update_mode: webhook;
}
```

Set `TSS_PUBLIC_URL`, `TSS_WEBHOOK_SECRET`, `TSS_HOST`, `TSS_PORT`, and `TSS_WEBHOOK_PATH`. A non-loopback host without a non-empty secret is rejected by the CLI.

Health endpoints are `/health`, `/ready`, and `/metrics`. The webhook server enforces body limits, request timeouts, authentication, and bounded concurrency.

## Shutdown and recovery

Stop the process gracefully so polling/webhook work can finish and libSQL handles can close. Failed updates are retained in bounded dead-letter storage for inspection. Dedupe records expire logically after one day and are bounded by `dedupe_limit`.
