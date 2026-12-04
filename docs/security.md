# Security model

## Credentials

Keep Telegram and libSQL credentials in environment variables or a secret manager. Do not commit `.env` files, tokens, database files, ZIP artifacts, or logs containing credentials. Revoke any token that has been exposed.

## Schema loading

TSS loads only the external `ll-tg/api` schema over HTTPS. It does not bundle an internal Telegram JSON schema and does not create or consume `.tss-schema.json`. The response has a size limit and schema-load errors redact URL query credentials.

## Webhooks

Public/non-loopback webhook deployments require `TSS_WEBHOOK_SECRET`. Requests must use the configured route and exact secret, provide a bounded content length, avoid chunked transfer, and contain a JSON object update. Request concurrency and socket read time are bounded.

## Files and regex

Uploads reject symlinks, non-regular files, unsafe filenames, and oversized files. Downloads are streamed with a maximum size. Regex patterns and update text are size-limited; malformed patterns fail closed.

## Scope exclusions

Payment and Mini Apps are not framework-managed features. Applications that use sensitive Telegram capabilities must implement their own authorization, validation, and threat model.
