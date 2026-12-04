# TSS DSL reference

TSS uses one-level-brace blocks. Nested Telegram objects are expressed with dotted fields, not nested braces.

## Bot configuration

```tss
bot {
    token: env("TELEGRAM_BOT_TOKEN");
    schema_url: "https://raw.githubusercontent.com/ll-tg/api/main/api.min.json";
    update_mode: polling;
    workers: 2;
    queue_size: 1000;
}
```

## Handlers

```tss
welcome {
    on: command("/start");
    send_message.text: "Welcome";
    send_message.reply_markup: inline_keyboard([
        [button("Profile", "profile")]
    ]);
}
```

Supported matching patterns include `command`, `text`, `regex`, `callback`, `callback_prefix`, `state`, `conversation`, `step`, and generic `update` matching.

Incoming data is available through references such as `event.text`, `event.chat.id`, `event.user.id`, `event.args`, `event.groups`, and `event.groupdict`.

## FSM

```tss
name {
    state: awaiting_name;
    fsm.name: event.text;
    fsm.state: complete;
    send_message.text: "Saved";
}
```

## Conversations

```tss
conversation.profile {
    steps: [name, age, done];
    initial: name;
    terminal: done;
}

begin {
    on: command("/profile");
    conversation.start: profile;
}

name_step {
    conversation: profile;
    step: name;
    conversation.next: age;
}
```

Conversation state is persisted through the configured FSM storage. Terminal steps cannot be advanced.

## Rich presentation helpers

The first-party RichMessage helpers include `table`, `list`, `section`, `badge`, `progress`, `toggle`, `select`, `pagination`, `confirm`, `button_group`, and `rich_button`. User text is escaped and callback data is bounded.

Payment and Mini Apps are intentionally not framework-managed features.
