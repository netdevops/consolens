"""Lantronix SLC/SLB console-server driver — stub.

Intentionally not implemented. The class exists so the registry and the
CLI's vendor-selection plumbing can be exercised against Lantronix
without guessing at the on-the-wire syntax of its menu.

To complete this driver, implement:

* ``connect`` — Netmiko session to the Lantronix device. The right
  ``netmiko_device_type`` depends on the model/firmware; verify against
  Netmiko's dispatcher before using.
* ``get_ports`` — parse the relevant ``show portstatus`` / ``show
  devices`` output for this firmware revision.
* ``open_port_session`` / ``close_port_session`` — Lantronix's per-line
  connect syntax and escape sequence.
"""

from __future__ import annotations

from typing import Any

from consolens.base import BaseTerminalServer
from consolens.models import ConsolePort
from consolens.registry import register_driver


@register_driver("lantronix")
class LantronixTerminalServer(BaseTerminalServer):
    """Stub driver for Lantronix SLC/SLB console servers."""

    netmiko_device_type = "lantronix_slc"  # placeholder; verify before use

    def connect(self) -> Any:
        raise NotImplementedError(
            "Lantronix driver is a stub. Implement connect() against the "
            "appropriate Lantronix Netmiko driver before using this class."
        )

    def get_ports(self) -> list[ConsolePort]:
        raise NotImplementedError(
            "Lantronix driver is a stub. Implement get_ports() by parsing "
            "the Lantronix port-status output for this firmware revision."
        )

    def open_port_session(self, port: ConsolePort) -> Any:
        raise NotImplementedError(
            "Lantronix driver is a stub. Implement open_port_session() "
            "using the Lantronix per-line connect command."
        )

    def close_port_session(self) -> None:
        raise NotImplementedError(
            "Lantronix driver is a stub. Implement close_port_session() "
            "using the documented Lantronix escape sequence."
        )
