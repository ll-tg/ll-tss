# TSS Framework release checklist

TSS uses the `0.7.x` patch line. Increment the patch version in `pyproject.toml` and `tssbot/__init__.py`, update `CHANGELOG.md`, run `python -m unittest discover -s tests -v`, build a wheel, and inspect the ZIP artifact.

A release must not claim live Telegram verification unless a real bot token has been intentionally supplied and the live checks have completed. Local libSQL is the default CI storage check; remote Turso/libSQL checks are optional deployment checks.

For a webhook deployment, set `TELEGRAM_BOT_TOKEN`, `TSS_PUBLIC_URL`, `TSS_WEBHOOK_SECRET`, and `TSS_DB_PATH`/`TSS_DB_AUTH_TOKEN` as appropriate. Put TLS termination in front of the included Nginx example and verify `/health` and `/ready` before calling `setWebhook`.
