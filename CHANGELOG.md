# Changelog

## 0.7.14

- Hardened webhook handling: secret authentication is mandatory, paths accept query strings safely, bodies are bounded and validated, chunked/malformed requests are rejected, and failures enter bounded dead-letter storage.
- Added bounded downloads/uploads, filename/control-character checks, symlink rejection, transient transport retries, capped `retry_after`, and redacted schema URL errors.
- Applied document runtime settings for API/poll timeouts and strict validation; bounded workers, queues, dedupe/dead-letter state, regex inputs, and rate-limit state.
- Added broader Telegram update identity support, conversation terminal enforcement, storage ownership cleanup, synchronized metrics, and a `tss test` zero-discovery failure.
- Added bounded webhook concurrency, reusable daemon server settings, strict webhook path/body-size validation, and guaranteed CLI libSQL cleanup on shutdown.

## 0.7.13

- Added safe first-party RichMessage builders for tables, lists, sections, badges, progress, toggles, selects, pagination, confirmations, and button groups.
- Added bounded callback data and HTML escaping for presentation helpers; Payment and Mini Apps remain excluded.
- Added runtime metrics, `/metrics`, persistent dead-letter records, plugin lifecycle manager, `tss check`, and `tss inspect --json`.

## 0.7.12

- Connected `conversation.<name>` declarations to runtime FSM state.
- Added conversation `start`, `next`, `step`, `end`, and `clear` actions.
- Added conversation and step handler filters with persisted transitions.

## 0.7.11

- Fixed polymorphic Telegram object validation for inline and reply keyboards.
- Fixed duplicate-update timing so failed updates remain retryable.

## 0.7.10

- Normalized `null` method field metadata from the external schema.
- Fixed live polling startup for parameterless methods such as `getMe`.
- Added regression coverage for null-field methods.

## 0.7.9

- Added controllable webhook server shutdown through `TSSBot.stop()`.
- Added webhook integration tests for health/readiness, secret validation, dispatch, and body limits.

## 0.7.8

- Removed `.tss-schema.json` creation, reading, and offline fallback.
- External `api.min.json` remains the only schema source; unreachable schema URLs now produce a clear load error.

## 0.7.7

- Added flat `conversation.<name>` DSL declarations with ordered steps and terminal states.
- Added explicit first-party plugin modules and stable plugin module mapping.
- Added recursive array/object/union schema validation.
- Added per-chat update ordering, dead-letter capture, and webhook lifecycle readiness.
- Added `tss test`, `tss docs`, database checks in `tss doctor`, CI, release notes, and Nginx deployment example.

## 0.7.6

- Replaced the persistent SQLite implementation with the official `libsql` Python client.
- Added local and remote libSQL/Turso database configuration with auth token support.
- Added versioned first-party plugin package for built-in Telegram, keyboard, media, inline, and FSM features.

## 0.7.5

- Added persistent duplicate-update protection using configured storage.
- Added `admin: true` handler filtering through `getChatMember`.

## 0.7.4

- Hardened the no-import release package and final diagnostics.

## 0.7.3

- Added CLI diagnostics and deployment-oriented validation.

## 0.7.2

- Added webhook `/health` and `/ready` endpoints.

## 0.7.1

- Added bounded polling update queue.
- Added configurable worker count and graceful worker shutdown.
- Added `workers` and `queue_size` bot configuration.

## 0.7.0

- Added recursive external-schema object validation.
- Added chat/user/media/private/group/channel handler filters.
- Added native media-group and inline-result builders.
- Added Docker, Compose, systemd, and environment deployment templates.

## 0.6.0

- Added no-import `tss run bot.tss` execution.
- Added schema cache and offline fallback.
- Added regex and command argument routing.
- Added plugin module loading and media download helper.
