from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterator


@dataclass(slots=True)
class TelegramObject:
    """Schema-friendly response object; unknown future fields are preserved."""

    data: dict[str, Any]

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        if name in self.data:
            return self.data[name]
        raise AttributeError(name)

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def __iter__(self) -> Iterator[str]:
        return iter(self.data)

    def to_dict(self) -> dict[str, Any]:
        return {key: to_plain(value) for key, value in self.data.items()}


def to_plain(value: Any) -> Any:
    if isinstance(value, TelegramObject):
        return value.to_dict()
    if isinstance(value, list):
        return [to_plain(item) for item in value]
    if isinstance(value, dict):
        return {key: to_plain(item) for key, item in value.items()}
    return value


def decode_object(value: Any, type_name: str | None = None) -> Any:
    if isinstance(value, list):
        return [decode_object(item) for item in value]
    if isinstance(value, dict):
        return TelegramObject({key: decode_object(item) for key, item in value.items()})
    return value
