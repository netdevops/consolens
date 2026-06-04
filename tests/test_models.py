"""Tests for the dataclass models."""

from __future__ import annotations

from consolens.models import (
    AttachedDevice,
    ConsolePort,
    PortReport,
    PortStatus,
)


def test_console_port_defaults():
    p = ConsolePort(number=3, label="switch01")
    assert p.enabled is True
    assert p.raw == {}


def test_label_matches_hostname_true():
    port = ConsolePort(number=1, label="Switch-Core-01")
    attached = AttachedDevice(
        hostname="switch-core-01",
        device_type="cisco_ios",
        detection_method="prompt",
        confidence=0.6,
    )
    report = PortReport(port=port, status=PortStatus.OCCUPIED, attached=attached)
    assert report.label_matches_hostname is True


def test_label_matches_hostname_false():
    port = ConsolePort(number=1, label="switch-old-name")
    attached = AttachedDevice(
        hostname="switch-new-name",
        device_type="cisco_ios",
        detection_method="prompt",
        confidence=0.6,
    )
    report = PortReport(port=port, status=PortStatus.OCCUPIED, attached=attached)
    assert report.label_matches_hostname is False


def test_label_matches_hostname_none_without_attached():
    port = ConsolePort(number=1, label="anything")
    report = PortReport(port=port, status=PortStatus.FREE)
    assert report.label_matches_hostname is None


def test_label_matches_hostname_none_without_label():
    port = ConsolePort(number=1, label="")
    attached = AttachedDevice(
        hostname="discovered",
        device_type="cisco_ios",
        detection_method="prompt",
        confidence=0.6,
    )
    report = PortReport(port=port, status=PortStatus.OCCUPIED, attached=attached)
    assert report.label_matches_hostname is None
