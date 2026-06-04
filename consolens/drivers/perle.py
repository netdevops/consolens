"""Perle IOLAN console-server driver — stub.

The Perle menu/CLI is intentionally not implemented here. The class
exists so that the registry, the manager, and the CLI's vendor-selection
plumbing can all be exercised against Perle without any guessing about
the on-the-wire syntax of the Perle menu.

To complete this driver, implement:

* ``connect`` — Netmiko session to the Perle device. The right
  ``netmiko_device_type`` depends on the firmware (``perle_iolan`` and a
  generic ``terminal_server`` are both plausible starting points).
* ``get_ports`` — parse whatever ``show line`` / ``show port`` /
  menu-list command the Perle exposes.
* ``open_port_session`` / ``close_port_session`` — Perle's per-line
  connect syntax and escape sequence.
"""

from __future__ import annotations

from typing import Any

from consolens.base import BaseTerminalServer
from consolens.models import ConsolePort
from consolens.registry import register_driver


@register_driver("perle")
class PerleTerminalServer(BaseTerminalServer):
    """Stub driver for Perle IOLAN console servers."""

    netmiko_device_type = "perle_iolan"  # placeholder; verify before use

    def connect(self) -> Any:
        raise NotImplementedError(
            "Perle driver is a stub. Implement connect() against the Perle "
            "Netmiko driver (e.g. 'perle_iolan') before using this class."
        )

    def get_ports(self) -> list[ConsolePort]:
        raise NotImplementedError(
            "Perle driver is a stub. Implement get_ports() by parsing the "
            "Perle 'show line'/menu output for this firmware revision."
        )

    def open_port_session(self, port: ConsolePort) -> Any:
        raise NotImplementedError(
            "Perle driver is a stub. Implement open_port_session() using "
            "the Perle per-line connect command for this firmware."
        )

    def close_port_session(self) -> None:
        raise NotImplementedError(
            "Perle driver is a stub. Implement close_port_session() using "
            "the documented Perle escape sequence for this firmware."
        )
