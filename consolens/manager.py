"""High-level orchestration: iterate ports, run discovery, build a report."""

from __future__ import annotations

import logging
from typing import Any

from consolens.base import BaseTerminalServer
from consolens.discovery import identify_attached_device
from consolens.models import (
    AttachedDevice,
    ConsolePort,
    PortReport,
    PortStatus,
)
from consolens.registry import get_driver

logger = logging.getLogger(__name__)


class ConsoleServerManager:
    """Public API for driving a terminal-server driver end-to-end.

    The manager is intentionally vendor-agnostic: it looks the driver up
    by name (or accepts a pre-built driver instance) and drives it
    through the two-phase contract defined in
    :class:`consolens.base.BaseTerminalServer`.

    v1 probes ports serially for correctness. The structure (one method
    per port, no shared mutable state between probes besides the driver
    session itself) is set up so a thread/process pool can be added
    later without reworking the call sites.
    """

    def __init__(
        self,
        driver: BaseTerminalServer | None = None,
        *,
        vendor: str | None = None,
        host: str | None = None,
        username: str | None = None,
        password: str | None = None,
        probe_show_commands: bool = False,
        driver_kwargs: dict[str, Any] | None = None,
    ) -> None:
        """Construct a manager.

        Pass either a ready-made ``driver`` instance, or the ``vendor``
        name together with the connection parameters. The latter looks
        the driver class up in the registry and instantiates it.
        """
        if driver is None:
            if not vendor or not host or not username:
                raise ValueError(
                    "either pass driver=..., or provide vendor + host + username"
                )
            cls = get_driver(vendor)
            kwargs = dict(driver_kwargs or {})
            driver = cls(
                host=host,
                username=username,
                password=password,
                **kwargs,
            )
        self.driver = driver
        self.probe_show_commands = probe_show_commands

    # ------------------------------------------------------------------ #
    # Context manager
    # ------------------------------------------------------------------ #

    def __enter__(self) -> "ConsoleServerManager":
        if not self.driver.is_connected:
            self.driver.connect()
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        self.driver.disconnect()

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    def report(self) -> list[PortReport]:
        """Probe every port and return one :class:`PortReport` per port."""
        if not self.driver.is_connected:
            self.driver.connect()

        ports = self.driver.get_ports()
        return [self._probe_port(port) for port in ports]

    def identify(self, port_number: int) -> PortReport:
        """Probe exactly one port and return its report row."""
        if not self.driver.is_connected:
            self.driver.connect()

        for port in self.driver.get_ports():
            if port.number == port_number:
                return self._probe_port(port)
        raise KeyError(f"port {port_number} not found on terminal server")

    # ------------------------------------------------------------------ #
    # Internal
    # ------------------------------------------------------------------ #

    def _probe_port(self, port: ConsolePort) -> PortReport:
        """Run phase 2 on one port and translate the outcome to a report row."""
        if not port.enabled:
            return PortReport(port=port, status=PortStatus.FREE)

        try:
            session = self.driver.open_port_session(port)
        except Exception as exc:
            logger.exception("open_port_session failed for port %s", port.number)
            return PortReport(
                port=port,
                status=PortStatus.ERROR,
                error=f"open_port_session failed: {exc!s}",
            )

        try:
            result = identify_attached_device(
                session,
                probe_show_commands=self.probe_show_commands,
            )
        except Exception as exc:
            logger.exception("discovery failed for port %s", port.number)
            return self._finalise_with_error(port, f"discovery failed: {exc!s}")

        # Always try to back out of the port cleanly, even if discovery
        # was unsuccessful — otherwise the next port probe will inherit
        # the wrong channel state.
        try:
            self.driver.close_port_session()
        except Exception:
            logger.exception("close_port_session failed for port %s", port.number)

        return self._build_report_row(port, result.device, result.error)

    def _finalise_with_error(self, port: ConsolePort, message: str) -> PortReport:
        try:
            self.driver.close_port_session()
        except Exception:
            logger.exception(
                "close_port_session failed during error path for port %s",
                port.number,
            )
        return PortReport(port=port, status=PortStatus.ERROR, error=message)

    @staticmethod
    def _build_report_row(
        port: ConsolePort,
        attached: AttachedDevice | None,
        error: str | None,
    ) -> PortReport:
        if error is not None and attached is None:
            return PortReport(port=port, status=PortStatus.ERROR, error=error)

        if attached is None:
            return PortReport(port=port, status=PortStatus.UNKNOWN)

        if attached.device_type is None and not attached.hostname:
            # We woke the line and saw nothing prompt-shaped — treat the
            # port as free rather than spuriously occupied.
            if not attached.raw_prompt:
                return PortReport(port=port, status=PortStatus.FREE, attached=attached)
            return PortReport(port=port, status=PortStatus.UNKNOWN, attached=attached)

        return PortReport(port=port, status=PortStatus.OCCUPIED, attached=attached)
