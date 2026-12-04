from __future__ import annotations

from dataclasses import dataclass
import json
from urllib.request import Request, urlopen
from urllib.parse import urlsplit, urlunsplit
from typing import Any


DEFAULT_SCHEMA_URL = "https://raw.githubusercontent.com/ll-tg/api/main/api.min.json"
OFFICIAL_API_URL = "https://core.telegram.org/bots/api"


def _snake(name: str) -> str:
    out = []
    for char in name:
        if char.isupper():
            out.extend(("_", char.lower()))
        else:
            out.append(char)
    return "".join(out).lstrip("_")


def _camel(name: str) -> str:
    return "".join(part.capitalize() if index else part for index, part in enumerate(name.split("_")))


def _split_union(type_text: str) -> list[str]:
    return [part.strip() for part in type_text.split(" or ") if part.strip()]


def _type_matches(value: Any, types: list[str]) -> bool:
    """Match schema declarations, including recursive arrays and unions."""
    if not types or value is None:
        return True
    return any(_single_type_matches(value, option) for declared in types for option in _split_union(declared))


def _single_type_matches(value: Any, declared: str) -> bool:
    text = declared.strip()
    if text.lower().startswith("array of "):
        return isinstance(value, list) and all(_single_type_matches(item, text[9:].strip()) for item in value)
    primitive = text.lower()
    if primitive in {"integer", "int"}:
        return isinstance(value, int) and not isinstance(value, bool)
    if primitive in {"boolean", "bool", "true"}:
        return isinstance(value, bool)
    if primitive in {"float", "double", "number"}:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if primitive in {"string", "str"}:
        return isinstance(value, str)
    if primitive in {"object", "json"}:
        return isinstance(value, dict)
    return isinstance(value, dict)


def _base_type(type_text: str) -> str | None:
    text = type_text.strip()
    while text.lower().startswith("array of "):
        text = text[9:].strip()
    return text if text and " or " not in text else None


def _declared_object_types(declared: str) -> list[str]:
    names: list[str] = []
    for option in _split_union(declared):
        base = _base_type(option)
        if base:
            names.append(base)
    return names


class SchemaValidationError(ValueError):
    pass


class SchemaLoadError(RuntimeError):
    """The external Telegram schema could not be loaded."""


@dataclass(slots=True)
class MethodSpec:
    name: str
    fields: list[dict]
    returns: list[str]
    href: str
    description: list[str]

    @property
    def required(self) -> set[str]:
        return {field["name"] for field in self.fields if field.get("required")}

    @property
    def field_names(self) -> set[str]:
        return {field["name"] for field in self.fields}


