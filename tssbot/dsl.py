from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any


class TSSParseError(ValueError):
    """Raised when a .tss file is not valid."""


@dataclass(frozen=True, slots=True)
class Call:
    name: str
    args: tuple[Any, ...] = ()


@dataclass(frozen=True, slots=True)
class Reference:
    path: str


@dataclass(slots=True)
class Action:
    method: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class Handler:
    name: str
    matcher: Any = None
    actions: list[Action] = field(default_factory=list)
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class Conversation:
    name: str
    steps: list[str] = field(default_factory=list)
    initial: str | None = None
    terminal: list[str] = field(default_factory=list)
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class TSSDocument:
    config: dict[str, Any] = field(default_factory=dict)
    handlers: list[Handler] = field(default_factory=list)
    conversations: dict[str, Conversation] = field(default_factory=dict)


def _put_nested(target: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    current = target
    for part in parts[:-1]:
        current = current.setdefault(part, {})
    current[parts[-1]] = value


# A word may contain dots so both method.property and event.chat.id remain one value.
_TOKEN = re.compile(
    r"(?P<ws>\s+)|(?P<comment>//[^\n]*|#[^\n]*)|"
    r"(?P<string>\"(?:\\.|[^\"\\])*\")|(?P<number>-?(?:\d+\.\d+|\d+))|"
    r"(?P<word>/?[A-Za-z_][A-Za-z0-9_./-]*)|(?P<punct>[{}:;(),\[\]])"
)


def _location(source: str, position: int) -> str:
    line = source.count("\n", 0, position) + 1
    last_break = source.rfind("\n", 0, position)
    column = position - last_break
    return f"line {line}, column {column}"


def _tokens(source: str) -> list[tuple[str, str, int]]:
    result: list[tuple[str, str, int]] = []
    pos = 0
    for match in _TOKEN.finditer(source):
        if match.start() != pos and source[pos:match.start()].strip():
            raise TSSParseError(f"Unexpected syntax near {_location(source, pos)}: {source[pos:match.start()+20]!r}")
        pos = match.end()
        kind = match.lastgroup
        if kind not in {"ws", "comment"}:
            result.append((kind or "", match.group(), match.start()))
    if source[pos:].strip():
        raise TSSParseError(f"Unexpected syntax near {_location(source, pos)}: {source[pos:pos+30]!r}")
    return result


def _unquote(value: str) -> str:
    try:
        return json.loads(value)
    except Exception as exc:
        raise TSSParseError(f"Invalid string literal: {value}") from exc


class Parser:
    def __init__(self, source: str):
        self.source = source
        self.items = _tokens(source)
        self.index = 0

    def _peek(self, value: str | None = None):
        item = self.items[self.index] if self.index < len(self.items) else None
        return item if value is None or item is None or item[1] == value else None

    def _take(self):
        if self.index >= len(self.items):
            raise TSSParseError(f"Unexpected end of file near {_location(self.source, len(self.source))}")
        item = self.items[self.index]
        self.index += 1
        return item

    def _expect(self, value: str):
        item = self._take()
        if item[1] != value:
            raise TSSParseError(f"Expected {value!r} near {_location(self.source, item[2])}, got {item[1]!r}")
        return item

    def _value(self) -> Any:
        kind, value, position = self._take()
        if kind == "string":
            return _unquote(value)
        if kind == "number":
            return float(value) if "." in value else int(value)
        if kind == "word":
            if self._peek("("):
                self._take()
                args: list[Any] = []
                if not self._peek(")"):
                    while True:
                        args.append(self._value())
                        if not self._peek(","):
                            break
                        self._take()
                self._expect(")")
                return Call(value, tuple(args))
            if value == "true":
                return True
            if value == "false":
                return False
            if value in {"null", "none"}:
                return None
            if value.startswith("event.") or value.startswith("bot."):
                return Reference(value)
            return value
        if value == "[":
            values: list[Any] = []
            if not self._peek("]"):
                while True:
                    values.append(self._value())
                    if not self._peek(","):
                        break
                    self._take()
            self._expect("]")
            return values
        raise TSSParseError(f"Expected a value near {_location(self.source, position)}")

    def _block(self, name: str) -> tuple[dict[str, Any], list[Action]]:
        self._expect("{")
        values: dict[str, Any] = {}
        actions: dict[str, Action] = {}
        while not self._peek("}"):
            key_kind, key, key_pos = self._take()
            if key_kind != "word":
                raise TSSParseError(f"Expected a property name near {_location(self.source, key_pos)}")
            self._expect(":")
            parsed = self._value()
            self._expect(";")
            if "." in key:
                method, field = key.split(".", 1)
                action = actions.setdefault(method, Action(method))
                _put_nested(action.params, field, parsed)
            else:
                values[key] = parsed
        self._expect("}")
        return values, list(actions.values())

    def parse(self) -> TSSDocument:
        document = TSSDocument()
        while self.index < len(self.items):
            kind, name, position = self._take()
            if kind != "word":
                raise TSSParseError(f"Expected a block name near {_location(self.source, position)}")
            values, actions = self._block(name)
            if name == "bot":
                document.config.update(values)
                continue
            if name.startswith("conversation."):
                conversation_name = name.split(".", 1)[1]
                steps = values.get("steps", [])
                if isinstance(steps, str):
                    steps = [steps]
                terminal = values.get("terminal", [])
                if isinstance(terminal, str):
                    terminal = [terminal]
                document.conversations[conversation_name] = Conversation(
                    conversation_name, list(steps), values.get("initial"), list(terminal), values,
                )
                continue
            # Legacy shorthand: start { command: start; text: "Hello"; }
            if "text" in values and not actions:
                command = str(values.get("command", name)).lstrip("/")
                actions = [Action("send_message", {"text": values["text"]})]
                values["on"] = Call("command", (f"/{command}",))
            matcher = values.pop("on", None)
            document.handlers.append(Handler(name, matcher, actions, values))
        return document


def parse(source: str) -> TSSDocument:
    return Parser(source).parse()


def load(path: str) -> TSSDocument:
    with open(path, "r", encoding="utf-8") as file:
        return parse(file.read())
