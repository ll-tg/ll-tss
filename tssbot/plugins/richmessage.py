"""Safe presentation-only RichMessage first-party plugin."""
from __future__ import annotations

from ..extensions import DSLRegistry
from ..richmessage import FUNCTIONS

NAME = "richmessage"
VERSION = "0.7.13"


def setup(registry: DSLRegistry) -> DSLRegistry:
    for name, function in FUNCTIONS.items():
        registry.value(name, function)
    return registry


def teardown(registry: DSLRegistry) -> DSLRegistry:
    for name in FUNCTIONS:
        registry.functions.pop(name, None)
    return registry
