"""Tests for the Opengear driver's lifecycle and channel orchestration."""

from __future__ import annotations

import pytest

from consolens.drivers.opengear import OpengearTerminalServer
from consolens.models import ConsolePort


def _make_driver():
    return OpengearTerminalServer(
        host="console01.example.com",
        username="admin",
        password="secret",
    )


def test_connect_uses_netmiko_connect_handler(fake_conn, patch_connect_handler):
    patch_connect_handler(fake_conn)
    driver = _make_driver()
    assert driver.is_connected is False
    driver.connect()
    assert driver.is_connected is True
    assert driver.connection is fake_conn


def test_get_ports_runs_pmshell_and_parses(fake_conn, patch_connect_handler):
    patch_connect_handler(fake_conn)
    fake_conn.queue_command(
        "pmshell",
        " 1: switch-core-01\n 2: edge-router\n q: quit\n",
    )
    driver = _make_driver()
    driver.connect()
    ports = driver.get_ports()

    labels = {p.number: p.label for p in ports}
    assert labels == {1: "switch-core-01", 2: "edge-router"}
    # The driver should ask pmshell to quit so the shell prompt is recovered.
    assert any(w.startswith("q") for w in fake_conn.writes)


def test_open_port_session_uses_pmshell_l_flag(fake_conn, patch_connect_handler):
    patch_connect_handler(fake_conn)
    driver = _make_driver()
    driver.connect()
    port = ConsolePort(number=4, label="rack5-pdu")
    driver.open_port_session(port)
    # Expect "pmshell -l port04\n" written verbatim.
    assert "pmshell -l port04\n" in fake_conn.writes


def test_double_open_raises(fake_conn, patch_connect_handler):
    patch_connect_handler(fake_conn)
    driver = _make_driver()
    driver.connect()
    port = ConsolePort(number=1, label="switch-core-01")
    driver.open_port_session(port)
    with pytest.raises(RuntimeError):
        driver.open_port_session(port)


def test_close_port_session_sends_double_tilde_dot(fake_conn, patch_connect_handler):
    patch_connect_handler(fake_conn)
    driver = _make_driver()
    driver.connect()
    port = ConsolePort(number=2, label="edge-router")
    driver.open_port_session(port)
    driver.close_port_session()
    # The Opengear escape sequence is ~~. (two tildes because the outer
    # SSH session consumes the first one).
    assert "~~." in fake_conn.writes


def test_close_port_session_noop_when_no_active_port(fake_conn, patch_connect_handler):
    patch_connect_handler(fake_conn)
    driver = _make_driver()
    driver.connect()
    # Should not raise and should not send the escape sequence.
    driver.close_port_session()
    assert "~~." not in fake_conn.writes


def test_context_manager_disconnects(fake_conn, patch_connect_handler):
    patch_connect_handler(fake_conn)
    driver = _make_driver()
    with driver:
        assert driver.is_connected is True
    assert fake_conn.disconnected is True
    assert driver.is_connected is False
