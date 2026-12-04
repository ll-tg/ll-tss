"""Safe presentation-only RichMessage builders for Telegram text and keyboards."""
from __future__ import annotations

from html import escape
from typing import Any, Iterable

MAX_TEXT = 4096
MAX_ROWS = 100
MAX_COLUMNS = 20
MAX_CALLBACK = 64


def _text(value: Any) -> str:
    return escape(str(value), quote=False)


def _limit(value: str, limit: int = MAX_TEXT) -> str:
    return value if len(value) <= limit else value[: max(0, limit - 1)] + "…"


def table(headers: Iterable[Any], rows: Iterable[Iterable[Any]], *, separator: str = " | ") -> str:
    heads = [_text(item) for item in list(headers)[:MAX_COLUMNS]]
    data = [[_text(item) for item in list(row)[:MAX_COLUMNS]] for row in list(rows)[:MAX_ROWS]]
    widths = [len(heads[index]) for index in range(len(heads))]
    for row in data:
        widths += [0] * (len(row) - len(widths))
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(value))
    def line(row):
        return separator.join(value.ljust(widths[index]) for index, value in enumerate(row))
    output = [line(heads)] if heads else []
    if heads:
        output.append(separator.join("-" * width for width in widths))
    output.extend(line(row) for row in data)
    return _limit("\n".join(output))


def list_(items: Iterable[Any], *, style: str = "bullet", start: int = 1) -> str:
    values = list(items)[:MAX_ROWS]
    lines = []
    for index, item in enumerate(values, start=start):
        prefix = f"{index}. " if style == "numbered" else ("- " if style == "dash" else "• ")
        lines.append(prefix + _text(item))
    return _limit("\n".join(lines))


def section(title: Any, body: Any) -> str:
    return _limit(f"<b>{_text(title)}</b>\n{_text(body)}")


def badge(label: Any, value: Any) -> str:
    return _limit(f"<b>{_text(label)}:</b> {_text(value)}")


def progress(value: float, total: float = 100, width: int = 10) -> str:
    width = max(1, min(int(width), 40))
    ratio = 0 if total <= 0 else max(0.0, min(float(value) / float(total), 1.0))
    filled = round(ratio * width)
    return f"[{'█' * filled}{'░' * (width - filled)}] {round(ratio * 100)}%"


def _callback(value: Any) -> str:
    result = str(value)
    if len(result.encode()) > MAX_CALLBACK:
        raise ValueError(f"callback data exceeds Telegram's {MAX_CALLBACK}-byte limit")
    return result


def button(text: Any, callback: Any, *, prefix: str = "tss") -> dict[str, str]:
    return {"text": _limit(_text(text), 128), "callback_data": _callback(f"{prefix}:{callback}")}


def toggle(label: Any, key: Any, enabled: bool = False, *, prefix: str = "tss") -> dict[str, list[list[dict[str, str]]]]:
    state = "on" if enabled else "off"
    return {"inline_keyboard": [[button(f"{label}: {'ON' if enabled else 'OFF'}", f"toggle:{key}:{state}", prefix=prefix)]]}


def select(label: Any, key: Any, options: Iterable[Any], selected: Any = None, *, prefix: str = "tss") -> dict:
    rows = [[button(f"{'✓ ' if str(option) == str(selected) else ''}{option}", f"select:{key}:{option}", prefix=prefix)] for option in list(options)[:MAX_ROWS]]
    return {"inline_keyboard": rows}


def pagination(page: int, pages: int, *, prefix: str = "tss") -> dict:
    page = max(1, min(int(page), max(1, int(pages))))
    rows = []
    if page > 1:
        rows.append(button("‹ Previous", f"page:{page - 1}", prefix=prefix))
    if page < pages:
        rows.append(button("Next ›", f"page:{page + 1}", prefix=prefix))
    return {"inline_keyboard": [rows] if rows else []}


def confirm(label: Any, key: Any, *, prefix: str = "tss") -> dict:
    return {"inline_keyboard": [[button(f"✓ {label}", f"confirm:{key}:yes", prefix=prefix), button("Cancel", f"confirm:{key}:no", prefix=prefix)]]}


def button_group(items: Iterable[dict[str, Any]], *, prefix: str = "tss") -> dict:
    return {"inline_keyboard": [[button(item.get("text", "Button"), item.get("callback", ""), prefix=prefix) for item in list(items)[:MAX_COLUMNS]]]}

FUNCTIONS = {
    "table": table, "list": list_, "section": section, "badge": badge,
    "progress": progress, "rich_button": button, "toggle": toggle,
    "select": select, "pagination": pagination, "confirm": confirm,
    "button_group": button_group,
}
