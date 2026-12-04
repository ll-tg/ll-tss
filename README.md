# TSS Framework

TSS is a schema-driven, CSS-like Telegram Bot API framework. Bot authors can create a bot with a `.tss` file and the CLI runner; Python imports are not required for normal bot development.

## Highlights

- Telegram Bot API 10.5-oriented method and type validation from the external [`ll-tg/api`](https://github.com/ll-tg/api) `api.min.json` schema.
- No bundled Telegram API JSON and no `.tss-schema.json` cache.
- Flat one-level-brace DSL with dotted method properties.
- Polling and authenticated webhook transports with bounded queues, retries, metrics, and dead letters.
- Memory or libSQL FSM/session storage.
- First-party keyboards, media, inline, FSM, and RichMessage helpers.
- Payment and Mini Apps are not framework-managed features.

## Quick start

```bash
python3.15 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
export TELEGRAM_BOT_TOKEN="123456:replace-with-your-token"
python -m tssbot run examples/hello.tss --memory
```

For persistent local state, omit `--memory` or set `TSS_DB_PATH`. For webhook deployments, configure a public HTTPS endpoint and `TSS_WEBHOOK_SECRET`.

## Documentation

- [Getting started](docs/getting-started.md)
- [TSS DSL reference](docs/dsl-reference.md)
- [Configuration](docs/configuration.md)
- [Storage and deployment](docs/deployment.md)
- [Security model](docs/security.md)
- [Architecture and extension points](docs/architecture.md)

## Project policy

TSS stays on the sequential `0.7.x` patch line. The external schema is loaded at startup; schema loading failure is explicit rather than silently falling back to an internal file. Use Python 3.15 or newer for supported deployments.
