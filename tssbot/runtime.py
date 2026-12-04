from __future__ import annotations

import json
import logging
import os
import re
import time
from queue import Queue
from threading import Event, Thread, Lock, Semaphore
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from typing import Any

from .dsl import Call, Reference, TSSDocument
from .extensions import DSLRegistry, FileUpload, default_registry
from .middleware import StopDispatch
from .models import decode_object, to_plain, TelegramObject
from .schema import SchemaRegistry
from .storage import FSMContext, MemoryStorage, Storage

logger = logging.getLogger("tssbot")


class TelegramAPIError(RuntimeError):
    def __init__(self, message: str, error_code: int | None = None, parameters: dict | None = None):
        super().__init__(message)
        self.error_code = error_code
        self.parameters = parameters or {}
        self.retry_after = self.parameters.get("retry_after")


def _lookup(value: Any, context: dict[str, Any], registry: DSLRegistry) -> Any:
    if isinstance(value, Reference):
        current: Any = context
        for part in value.path.split("."):
            if isinstance(current, dict):
                current = current.get(part)
            else:
                return None
        return current
    if isinstance(value, Call):
        args = tuple(_lookup(item, context, registry) for item in value.args)
        function = registry.functions.get(value.name)
        return function(*args) if function else Call(value.name, args)
    if isinstance(value, list):
        return [_lookup(item, context, registry) for item in value]
    if isinstance(value, dict):
        return {key: _lookup(item, context, registry) for key, item in value.items()}
    return value


def _encode_param(value: Any) -> str | int | float | None:
    if isinstance(value, FileUpload):
        return value.path
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return value


@dataclass(slots=True)
class Update:
    raw: dict

    @property
    def message(self) -> dict:
        for key in ("message", "edited_message", "channel_post", "edited_channel_post", "business_message", "edited_business_message"):
            if self.raw.get(key):
                return self.raw[key]
        return {}

    @property
    def text(self) -> str:
        return str(self.message.get("text") or self.message.get("caption") or (self.raw.get("inline_query") or {}).get("query") or "")

    @property
    def chat_id(self) -> int | None:
        if self.message.get("chat"):
            return self.message["chat"].get("id")
        for key in ("my_chat_member", "chat_member", "chat_join_request"):
            chat = (self.raw.get(key) or {}).get("chat")
            if chat:
                return chat.get("id")
        callback = self.raw.get("callback_query") or {}
        return (callback.get("message") or {}).get("chat", {}).get("id")

    @property
    def user_id(self) -> int | None:
        candidates = [self.message.get("from"), (self.raw.get("callback_query") or {}).get("from"),
                      (self.raw.get("inline_query") or {}).get("from"), (self.raw.get("shipping_query") or {}).get("from"),
                      (self.raw.get("pre_checkout_query") or {}).get("from"), (self.raw.get("chat_join_request") or {}).get("from"),
                      (self.raw.get("my_chat_member") or {}).get("from"), (self.raw.get("chat_member") or {}).get("from"),
                      (self.raw.get("business_connection") or {}).get("user")]
        return next(((item or {}).get("id") for item in candidates if item), None)

    @property
    def callback_data(self) -> str | None:
        return (self.raw.get("callback_query") or {}).get("data")

    def context(self) -> dict[str, Any]:
        message = self.message
        return {"event": {
            **self.raw,
            "chat": message.get("chat") or {},
            "user": message.get("from") or (self.raw.get("callback_query") or {}).get("from") or {},
            "message": message,
            "chat_id": self.chat_id,
            "user_id": self.user_id,
            "text": self.text,
            "callback_data": self.callback_data,
            "inline_query": self.raw.get("inline_query") or {},
            "shipping_query": self.raw.get("shipping_query") or {},
            "pre_checkout_query": self.raw.get("pre_checkout_query") or {},
            "chat_join_request": self.raw.get("chat_join_request") or {},
            "poll": self.raw.get("poll") or {},
            "my_chat_member": self.raw.get("my_chat_member") or {},
        }}


