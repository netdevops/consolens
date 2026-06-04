"""Tests for ConsoleServerManager."""

from __future__ import annotations

import pytest

from consolens.base import BaseTerminalServer
from consolens.manager import ConsoleServerManager
from consolens.models import ConsolePort, PortStatus
from tests.conftest import FakeNetmikoConnection


class _StubDriver(BaseTerminalServer):
    """In-process driver that fakes the two-phase protocol entirely."""

    netmiko_device_type = "linux"

    def __init__(self, ports: list[ConsolePort], prompts_by_port: dict[int, str]):
        super().__init__(host="x", username="u", password="p")
        self._ports = ports
        self._prompts_by_port = prompts_by_port
        self.connect_calls = 0
        self.disconnect_calls = 0
        self.opened_ports: list[int] = []
        self.closed_count = 0

    def connect(self):
        self.connect_calls += 1
        self._conn = FakeNetmikoConnection()
        return self._conn

    def disconnect(self):
        self.disconnect_calls += 1
        self._conn = None

    def get_ports(self):
        return list(self._ports)

    def open_port_session(self, port):
        self.opened_ports.append(port.number)
        prompt = self._prompts_by_port.get(port.number, "")
        session = FakeNetmikoConnection()
        if prompt:
            session.queue_channel_read(f"\n{prompt}\n")
            session.set_prompt(prompt)
        self._active_port = port
        return session

    def close_port_session(self):
        if self._active_port is not None:
            self.closed_count += 1
            self._active_port = None


def test_report_marks_disabled_ports_free():
    ports = [
        ConsolePort(number=1, label="spare", enabled=False),
        ConsolePort(number=2, label="switch01", enabled=True),
    ]
    driver = _StubDriver(ports, prompts_by_port={2: "switch01#"})
    manager = ConsoleServerManager(driver=driver)
    reports = manager.report()

    by_num = {r.port.number: r for r in reports}
    assert by_num[1].status is PortStatus.FREE
    assert by_num[1].attached is None
    assert by_num[2].status is PortStatus.OCCUPIED
    assert by_num[2].attached.hostname == "switch01"


def test_report_marks_silent_port_as_free():
    ports = [ConsolePort(number=1, label="spare")]
    driver = _StubDriver(ports, prompts_by_port={})  # no prompt comes back
    manager = ConsoleServerManager(driver=driver)
    reports = manager.report()
    assert reports[0].status is PortStatus.FREE


def test_report_closes_each_port_even_on_success():
    ports = [
        ConsolePort(number=1, label="a"),
        ConsolePort(number=2, label="b"),
    ]
    driver = _StubDriver(
        ports, prompts_by_port={1: "a#", 2: "b#"}
    )
    manager = ConsoleServerManager(driver=driver)
    manager.report()
    assert driver.closed_count == 2


def test_report_handles_open_failure():
    class _BoomDriver(_StubDriver):
        def open_port_session(self, port):
            raise RuntimeError("port unreachable")

    ports = [ConsolePort(number=1, label="a")]
    driver = _BoomDriver(ports, prompts_by_port={})
    manager = ConsoleServerManager(driver=driver)
    reports = manager.report()
    assert reports[0].status is PortStatus.ERROR
    assert "port unreachable" in (reports[0].error or "")


def test_identify_returns_matching_port():
    ports = [
        ConsolePort(number=1, label="a"),
        ConsolePort(number=2, label="b"),
    ]
    driver = _StubDriver(ports, prompts_by_port={2: "b#"})
    manager = ConsoleServerManager(driver=driver)
    report = manager.identify(2)
    assert report.port.number == 2
    assert report.attached.hostname == "b"


def test_identify_unknown_port_raises():
    driver = _StubDriver([], prompts_by_port={})
    manager = ConsoleServerManager(driver=driver)
    with pytest.raises(KeyError):
        manager.identify(99)


def test_constructor_requires_vendor_or_driver():
    with pytest.raises(ValueError):
        ConsoleServerManager()


def test_constructor_with_vendor_instantiates_from_registry(monkeypatch):
    # Stub out actual Netmiko before the manager wires up the driver.
    import netmiko

    monkeypatch.setattr(
        netmiko,
        "ConnectHandler",
        lambda **_kw: FakeNetmikoConnection(),
    )
    manager = ConsoleServerManager(
        vendor="opengear",
        host="console01.example.com",
        username="admin",
        password="secret",
    )
    assert manager.driver.__class__.__name__ == "OpengearTerminalServer"


def test_context_manager_connects_and_disconnects():
    driver = _StubDriver([], prompts_by_port={})
    with ConsoleServerManager(driver=driver):
        assert driver.connect_calls == 1
    assert driver.disconnect_calls == 1
