#!/usr/bin/env python3
from __future__ import annotations

import logging
import os
from pathlib import Path

from tssbot import LibSQLStorage, TSSBot, load, token_from_document

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")


def main() -> None:
    definition = Path(os.getenv("TSS_FILE", "examples/hello.tss"))
    document = load(str(definition))
    token = token_from_document(document) or os.getenv("TELEGRAM_BOT_TOKEN", "")
    if not token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN or define token: env(\"TELEGRAM_BOT_TOKEN\");")
    storage = LibSQLStorage(os.getenv("TSS_DB", "tssbot.db"), auth_token=os.getenv("TSS_DB_AUTH_TOKEN", ""), sync_url=os.getenv("TSS_DB_SYNC_URL") or None)
    bot = TSSBot(token, document, storage=storage, strict_validation=document.config.get("strict_validation", False))
    if str(document.config.get("update_mode", "polling")).lower() == "webhook":
        public_url = os.getenv("TSS_PUBLIC_URL") or document.config.get("public_url")
        if public_url:
            bot.set_webhook(str(public_url).rstrip("/") + os.getenv("TSS_WEBHOOK_PATH", "/telegram"), secret_token=os.getenv("TSS_WEBHOOK_SECRET"))
        bot.run_webhook(host=os.getenv("TSS_HOST", "0.0.0.0"), port=int(os.getenv("TSS_PORT", "8080")), path=os.getenv("TSS_WEBHOOK_PATH", "/telegram"), secret_token=os.getenv("TSS_WEBHOOK_SECRET"))
    else:
        bot.run()


if __name__ == "__main__":
    main()
