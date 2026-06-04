"""Stub drivers must raise NotImplementedError with helpful messages."""

from __future__ import annotations

import pytest

from consolens.drivers.lantronix import LantronixTerminalServer
from consolens.drivers.perle import PerleTerminalServer
from consolens.models import ConsolePort


@pytest.mark.parametrize("cls", [PerleTerminalServer, LantronixTerminalServer])
def test_stub_methods_raise(cls):
    driver = cls(host="x", username="u", password="p")
    with pytest.raises(NotImplementedError):
        driver.connect()
    with pytest.raises(NotImplementedError):
        driver.get_ports()
    with pytest.raises(NotImplementedError):
        driver.open_port_session(ConsolePort(number=1, label="x"))
    with pytest.raises(NotImplementedError):
        driver.close_port_session()
