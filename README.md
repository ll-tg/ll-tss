# TSS Framework

TSS is a schema-driven CSS-like framework for Telegram bots. It uses one-level `{}` handler blocks and `method.property: value;` statements, so API calls do not require nested blocks.

## API 10.5 coverage

TSS does **not** bundle an internal Telegram API JSON file. On startup it loads the external machine-readable schema from [`ll-tg/api`](https://github.com/ll-tg/api), specifically `api.min.json`. The current snapshot reports Bot API 10.5. The schema drives canonical method names, aliases, required-field checks, field/type metadata, and documentation links.

Any method not yet in the snapshot remains callable through the official Telegram endpoint. This forward-compatible fallback is intentional: Telegram remains the final authority.

## Security defaults (0.7.14)

Webhook mode requires `TSS_WEBHOOK_SECRET` on non-loopback hosts; requests without the exact secret, a valid bounded `Content-Length`, and a JSON object body are rejected. Webhook failures are counted and retained in bounded dead-letter storage. API retries cover transient network failures and cap Telegram-provided retry delays.

Webhook request concurrency is bounded by `webhook_concurrency` (default 32, maximum 256), and CLI shutdown closes the configured libSQL handle.

File downloads and uploads are size-limited. Uploads must be regular non-symlink files and filenames cannot contain header-control characters. Runtime worker, queue, regex, rate-limit, deduplication, and dead-letter state have safety bounds. Keep the bot token in an environment variable and rotate any token that has ever been shared in chat or logs.

## Flat TSS syntax

```tss
bot {
    token: env("TELEGRAM_BOT_TOKEN");
    schema_url: "https://raw.githubusercontent.com/ll-tg/api/main/api.min.json";
    update_mode: polling;
}

start {
    on: command("/start");
    fsm.state: ready;
    send_message.text: "Hello from TSS Framework";
    send_message.reply_markup: inline_keyboard([
        [button("Open", "welcome"), url_button("Website", "https://example.com")]
    ]);
}

profile {
    on: callback("profile");
    fsm.state: awaiting_name;
    send_message.text: "What is your name?";
}

name_input {
    state: awaiting_name;
    fsm.name: event.text;
    fsm.state: profile_complete;
    send_message.text: "Your profile is saved.";
}

conversation.profile {
    steps: [name, age, confirm];
    initial: name;
    terminal: done;
}
```

Every handler has one `{}` block. `method.property` groups parameters into a Telegram API method. Arrays use `[]`; `event.chat.id` and `event.text` reference the incoming update. `fsm.state` changes the current state and any extra `fsm.*` properties are persisted in the configured storage.

Conversation declarations are runtime-enabled. Start and advance a conversation with `conversation.start: profile;` and `conversation.next: age;`. Restrict a handler with `conversation: profile; step: name;`, and finish with `conversation.end: true;`. The current conversation and step are persisted through the same libSQL or memory FSM storage.

## Rich helpers

The built-in value helpers include `button`, `url_button`, `reply_button`, `inline_keyboard`, `keyboard`, `web_app`, `login_url`, `copy_text`, `pay_button`, `remove_keyboard`, `force_reply`, `file`, `input_file`, `photo`, `document`, `audio`, `video`, `voice`, and `video_note`.

## Multi-update context

Use `on: update("inline_query")`, `on: update("shipping_query")`, `on: update("pre_checkout_query")`, `on: update("chat_join_request")`, `on: update("poll")`, or `on: update("my_chat_member")` to route non-message updates. Their payloads are available as `event.inline_query`, `event.shipping_query`, and so on.

## Framework layers

The v0.6 core also supports nested Telegram objects without nested braces:

```tss
reply {
    send_message.reply_parameters.message_id: event.message.id;
    send_message.link_preview_options.is_disabled: true;
}
```

Command arguments and regex captures are available through `event.args`, `event.groups`, and `event.groupdict`. Use `on: command("/movie <id>");` or `on: regex("^movie:(?P<id>.+)$");`. The schema registry loads `api.min.json` directly and never creates, reads, or falls back to `.tss-schema.json`; the client retries Telegram `retry_after` responses. `TelegramClient.download_file()` completes the file workflow, and `DSLRegistry.load_plugin("my_plugin")` loads a third-party plugin module.

- Typed `TelegramObject` results with `to_dict()` and unknown-field preservation.
- External schema required-field validation and forward-compatible methods.
- Threaded webhook server with secret-token verification and body-size limit.
- Memory and libSQL FSM/session storage, including local database files.
- Middleware hooks, stop-dispatch, user filters, logging, and rate limiting.
- Rich keyboards, Web Apps, payments, media helpers, and multipart uploads.
- Generic access to every schema-listed method and update type.
- CLI tools: `init`, `validate`, `format`, `inspect`, `run`, `doctor`, `schema`, `test`, and `docs`.
- Local fake Bot API integration tests.

## Custom DSL extensions

```python
from tssbot import DSLRegistry, TSSBot, load

plugins = DSLRegistry()
plugins.value("movie", lambda movie_id: {"text": f"Movie {movie_id}", "callback_data": f"movie:{movie_id}"})
plugins.matcher("movie_callback", lambda update, movie_id: update.callback_data == f"movie:{movie_id}")
plugins.use(lambda phase, handler, update, context: print(phase, handler.name))
TSSBot("TOKEN", load("bot.tss"), registry=plugins).run()
```

## Run and CLI

Bot authors do not need to write Python imports. Create `bot.tss`, set the token, and run it directly:

```bash
export TELEGRAM_BOT_TOKEN="123456:replace-with-your-token"
python3 -m tssbot run bot.tss
```

The runner automatically initializes the external schema, built-in DSL helpers, libSQL FSM storage, polling/webhook transport, retries, per-chat ordering, dead-letter capture, and middleware pipeline. Use `--memory` for a temporary session store or `--db tssbot.db` to choose the local libSQL file.

```bash
cd tss-framework
export TELEGRAM_BOT_TOKEN="123456:replace-with-your-token"
python3 run_bot.py
python3 -m tssbot validate bot.tss
python3 -m tssbot schema send_message
python3 -m tssbot doctor bot.tss
```

The runner uses the official `libsql` Python client for persistent state by default. A local database uses `TSS_DB_PATH=/path/to/tssbot.db`; a remote libSQL/Turso database can use `TSS_DB_PATH=libsql://...` with `TSS_DB_AUTH_TOKEN` and optional `TSS_DB_SYNC_URL`. For webhook mode use `update_mode: webhook;`, `TSS_HOST`, `TSS_PORT`, `TSS_WEBHOOK_PATH`, and `TSS_WEBHOOK_SECRET`.

The plugin layer is first-party: keyboard, media, inline, FSM, and Telegram core capabilities are shipped and versioned inside `tssbot.plugins`. Bot authors use the built-in DSL directly and do not import or install third-party plugin modules. The old `SQLiteStorage` name remains only as a migration alias; its implementation is `LibSQLStorage`.

The 0.7 patch line is sequential: 0.7.2 adds webhook health/readiness endpoints, 0.7.3 adds deployment diagnostics, and 0.7.4 hardens the no-import release package. The project intentionally stays on the 0.7 patch line rather than moving to 0.8.

Version 0.7.12 includes runtime conversation transitions, explicit first-party plugin modules, recursive array/object/union validation, per-chat ordering, dead-letter capture, CI, release notes, and an Nginx webhook example. Live Telegram and remote Turso checks remain deployment-time checks.

The next 0.7 patch keeps the external schema source but removes schema caching completely. If the Internet schema cannot be reached, startup fails clearly instead of creating or reading `.tss-schema.json`.

The 0.7.9+ patches include local webhook integration coverage for `/health`, `/ready`, secret-token rejection, dispatch, body-size limits, and graceful shutdown. A live polling smoke test can verify bot connectivity without changing webhook configuration.

Version 0.7.13 adds the presentation-only RichMessage plugin. Use helpers such as `table`, `list`, `section`, `badge`, `progress`, `toggle`, `select`, `pagination`, `confirm`, and `button_group` inside DSL calls. Text is escaped and callback data is bounded; Payment and Mini Apps are intentionally outside this framework feature boundary. Runtime metrics are available at webhook `/metrics`, and failed updates are also persisted under dead-letter storage keys.
