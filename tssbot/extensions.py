from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import importlib


@dataclass(frozen=True, slots=True)
class FileUpload:
    path: str
    filename: str | None = None


@dataclass(slots=True)
class DSLRegistry:
    """Small plugin surface for building custom TSS DSLs."""

    functions: dict[str, Callable[..., Any]] = field(default_factory=dict)
    matchers: dict[str, Callable[..., bool]] = field(default_factory=dict)
    middleware: list[Callable[..., Any]] = field(default_factory=list)

    def value(self, name: str, function: Callable[..., Any]) -> "DSLRegistry":
        self.functions[name] = function
        return self

    def matcher(self, name: str, function: Callable[..., bool]) -> "DSLRegistry":
        self.matchers[name] = function
        return self

    def use(self, middleware: Callable[..., Any]) -> "DSLRegistry":
        self.middleware.append(middleware)
        return self

    def load_plugin(self, module_name: str) -> "DSLRegistry":
        module = importlib.import_module(module_name)
        hook = getattr(module, "setup", None) or getattr(module, "register", None)
        if hook is None:
            raise ImportError(f"Plugin {module_name!r} must export setup(registry) or register(registry)")
        result = hook(self)
        return result if isinstance(result, DSLRegistry) else self


def _button(text: str, callback_data: str | None = None) -> dict[str, Any]:
    item = {"text": text}
    if callback_data is not None:
        item["callback_data"] = callback_data
    return item


def _reply_button(text: str, request_contact: bool = False, request_location: bool = False) -> dict[str, Any]:
    item = {"text": text}
    if request_contact:
        item["request_contact"] = True
    if request_location:
        item["request_location"] = True
    return item


def default_registry() -> DSLRegistry:
    registry = DSLRegistry()
    from .richmessage import FUNCTIONS as rich_functions
    registry.value("file", lambda path, filename=None: FileUpload(str(path), filename))
    registry.value("json", lambda value: value)
    registry.value("button", _button)
    registry.value("url_button", lambda text, url: {"text": text, "url": url})
    registry.value("web_app", lambda url: {"web_app": {"url": url}})
    registry.value("login_url", lambda url: {"login_url": {"url": url}})
    registry.value("copy_text", lambda text: {"copy_text": {"text": text}})
    registry.value("callback_game", lambda: {"callback_game": {}})
    registry.value("pay_button", lambda text: {"text": text, "pay": True})
    registry.value("reply_button", _reply_button)
    registry.value("keyboard", lambda rows, resize_keyboard=True, one_time_keyboard=False: {
        "keyboard": rows, "resize_keyboard": resize_keyboard, "one_time_keyboard": one_time_keyboard,
    })
    registry.value("inline_keyboard", lambda rows: {"inline_keyboard": rows})
    registry.value("remove_keyboard", lambda: {"remove_keyboard": True})
    registry.value("force_reply", lambda selective=False: {"force_reply": True, "selective": selective})
    registry.value("file_id", lambda value: value)
    registry.value("input_file", lambda path: FileUpload(str(Path(path))))
    registry.value("photo", lambda path: FileUpload(str(Path(path))))
    registry.value("document", lambda path: FileUpload(str(Path(path))))
    registry.value("audio", lambda path: FileUpload(str(Path(path))))
    registry.value("video", lambda path: FileUpload(str(Path(path))))
    registry.value("voice", lambda path: FileUpload(str(Path(path))))
    registry.value("video_note", lambda path: FileUpload(str(Path(path))))
    registry.value("media_photo", lambda media, caption=None: {"type": "photo", "media": media, **({"caption": caption} if caption is not None else {})})
    registry.value("media_video", lambda media, caption=None: {"type": "video", "media": media, **({"caption": caption} if caption is not None else {})})
    registry.value("media_group", lambda items: items)
    registry.value("inline_article", lambda result_id, title, message: {
        "type": "article", "id": result_id, "title": title,
        "input_message_content": {"message_text": message},
    })
    registry.value("inline_photo", lambda result_id, photo_url, thumbnail_url=None: {
        "type": "photo", "id": result_id, "photo_url": photo_url,
        "thumbnail_url": thumbnail_url or photo_url,
    })
    registry.value("location", lambda latitude, longitude: {"latitude": latitude, "longitude": longitude})
    registry.value("contact", lambda phone_number, first_name, last_name=None: {
        "phone_number": phone_number, "first_name": first_name, **({"last_name": last_name} if last_name else {}),
    })
    registry.value("poll_options", lambda *options: list(options))
    for name, function in rich_functions.items():
        registry.value(name, function)
    return registry
