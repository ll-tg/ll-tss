"""First-party TSS plugins shipped and versioned with the framework."""

from __future__ import annotations

import importlib
from ..extensions import DSLRegistry, default_registry

FIRST_PARTY_PLUGINS = ("telegram-core", "keyboards", "media", "inline", "fsm", "richmessage")
PLUGIN_MODULES = {
    "telegram-core": "tssbot.plugins.telegram_core",
    "keyboards": "tssbot.plugins.keyboards",
    "media": "tssbot.plugins.media",
    "inline": "tssbot.plugins.inline",
    "fsm": "tssbot.plugins.fsm",
    "richmessage": "tssbot.plugins.richmessage",
}


def install(registry: DSLRegistry | None = None) -> DSLRegistry:
    """Install all built-in, framework-owned DSL plugins."""
    target = registry or default_registry()
    for module_name in PLUGIN_MODULES.values():
        target.load_plugin(module_name)
    return target


def modules() -> dict[str, str]:
    """Return the stable first-party plugin-name to module mapping."""
    return dict(PLUGIN_MODULES)


class PluginManager:
    """Lifecycle manager for framework-owned plugins."""

    def __init__(self, registry: DSLRegistry | None = None):
        self.registry = registry or default_registry()
        self.active: dict[str, object] = {}

    def setup(self, names: tuple[str, ...] = FIRST_PARTY_PLUGINS) -> DSLRegistry:
        for name in names:
            module = importlib.import_module(PLUGIN_MODULES[name])
            hook = getattr(module, "setup")
            hook(self.registry)
            self.active[name] = module
        return self.registry

    def teardown(self) -> None:
        for name, module in reversed(list(self.active.items())):
            hook = getattr(module, "teardown", None)
            if hook:
                hook(self.registry)
        self.active.clear()

    def health(self) -> dict[str, str]:
        return {name: "active" for name in self.active}
