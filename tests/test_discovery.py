"""Tests for the device-discovery layer."""

from __future__ import annotations

from consolens.discovery import identify_attached_device
from tests.conftest import FakeNetmikoConnection


def _session_with_prompt(prompt: str) -> FakeNetmikoConnection:
    """Return a fake whose channel reads back the given prompt."""
    conn = FakeNetmikoConnection()
    conn.queue_channel_read(f"\n{prompt}\n")
    conn.set_prompt(prompt)
    return conn


def test_identify_cisco_like_prompt():
    conn = _session_with_prompt("switch-core-01#")
    result = identify_attached_device(conn)
    assert result.ok
    assert result.device.device_type == "cisco_ios"
    assert result.device.hostname == "switch-core-01"
    assert result.device.confidence >= 0.5
    assert result.device.detection_method == "prompt-heuristic"


def test_identify_linux_shell():
    conn = _session_with_prompt("root@rack5-pdu:/root#")
    result = identify_attached_device(conn)
    assert result.ok
    assert result.device.device_type == "linux"
    assert result.device.hostname == "rack5-pdu"


def test_identify_junos_prompt():
    conn = _session_with_prompt("admin@edge-fw-01>")
    result = identify_attached_device(conn)
    assert result.ok
    assert result.device.device_type == "juniper_junos"
    assert result.device.hostname == "edge-fw-01"


def test_identify_unknown_prompt():
    conn = _session_with_prompt("???>>>>>>>>>")
    result = identify_attached_device(conn)
    # Confidence should be low and device_type unset.
    assert result.device.device_type is None
    assert result.device.confidence < 0.2


def test_no_response_marks_no_prompt():
    conn = FakeNetmikoConnection()  # no queued reads, no prompt
    result = identify_attached_device(conn, wake_delay_sec=0.0)
    assert result.device is not None
    assert result.device.raw_prompt == ""
    assert result.device.device_type is None
    assert result.error == "no prompt returned after wake"


def test_read_only_by_default_does_not_send_show_commands():
    conn = _session_with_prompt("switch-core-01#")
    identify_attached_device(conn)
    # Only the wake newline should be on the wire.
    assert all("show" not in w for w in conn.writes)


def test_probe_show_commands_pulls_hostname_via_send_command():
    conn = _session_with_prompt("switch-old-name#")
    # Pretend the running-config shows the *real* hostname.
    conn.queue_command(
        "show running-config | include ^hostname",
        "hostname switch-new-name\n",
    )
    result = identify_attached_device(conn, probe_show_commands=True)
    assert result.device.hostname == "switch-new-name"
    assert "show-command" in result.device.detection_method
    # Confidence should bump up after a successful show-command pull.
    assert result.device.confidence > 0.65
