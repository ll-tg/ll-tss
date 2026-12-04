from __future__ import annotations

import argparse
import json
import os
import sys
import unittest
from pathlib import Path

from .dsl import load
from .runtime import TSSBot, token_from_document
from .schema import SchemaLoadError, SchemaRegistry
from .storage import LibSQLStorage


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="tss", description="TSS Telegram Bot Framework tools")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="create a starter project")
    init.add_argument("directory", nargs="?", default=".")
    validate = sub.add_parser("validate", help="parse a .tss file")
    validate.add_argument("file")
    check = sub.add_parser("check", help="alias for validate")
    check.add_argument("file")
    fmt = sub.add_parser("format", help="normalize a .tss file")
    fmt.add_argument("file")
    fmt.add_argument("--write", action="store_true")
    inspect = sub.add_parser("inspect", help="list handlers and actions")
    inspect.add_argument("file")
    inspect.add_argument("--json", action="store_true", dest="as_json")
    test = sub.add_parser("test", help="run the framework test suite")
    test.add_argument("path", nargs="?", default="tests")
    docs = sub.add_parser("docs", help="print the DSL feature reference")
    run = sub.add_parser("run", help="run a .tss bot without writing Python imports")
    run.add_argument("file", nargs="?", default="bot.tss")
    run.add_argument("--token")
    run.add_argument("--db", default="tssbot.sqlite3")
    run.add_argument("--memory", action="store_true")
    doctor = sub.add_parser("doctor", help="check a TSS project without starting Telegram polling")
    doctor.add_argument("file", nargs="?", default="bot.tss")
    schema = sub.add_parser("schema", help="inspect the external Telegram schema")
    schema.add_argument("method", nargs="?")
    schema.add_argument("--offline", action="store_true", help="fail explicitly; no local schema cache is supported")
    args = parser.parse_args(argv)

    if args.command in {"validate", "check"}:
        document = load(args.file)
        print(f"valid: {len(document.handlers)} handlers; conversations={len(document.conversations)}")
        return 0
    if args.command == "inspect":
        document = load(args.file)
        if args.as_json:
            print(json.dumps({"handlers": [{"name": h.name, "actions": [a.method for a in h.actions]} for h in document.handlers], "conversations": list(document.conversations)}, ensure_ascii=False))
            return 0
        for handler in document.handlers:
            print(f"{handler.name}: matcher={handler.matcher!r} actions={[action.method for action in handler.actions]}")
        for name, conversation in document.conversations.items():
            print(f"conversation.{name}: steps={conversation.steps}; initial={conversation.initial!r}; terminal={conversation.terminal}")
        return 0
    if args.command == "test":
        suite = unittest.defaultTestLoader.discover(args.path)
        if suite.countTestCases() == 0:
            print("error: no tests were discovered", file=sys.stderr)
            return 1
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1
    if args.command == "docs":
        print("TSS DSL reference\n\n")
        print("handler { on: command(\"/start\"); send_message.text: \"Hello\"; }\n")
        print("conversation.profile { steps: [name, age, confirm]; initial: name; terminal: [done]; }\n")
        print("Use dotted action fields (send_message.reply_markup) and one flat brace block per declaration.")
        return 0
    if args.command == "run":
        document = load(args.file)
        token = args.token or token_from_document(document) or os.getenv("TELEGRAM_BOT_TOKEN", "")
        if not token:
            raise SystemExit("Set TELEGRAM_BOT_TOKEN or use --token")
        db_path = os.getenv("TSS_DB_PATH", args.db)
        storage = None if args.memory else LibSQLStorage(db_path, auth_token=os.getenv("TSS_DB_AUTH_TOKEN", ""), sync_url=os.getenv("TSS_DB_SYNC_URL") or None)
        bot = TSSBot(token, document, storage=storage)
        try:
            if str(document.config.get("update_mode", "polling")).lower() == "webhook":
                host = os.getenv("TSS_HOST", "0.0.0.0")
                secret = os.getenv("TSS_WEBHOOK_SECRET")
                if host not in {"127.0.0.1", "::1", "localhost"} and not secret:
                    raise SystemExit("TSS_WEBHOOK_SECRET is required for non-loopback webhook hosts")
                public_url = os.getenv("TSS_PUBLIC_URL") or document.config.get("public_url")
                if public_url:
                    path = os.getenv("TSS_WEBHOOK_PATH", "/telegram")
                    bot.set_webhook(str(public_url).rstrip("/") + path, secret_token=secret)
                bot.run_webhook(host=host, port=int(os.getenv("TSS_PORT", "8080")), path=os.getenv("TSS_WEBHOOK_PATH", "/telegram"), secret_token=secret)
            else:
                bot.run()
        finally:
            bot.close()
            if storage is not None and hasattr(storage, "close"):
                storage.close()
        return 0
    if args.command == "doctor":
        document = load(args.file)
        registry = SchemaRegistry().load()
        print(f"config: ok; handlers={len(document.handlers)}; conversations={len(document.conversations)}; schema={registry.version}")
        print(f"mode: {document.config.get('update_mode', 'polling')}; workers={document.config.get('workers', 1)}; queue={document.config.get('queue_size', 1000)}")
        print("token: configured" if token_from_document(document) or os.getenv("TELEGRAM_BOT_TOKEN") else "token: missing")
        db_path = os.getenv("TSS_DB_PATH", "tssbot.sqlite3")
        try:
            storage = LibSQLStorage(db_path, auth_token=os.getenv("TSS_DB_AUTH_TOKEN", ""), sync_url=os.getenv("TSS_DB_SYNC_URL") or None)
            storage.close()
            print(f"database: reachable ({db_path})")
        except Exception as exc:
            print(f"database: unavailable ({exc})")
            return 1
        return 0
    if args.command == "format":
        document = load(args.file)
        lines = []
        for handler in document.handlers:
            lines.append(f"{handler.name} {{")
            if handler.matcher is not None:
                lines.append(f"    on: {handler.matcher.name}(...)" + ";")
            for action in handler.actions:
                for key, value in action.params.items():
                    lines.append(f"    {action.method}.{key}: {value!r};")
            lines.append("}")
            lines.append("")
        output = "\n".join(lines)
        if args.write:
            Path(args.file).write_text(output, encoding="utf-8")
        else:
            print(output, end="")
        return 0
    if args.command == "schema":
        try:
            registry = SchemaRegistry(offline=args.offline).load()
        except SchemaLoadError as exc:
            print(f"schema error: {exc}")
            return 1
        print(f"schema: {registry.version}; methods={len(registry.document.get('methods', {}))}; types={len(registry.types)}")
        if args.method:
            spec = registry.method(args.method)
            print(spec.name if spec else f"not in snapshot; official fallback: {registry.official_method_url(args.method)}")
            if spec:
                print("required:", ", ".join(sorted(spec.required)) or "none")
        return 0
    if args.command == "init":
        root = Path(args.directory); root.mkdir(parents=True, exist_ok=True)
        (root / "bot.tss").write_text('bot { token: env("TELEGRAM_BOT_TOKEN"); update_mode: polling; }\n\nstart { on: command("/start"); send_message.text: "Hello from TSS"; }\n', encoding="utf-8")
        print(f"created {root / 'bot.tss'}")
        return 0
    return 1
