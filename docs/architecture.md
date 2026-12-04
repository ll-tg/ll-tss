# Architecture and extension points

TSS has five main layers:

1. **DSL parser** — parses flat blocks, dotted fields, references, arrays, calls, handlers, and conversations.
2. **Schema registry** — loads the external Telegram schema and validates known methods, required fields, nested objects, arrays, and unions.
3. **Runtime** — dispatches updates, applies middleware, executes Telegram API actions, manages conversations, and provides polling/webhook transports.
4. **Storage** — provides memory and libSQL state through a small storage interface and FSM context.
5. **First-party extensions** — registers built-in value helpers, matchers, middleware, keyboards, media, inline, FSM, and RichMessage functionality.

Bot authors normally use only `.tss` and the CLI. Python imports are needed only for advanced embedding or custom integrations.

## Custom registry

Advanced applications can create a `DSLRegistry`, add values or matchers, and pass it to `TSSBot`. Built-in framework plugins are explicit and versioned under `tssbot.plugins`.

## Forward compatibility

Known methods use external schema validation. Unknown methods remain callable with canonical Telegram-style name conversion so newer API methods can be used before the external schema snapshot is updated.
