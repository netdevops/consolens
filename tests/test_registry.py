"""Tests for the decorator-based driver registry."""

from __future__ import annotations

import pytest

from consolens.base import BaseTerminalServer
from consolens.registry import (
    _reset_for_tests,
    get_driver,
    list_drivers,
    register_driver,
)


class _Dummy(BaseTerminalServer):
    netmiko_device_type = "linux"

    def connect(self):  # pragma: no cover - never called in registry tests
        return None

    def get_ports(self):  # pragma: no cover
        return []

    def open_port_session(self, port):  # pragma: no cover
        return None

    def close_port_session(self):  # pragma: no cover
        return None


def test_bundled_drivers_registered():
    names = list_drivers()
    assert "opengear" in names
    assert "perle" in names
    assert "lantronix" in names


def test_get_driver_is_case_insensitive():
    assert get_driver("OpenGear") is get_driver("opengear")


def test_get_driver_unknown_raises():
    with pytest.raises(KeyError):
        get_driver("not-a-real-vendor")


def test_register_driver_rejects_duplicate_name():
    # Re-registering the *same* class is a no-op; registering a *different*
    # class under an existing name raises so accidental clobbers fail loudly.
    with pytest.raises(ValueError):

        @register_driver("opengear")
        class _Conflict(_Dummy):
            pass


def test_register_driver_rejects_empty_name():
    with pytest.raises(ValueError):

        @register_driver("   ")
        class _NoName(_Dummy):
            pass


def test_reset_for_tests_restores_via_reimport():
    _reset_for_tests()
    assert list_drivers() == []
    # The autouse fixture re-imports the drivers package on the next
    # test, but we re-register here so this test cleans up after itself
    # within its own scope.
    import importlib

    import consolens.drivers

    importlib.reload(consolens.drivers.opengear)
    importlib.reload(consolens.drivers.perle)
    importlib.reload(consolens.drivers.lantronix)
    assert {"opengear", "perle", "lantronix"}.issubset(set(list_drivers()))