class SchemaRegistry:
    """Loads the external ll-tg schema; no JSON or cache is bundled or written."""

    def __init__(self, schema_url: str = DEFAULT_SCHEMA_URL, timeout: int = 20, cache_path: str | None = ".tss-schema.json", offline: bool = False):
        self.schema_url = schema_url
        self.timeout = timeout
        # Kept only so older callers do not break. Cache files are intentionally
        # ignored: TSS must not create or consume an internal schema JSON file.
        self.cache_path = cache_path
        self.offline = offline
        self.document: dict = {}
        self.methods: dict[str, MethodSpec] = {}
        self.types: dict[str, dict] = {}

    def load(self) -> "SchemaRegistry":
        if self.offline:
            raise SchemaLoadError(
                "External Telegram schema loading requires Internet access; "
                "offline cache fallback is disabled and no .tss-schema.json is used."
            )
        parsed = urlsplit(self.schema_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise SchemaLoadError("Schema URL must use HTTPS and include a host")
        safe_url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
        try:
            request = Request(safe_url, headers={"User-Agent": "TSS-Framework/1.0"})
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read(10 * 1024 * 1024 + 1)
            if len(raw) > 10 * 1024 * 1024:
                raise SchemaLoadError("External Telegram schema exceeds the 10 MiB limit")
            self.document = json.loads(raw.decode("utf-8"))
            if not isinstance(self.document, dict) or not isinstance(self.document.get("methods"), dict):
                raise SchemaLoadError("External schema has an invalid document shape")
        except Exception as exc:
            raise SchemaLoadError(
                f"Could not load external Telegram schema from {safe_url}; "
                "check Internet access or configure a reachable schema_url. "
                "No local cache fallback is available."
            ) from exc
        aliases = self.document.get("aliases", {}).get("methods", {})
        for name, data in self.document.get("methods", {}).items():
            spec = MethodSpec(
                name,
                data.get("fields") or [],
                data.get("returns") or [],
                data.get("href", ""),
                data.get("description") or [],
            )
            for alias in (name, _snake(name)):
                self.methods[alias] = spec
        for old, current in aliases.items():
            target = self.methods.get(current) or self.methods.get(_snake(current))
            if target:
                self.methods[old] = target
                self.methods[_snake(old)] = target
        self.types = self.document.get("types", {})
        return self

    def resolve_method(self, name: str) -> str:
        spec = self.method(name)
        return spec.name if spec else _camel(name)

    def method(self, name: str) -> MethodSpec | None:
        return self.methods.get(name) or self.methods.get(_camel(name))

    def validate(self, name: str, params: dict[str, Any], *, strict: bool = False) -> str:
        """Validate known methods; unknown methods stay callable for forward compatibility."""
        spec = self.method(name)
        if spec is None:
            return _camel(name)
        missing = sorted(spec.required - set(params))
        if missing:
            raise SchemaValidationError(f"{spec.name} requires: {', '.join(missing)}")
        if strict:
            unknown = sorted(set(params) - spec.field_names)
            if unknown:
                raise SchemaValidationError(f"{spec.name} does not define: {', '.join(unknown)}")
        for field in spec.fields:
            if field["name"] in params and not _type_matches(params[field["name"]], field.get("types", [])):
                raise SchemaValidationError(f"{spec.name}.{field['name']} has an invalid value type; expected {field.get('types', [])}")
            if field["name"] in params:
                for declared in field.get("types", []):
                    self._validate_declared_objects(declared, params[field["name"]], f"{spec.name}.{field['name']}")
        return spec.name

    def validate_object(self, type_name: str, value: dict[str, Any]) -> None:
        spec = self.types.get(type_name)
        if not spec or not isinstance(value, dict):
            return
        fields = spec.get("fields", []) if isinstance(spec, dict) else []
        missing = [field["name"] for field in fields if field.get("required") and field["name"] not in value]
        if missing:
            raise SchemaValidationError(f"{type_name} requires: {', '.join(missing)}")
        known = {field["name"] for field in fields}
        for key, item in value.items():
            field = next((entry for entry in fields if entry["name"] == key), None)
            if field and not _type_matches(item, field.get("types", [])):
                raise SchemaValidationError(f"{type_name}.{key} has an invalid value type")
            if field:
                for declared in field.get("types", []):
                    self._validate_declared_objects(declared, item, f"{type_name}.{key}")

    def _validate_declared_objects(self, declared: str, value: Any, path: str) -> None:
        """Walk nested arrays and validate every schema-known object element."""
        text = declared.strip()
        if text.lower().startswith("array of "):
            if not isinstance(value, list):
                return
            for index, item in enumerate(value):
                self._validate_declared_objects(text[9:].strip(), item, f"{path}[{index}]")
            return
        if not isinstance(value, dict):
            return
        object_types = [name for name in _declared_object_types(text) if name in self.types]
        if not object_types:
            return
        # Telegram frequently declares polymorphic fields such as
        # InlineKeyboardMarkup or ReplyKeyboardMarkup. Validate the variant
        # whose required fields are present, not every union member.
        candidates: list[str] = []
        for object_type in object_types:
            fields = self.types[object_type].get("fields") or []
            required = {field["name"] for field in fields if field.get("required")}
            if required.issubset(value):
                candidates.append(object_type)
        if candidates:
            self.validate_object(candidates[0], value)

    def fields_for(self, name: str) -> list[dict]:
        spec = self.method(name)
        return list(spec.fields) if spec else []

    def type(self, name: str) -> dict | None:
        return self.types.get(name)

    def official_method_url(self, name: str) -> str:
        return f"{OFFICIAL_API_URL}#{self.resolve_method(name).lower()}"

    @property
    def version(self) -> str:
        return str(self.document.get("version", "external schema"))
