"""Decorator-based driver registry.

Mirrors Netmiko's dispatcher: drivers self-register under a vendor string
and the manager looks them up by that name. Keeps `ConsoleServerManager`
vendor-agnostic and makes it easy to add a new driver by dropping a module
into `consolens.drivers`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, TypeVar

if TYPE_CHECKING:
    from consolens.base import BaseTerminalServer

_REGISTRY: dict[str, type["BaseTerminalServer"]] = {}

T = TypeVar("T", bound="BaseTerminalServer")


def register_driver(name: str) -> Callable[[type[T]], type[T]]:
    """Register a driver class under `name` (case-insensitive)."""

    key = name.strip().lower()
    if not key:
        raise ValueError("driver name must be a non-empty string")

    def decorator(cls: type[T]) -> type[T]:
        existing = _REGISTRY.get(key)
        if existing is not None and existing is not cls:
            raise ValueError(
                f"driver name {name!r} already registered by {existing.__name__}"
            )
        _REGISTRY[key] = cls
        return cls

    return decorator


def get_driver(name: str) -> type["BaseTerminalServer"]:
    """Look up a registered driver by vendor name."""
    key = name.strip().lower()
    try:
        return _REGISTRY[key]
    except KeyError as exc:
        available = ", ".join(sorted(_REGISTRY)) or "(none registered)"
        raise KeyError(
            f"no driver registered for {name!r}; available: {available}"
        ) from exc


def list_drivers() -> list[str]:
    """Return registered driver names sorted alphabetically."""
    return sorted(_REGISTRY)


def _reset_for_tests() -> None:
    """Clear the registry. Intended for use in unit tests only."""
    _REGISTRY.clear()
