"""Inline-query result builders shipped as a first-party TSS plugin."""
from __future__ import annotations
from ..extensions import DSLRegistry

NAME = "inline"
VERSION = "0.7.7"

def setup(registry: DSLRegistry) -> DSLRegistry:
    return registry

def teardown(registry: DSLRegistry) -> DSLRegistry:
    return registry
