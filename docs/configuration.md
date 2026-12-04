# Configuration

Configuration is declared in the `bot` block and can be overridden by supported environment variables in the CLI deployment.

## Runtime settings

| Setting | Meaning | Default |
|---|---|---:|
| `update_mode` | `polling` or `webhook` | `polling` |
| `api_timeout` | Telegram HTTP timeout in seconds | 40 |
| `retries` | Transient request retry count | 3 |
| `poll_timeout` | Long-poll timeout in seconds | 30 |
| `workers` | Polling dispatch workers | 1 |
| `queue_size` | Maximum pending polling updates | 1000 |
| `webhook_concurrency` | Maximum concurrent webhook requests | 32 |
| `strict_validation` | Reject unknown known-method fields | false |
| `dead_letter_limit` | Retained failed updates | 1000 |
| `dedupe_limit` | Retained update identities | 10000 |

Values are clamped to safe framework bounds.

## Environment variables

- `TELEGRAM_BOT_TOKEN`: bot token when not supplied through `token: env(...)`.
- `TSS_DB_PATH`: local or remote libSQL database location.
- `TSS_DB_AUTH_TOKEN`: auth token for remote libSQL/Turso.
- `TSS_DB_SYNC_URL`: optional libSQL sync URL.
- `TSS_HOST`, `TSS_PORT`: webhook bind address and port.
- `TSS_PUBLIC_URL`: public webhook base URL.
- `TSS_WEBHOOK_PATH`: webhook route.
- `TSS_WEBHOOK_SECRET`: required for non-loopback webhook hosts.

The external schema URL must use HTTPS. TSS does not read or write `.tss-schema.json`.