class TelegramClient:
    def __init__(self, token: str, schema: SchemaRegistry | None = None, timeout: int = 40, api_base: str = "https://api.telegram.org", strict_validation: bool = False, retries: int = 3):
        if not token:
            raise ValueError("A Telegram bot token is required")
        self.base_url = f"{api_base.rstrip('/')}/bot{token}"
        self.timeout = timeout
        self.schema = schema or SchemaRegistry().load()
        self.strict_validation = strict_validation
        self.retries = retries

    def _request(self, method: str, params: dict[str, Any]):
        files = {key: value for key, value in params.items() if isinstance(value, FileUpload)}
        if not files:
            body = urlencode({key: _encode_param(value) for key, value in params.items() if value is not None}).encode()
            request = Request(f"{self.base_url}/{method}", data=body, method="POST")
            request.add_header("Content-Type", "application/x-www-form-urlencoded")
        else:
            boundary = "----TSSFrameworkBoundary7MA4YWxkTrZu0gW"
            chunks: list[bytes] = []
            for key, value in params.items():
                if value is None:
                    continue
                if key in files:
                    upload: FileUpload = value
                    path = Path(upload.path)
                    if not path.is_file() or path.is_symlink():
                        raise ValueError(f"Upload path is not a regular file: {path}")
                    filename = upload.filename or path.name
                    if any(ord(char) < 32 or char in '\r\n"\\' for char in filename):
                        raise ValueError("Upload filename contains unsafe control characters")
                    if path.stat().st_size > 50 * 1024 * 1024:
                        raise ValueError("Upload exceeds the 50 MiB safety limit")
                    chunks += [f"--{boundary}\r\n".encode(), f'Content-Disposition: form-data; name="{key}"; filename="{filename}"\r\n\r\n'.encode(), path.read_bytes(), b"\r\n"]
                else:
                    chunks += [f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n".encode(), str(_encode_param(value)).encode(), b"\r\n"]
            chunks.append(f"--{boundary}--\r\n".encode())
            request = Request(f"{self.base_url}/{method}", data=b"".join(chunks), method="POST")
            request.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
        with urlopen(request, timeout=self.timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if not payload.get("ok"):
            raise TelegramAPIError(payload.get("description", "Telegram API request failed"), payload.get("error_code"), payload.get("parameters"))
        return decode_object(payload.get("result"))

    def call(self, method: str, **params):
        canonical = self.schema.validate(method, params, strict=self.strict_validation)
        for attempt in range(self.retries + 1):
            try:
                return self._request(canonical, params)
            except TelegramAPIError as exc:
                if attempt >= self.retries:
                    raise
                delay = min(float(exc.retry_after or min(2 ** attempt, 30)), 60.0)
                time.sleep(delay)
            except (HTTPError, URLError, TimeoutError, OSError):
                if attempt >= self.retries:
                    raise
                time.sleep(min(2 ** attempt, 30))

    def __getattr__(self, method: str):
        return lambda **params: self.call(method, **params)

    def download_file(self, file_id: str, destination: str) -> str:
        meta = self.getFile(file_id=file_id)
        file_path = meta.file_path if isinstance(meta, TelegramObject) else meta.get("file_path")
        if not file_path:
            raise TelegramAPIError("getFile returned no file_path")
        url = f"{self.base_url.split('/bot', 1)[0]}/file/{self.base_url.split('/bot', 1)[1].split('/', 1)[0]}/{file_path}"
        max_bytes = 20 * 1024 * 1024
        with urlopen(url, timeout=self.timeout) as response:
            length = int(response.headers.get("Content-Length", "0") or 0)
            if length > max_bytes:
                raise TelegramAPIError("Downloaded file exceeds the 20 MiB safety limit")
            with Path(destination).open("wb") as output:
                total = 0
                while chunk := response.read(64 * 1024):
                    total += len(chunk)
                    if total > max_bytes:
                        raise TelegramAPIError("Downloaded file exceeds the 20 MiB safety limit")
                    output.write(chunk)
        return destination


class TSSBot:
    def __init__(self, token: str, document: TSSDocument, poll_timeout: int = 30, schema_url: str | None = None, registry: DSLRegistry | None = None, storage: Storage | None = None, strict_validation: bool = False):
        schema = SchemaRegistry(schema_url or str(document.config.get("schema_url") or SchemaRegistry().schema_url)).load()
        logger.info("Loaded external Telegram schema %s", schema.version)
        strict = bool(document.config.get("strict_validation", strict_validation))
        self.client = TelegramClient(
            token,
            schema=schema,
            timeout=int(document.config.get("api_timeout", 40) or 40),
            retries=max(0, min(int(document.config.get("retries", 3) or 3), 10)),
            strict_validation=strict,
        )
        self.document = document
        self.handlers = document.handlers
        self.poll_timeout = max(1, min(int(document.config.get("poll_timeout", poll_timeout) or poll_timeout), 60))
        self.registry = registry or default_registry()
        self._owns_storage = storage is None
        self.storage = storage or MemoryStorage()
        self.running = False
        self.dead_letters: list[dict] = []
        self._chat_locks: dict[int, Lock] = {}
        self._chat_lock_refs: dict[int, int] = {}
        self._chat_locks_guard = Lock()
        self._dedupe_guard = Lock()
        self._webhook_server: ThreadingHTTPServer | None = None
        self.metrics = {"processed_updates": 0, "failed_updates": 0, "duplicate_updates": 0, "dead_letters": 0}
        self._metrics_lock = Lock()

    def _metric(self, name: str, amount: int = 1) -> None:
        if not hasattr(self, "_metrics_lock"):
            self._metrics_lock = Lock()
        with self._metrics_lock:
            if not hasattr(self, "metrics"):
                self.metrics = {}
            self.metrics[name] = self.metrics.get(name, 0) + amount

    def _dispatch_ordered(self, raw: dict) -> None:
        """Serialize updates for one chat while allowing unrelated chats in parallel."""
        chat_id = Update(raw).chat_id
        if chat_id is None:
            self.dispatch(Update(raw))
            return
        with self._chat_locks_guard:
            if not hasattr(self, "_chat_lock_refs"):
                self._chat_lock_refs = {}
            lock = self._chat_locks.setdefault(int(chat_id), Lock())
            self._chat_lock_refs[int(chat_id)] = self._chat_lock_refs.get(int(chat_id), 0) + 1
        try:
            with lock:
                self.dispatch(Update(raw))
        finally:
            with self._chat_locks_guard:
                remaining = self._chat_lock_refs.get(int(chat_id), 1) - 1
                if remaining <= 0:
                    self._chat_lock_refs.pop(int(chat_id), None)
                    self._chat_locks.pop(int(chat_id), None)
                else:
                    self._chat_lock_refs[int(chat_id)] = remaining

    def _matches(self, matcher: Any, update: Update, context: dict[str, Any]) -> bool:
        if not isinstance(matcher, Call):
            return True
        args = tuple(_lookup(item, context, self.registry) for item in matcher.args)
        if matcher.name in self.registry.matchers:
            return bool(self.registry.matchers[matcher.name](update, *args))
        if matcher.name == "command":
            pattern = str(args[0]) if args else ""
            expected_parts = pattern.lstrip("/").split()
            actual_parts = update.text.split()
            if not update.text.startswith("/") or not actual_parts:
                return False
            actual = actual_parts[0].split("@", 1)[0].lstrip("/").lower()
            expected = expected_parts[0].lower() if expected_parts else ""
            if actual != expected:
                return False
            context["event"]["args"] = actual_parts[1:]
            for index, token in enumerate(expected_parts[1:]):
                if token.startswith("<") and token.endswith(">") and index + 1 < len(actual_parts):
                    context["event"][token[1:-1]] = actual_parts[index + 1]
            return True
        if matcher.name == "regex":
            pattern = str(args[0]) if args else ""
            if len(pattern) > 2048 or len(update.text) > 8192:
                return False
            try:
                match = re.search(pattern, update.text)
            except re.error:
                return False
            if match:
                context["event"]["groups"] = list(match.groups())
                context["event"]["groupdict"] = match.groupdict()
            return match is not None
        if matcher.name == "callback":
            return update.callback_data == (args[0] if args else None)
        if matcher.name == "callback_prefix":
            return bool(update.callback_data and args and update.callback_data.startswith(str(args[0])))
        if matcher.name == "text":
            return update.text == (args[0] if args else "")
        if matcher.name == "state":
            return context.get("state") == (args[0] if args else None)
        if matcher.name == "update":
            return bool(args and args[0] in update.raw)
        return False

    def _filters_match(self, handler, update: Update, context: dict[str, Any]) -> bool:
        filters = handler.properties
        message = update.message
        chat = message.get("chat") or {}
        user = context["event"].get("user") or {}
        if filters.get("chat_type") and chat.get("type") != filters["chat_type"]:
            return False
        if filters.get("chat_id") is not None and chat.get("id") != filters["chat_id"]:
            return False
        if filters.get("user_id") is not None and user.get("id") != filters["user_id"]:
            return False
        if filters.get("has_text") is True and not update.text:
            return False
        if filters.get("has_photo") is True and not message.get("photo"):
            return False
        if filters.get("has_document") is True and not message.get("document"):
            return False
        if filters.get("has_audio") is True and not message.get("audio"):
            return False
        if filters.get("private") is True and chat.get("type") != "private":
            return False
        if filters.get("group") is True and chat.get("type") not in {"group", "supergroup"}:
            return False
        if filters.get("channel") is True and chat.get("type") != "channel":
            return False
        if filters.get("admin") is True:
            if not update.chat_id or not update.user_id:
                return False
            member = self.client.getChatMember(chat_id=update.chat_id, user_id=update.user_id)
            status = member.status if isinstance(member, TelegramObject) else member.get("status")
            if status not in {"creator", "administrator"}:
                return False
        conversation = filters.get("conversation")
        if conversation is not None and context.get("conversation") != conversation:
            return False
        step = filters.get("step")
        if step is not None and context.get("conversation_step") != step:
            return False
        return True

    def _conversation_action(self, params: dict[str, Any], fsm: FSMContext, context: dict[str, Any]) -> None:
        """Apply a conversation lifecycle action to the user's FSM record."""
        start = params.get("start")
        if start is not None:
            name = str(start)
            conversation = self.document.conversations.get(name)
            if conversation is None:
                raise ValueError(f"Unknown conversation: {name}")
            step = params.get("step", conversation.initial)
            if step is not None and step not in conversation.steps:
                raise ValueError(f"Unknown step {step!r} in conversation {name!r}")
            fsm.update(conversation=name, conversation_step=step)
            context["conversation"], context["conversation_step"] = name, step
        if "next" in params:
            name = context.get("conversation")
            conversation = self.document.conversations.get(str(name)) if name else None
            step = params["next"]
            if conversation is None:
                raise ValueError("Cannot advance a conversation that has not started")
            if context.get("conversation_step") in conversation.terminal:
                raise ValueError(f"Conversation {conversation.name!r} is already at a terminal step")
            if step not in conversation.steps:
                raise ValueError(f"Unknown step {step!r} in conversation {conversation.name!r}")
            fsm.update(conversation_step=step)
            context["conversation_step"] = step
        if "step" in params and start is None:
            name = context.get("conversation")
            conversation = self.document.conversations.get(str(name)) if name else None
            step = params["step"]
            if conversation is None:
                raise ValueError("Cannot set a step before starting a conversation")
            if step not in conversation.steps:
                raise ValueError(f"Unknown step {step!r} in conversation {conversation.name!r}")
            fsm.update(conversation_step=step)
            context["conversation_step"] = step
        if params.get("end") is True or params.get("clear") is True:
            fsm.update(conversation=None, conversation_step=None)
            context["conversation"], context["conversation_step"] = None, None

    def dispatch(self, update: Update) -> None:
        context = update.context()
        update_id = update.raw.get("update_id")
        if update_id is not None:
            dedupe_key = f"__update__:{update_id}"
            previous = self.storage.get(dedupe_key)
            if previous.get("done") and time.time() - float(previous.get("at", 0)) < 86400:
                self._metric("duplicate_updates")
                return
        state_key = f"{update.chat_id}:{update.user_id}"
        fsm = FSMContext(self.storage, state_key)
        context["state"] = fsm.state
        context["fsm"] = fsm
        fsm_data = fsm.get_data()
        context["conversation"] = fsm_data.get("conversation")
        context["conversation_step"] = fsm_data.get("conversation_step")
        for handler in self.handlers:
            required_state = handler.properties.get("state")
            if required_state is not None and required_state != fsm.state:
                continue
            if not self._filters_match(handler, update, context):
                continue
            if not self._matches(handler.matcher, update, context):
                continue
            try:
                for middleware in self.registry.middleware:
                    middleware("before", handler, update, context)
                for action in handler.actions:
                    params = {key: _lookup(value, context, self.registry) for key, value in action.params.items()}
                    if action.method == "fsm":
                        if "state" in params:
                            fsm.set_state(params["state"])
                            context["state"] = params["state"]
                        if params.get("clear") is True:
                            fsm.set_state(None)
                            context["state"] = None
                        if isinstance(params.get("data"), dict):
                            fsm.update(**params["data"])
                        extra = {key: value for key, value in params.items() if key not in {"state", "clear", "data"}}
                        if extra:
                            fsm.update(**extra)
                        continue
                    if action.method == "conversation":
                        self._conversation_action(params, fsm, context)
                        continue
                    if action.method == "send_message" and "chat_id" not in params and update.chat_id:
                        params["chat_id"] = update.chat_id
                    if action.method == "answer_callback_query" and "callback_query_id" not in params:
                        callback_id = update.raw.get("callback_query", {}).get("id")
                        if callback_id:
                            params["callback_query_id"] = callback_id
                    context["result"] = self.client.call(action.method, **params)
                for middleware in self.registry.middleware:
                    middleware("after", handler, update, context)
            except StopDispatch:
                logger.debug("Middleware stopped handler %s", handler.name)
                continue
        if update_id is not None:
            self._mark_update_done(update_id)
        self._metric("processed_updates")

    def run(self) -> None:
        me = self.client.getMe()
        logger.info("TSS bot started as @%s", me.get("username", "unknown"))
        self.running = True
        offset = None
        worker_count = max(1, min(int(self.document.config.get("workers", 1) or 1), 64))
        queue: Queue[dict | None] = Queue(maxsize=max(1, min(int(self.document.config.get("queue_size", 1000) or 1000), 10000)))
        stop_event = Event()

        def worker() -> None:
            while not stop_event.is_set():
                item = queue.get()
                if item is None:
                    queue.task_done()
                    break
                try:
                    try:
                        self._dispatch_ordered(item)
                    except Exception:
                        logger.exception("Update failed; placing it in the dead-letter queue")
                        self._metric("failed_updates")
                        self.dead_letters.append(item)
                        self._metric("dead_letters")
                        dead_id = item.get("update_id", f"time-{time.time_ns()}")
                        self._store_dead_letter(dead_id, item)
                        max_dead = int(self.document.config.get("dead_letter_limit", 1000) or 1000)
                        del self.dead_letters[:-max_dead]
                finally:
                    queue.task_done()

        workers = [Thread(target=worker, daemon=True, name=f"tss-worker-{i}") for i in range(max(1, worker_count))]
        for worker_thread in workers:
            worker_thread.start()
        while self.running:
            try:
                updates = self.client.getUpdates(offset=offset, timeout=self.poll_timeout)
                for item in updates:
                    raw = to_plain(item)
                    offset = raw["update_id"] + 1
                    while self.running:
                        try:
                            queue.put(raw, timeout=0.5)
                            break
                        except Exception:
                            continue
            except KeyboardInterrupt:
                self.running = False
                logger.info("TSS bot stopped")
            except Exception:
                logger.exception("Polling error; retrying")
        stop_event.set()
        for _ in workers:
            queue.put(None)
        queue.join()
        for worker_thread in workers:
            worker_thread.join(timeout=2)

    def set_webhook(self, url: str, secret_token: str | None = None, **params):
        values = {"url": url, **params}
        if secret_token is not None:
            values["secret_token"] = secret_token
        return self.client.setWebhook(**values)

    def run_webhook(self, host: str = "127.0.0.1", port: int = 8080, path: str = "/telegram", secret_token: str | None = None, max_body_size: int = 4 * 1024 * 1024) -> None:
        bot = self
        if not path.startswith("/") or "?" in path or "#" in path:
            raise ValueError("Webhook path must be an absolute path without query or fragment")
        if max_body_size <= 0 or max_body_size > 16 * 1024 * 1024:
            raise ValueError("max_body_size must be between 1 byte and 16 MiB")
        bot.running = True
        config = getattr(getattr(self, "document", None), "config", {})
        max_concurrency = max(1, min(int(config.get("webhook_concurrency", 32) or 32), 256))
        request_slots = Semaphore(max_concurrency)

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                request_path = self.path.split("?", 1)[0]
                if request_path not in {"/health", "/ready", "/metrics"}:
                    self.send_response(404); self.end_headers(); return
                payload = {"status": "ok", "ready": bool(bot.running or self.path == "/health"), "schema": bot.client.schema.version}
                if request_path == "/metrics":
                    if not hasattr(bot, "_metrics_lock"):
                        bot._metrics_lock = Lock()
                    with bot._metrics_lock:
                        payload = {"metrics": dict(getattr(bot, "metrics", {}))}
                body = json.dumps(payload).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

            def do_POST(self):
                if not request_slots.acquire(blocking=False):
                    self.send_response(503); self.end_headers(); return
                try:
                    self._do_post_inner()
                finally:
                    request_slots.release()

            def _do_post_inner(self):
                self.connection.settimeout(10)
                if self.path.split("?", 1)[0] != path or not secret_token or self.headers.get("X-Telegram-Bot-Api-Secret-Token") != secret_token:
                    self.send_response(404); self.end_headers(); return
                if self.headers.get("Transfer-Encoding"):
                    self.send_response(411); self.end_headers(); return
                try:
                    size = int(self.headers.get("Content-Length", "-1"))
                except ValueError:
                    size = -1
                if size <= 0:
                    self.send_response(400); self.end_headers(); return
                if size > max_body_size:
                    self.send_response(413); self.end_headers(); return
                try:
                    payload = json.loads(self.rfile.read(size))
                    if not isinstance(payload, dict):
                        raise ValueError("update must be a JSON object")
                    bot._dispatch_ordered(payload)
                    self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
                except Exception:
                    logger.exception("Webhook update failed")
                    bot._metric("failed_updates")
                    if isinstance(locals().get("payload"), dict):
                        bot._metric("dead_letters")
                        dead_id = payload.get("update_id", f"webhook-{time.time_ns()}")
                        bot._store_dead_letter(dead_id, payload)
                    self.send_response(500); self.end_headers()
            def log_message(self, *_):
                return

        logger.info("TSS webhook listening on %s:%s%s", host, port, path)
        ThreadingHTTPServer.allow_reuse_address = True
        ThreadingHTTPServer.daemon_threads = True
        server = ThreadingHTTPServer((host, port), Handler)
        self._webhook_server = server
        try:
            server.serve_forever()
        finally:
            bot.running = False
            self._webhook_server = None
            server.server_close()

    def stop(self) -> None:
        self.running = False
        if self._webhook_server is not None:
            self._webhook_server.shutdown()

    def close(self) -> None:
        """Stop transports and close framework-owned persistent storage."""
        self.stop()
        if self._owns_storage and hasattr(self.storage, "close"):
            self.storage.close()

    def _store_dead_letter(self, dead_id: Any, item: dict) -> None:
        config = getattr(getattr(self, "document", None), "config", {})
        limit = max(0, min(int(config.get("dead_letter_limit", 1000) or 1000), 10000))
        if limit == 0:
            return
        key = f"__dead_letter__:{dead_id}"
        index_key = "__dead_letter_index__"
        index = self.storage.get(index_key).get("ids", [])
        index = [value for value in index if value != str(dead_id)] + [str(dead_id)]
        for old in index[:-limit]:
            self.storage.delete(f"__dead_letter__:{old}")
        self.storage.set(key, item)
        self.storage.set(index_key, {"ids": index[-limit:]})

    def _mark_update_done(self, update_id: Any) -> None:
        """Persist bounded, expiring dedupe state for polling restarts."""
        index_key = "__update_index__"
        if not hasattr(self, "_dedupe_guard"):
            self._dedupe_guard = Lock()
        with self._dedupe_guard:
            value = self.storage.get(index_key)
            ids = [str(item) for item in value.get("ids", []) if str(item) != str(update_id)]
            ids.append(str(update_id))
            limit = max(100, min(int(self.document.config.get("dedupe_limit", 10000) or 10000), 50000))
            for old in ids[:-limit]:
                self.storage.delete(f"__update__:{old}")
            self.storage.set(f"__update__:{update_id}", {"done": True, "at": time.time()})
            self.storage.set(index_key, {"ids": ids[-limit:]})


def token_from_document(document: TSSDocument) -> str:
    token = document.config.get("token")
    if isinstance(token, Call) and token.name == "env" and token.args:
        return os.environ.get(str(token.args[0]), "")
    return str(token or "")
