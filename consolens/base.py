"""Abstract base class every terminal-server driver implements."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from consolens.models import ConsolePort


class BaseTerminalServer(ABC):
    """Contract for a terminal-server driver.

    The contract is intentionally narrow:

    * `connect()` / `disconnect()` manage the Netmiko session **to the
      terminal server itself**.
    * `get_ports()` returns the vendor's inventory.
    * `open_port_session()` opens a live channel to a single console port
      and returns a Netmiko-compatible connection that is *positioned at
      the attached device's prompt*. The caller (discovery layer) is
      responsible for figuring out what is on the other end.
    * `close_port_session()` sends the vendor's escape sequence to back out
      of the port cleanly, leaving the underlying terminal-server session
      reusable.

    Subclasses must not conflate the two phases: parsing the server's
    inventory and probing attached devices live in different methods so
    that each can be tested and replaced independently.
    """

    def __init__(
        self,
        host: str,
        username: str,
        password: str | None = None,
        *,
        port: int = 22,
        secret: str | None = None,
        netmiko_kwargs: dict[str, Any] | None = None,
    ) -> None:
        self.host = host
        self.username = username
        self.password = password
        self.port = port
        self.secret = secret
        self.netmiko_kwargs: dict[str, Any] = dict(netmiko_kwargs or {})
        self._conn: Any = None
        self._active_port: ConsolePort | None = None

    # Netmiko device_type used to open the session *to the terminal server*.
    # Subclasses override this.
    netmiko_device_type: str = ""

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #

    @property
    def connection(self) -> Any:
        """The underlying Netmiko connection to the terminal server."""
        if self._conn is None:
            raise RuntimeError(
                "terminal-server connection is not open; call connect() first"
            )
        return self._conn

    @property
    def is_connected(self) -> bool:
        return self._conn is not None

    @abstractmethod
    def connect(self) -> Any:
        """Open a Netmiko session to the terminal server itself."""

    def disconnect(self) -> None:
        """Close the Netmiko session to the terminal server, if any."""
        if self._conn is not None:
            try:
                self._conn.disconnect()
            finally:
                self._conn = None
                self._active_port = None

    # ------------------------------------------------------------------ #
    # Phase 1: ask the server
    # ------------------------------------------------------------------ #

    @abstractmethod
    def get_ports(self) -> list[ConsolePort]:
        """Return the console ports as the terminal server reports them."""

    # ------------------------------------------------------------------ #
    # Phase 2: open / close a session to one console port
    # ------------------------------------------------------------------ #

    @abstractmethod
    def open_port_session(self, port: ConsolePort) -> Any:
        """Open a live channel to the given console port.

        Implementations should return an object exposing at least
        `write_channel`, `read_channel`, and `find_prompt` so the
        discovery layer can interact with it as it would a normal Netmiko
        connection. Returning the same underlying Netmiko connection
        (re-positioned inside the port menu) is the typical pattern.
        """

    @abstractmethod
    def close_port_session(self) -> None:
        """Send the vendor escape sequence to exit the active port session."""

    # ------------------------------------------------------------------ #
    # Context manager
    # ------------------------------------------------------------------ #

    def __enter__(self) -> "BaseTerminalServer":
        self.connect()
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        try:
            if self._active_port is not None:
                # Best-effort: don't let escape errors mask the original
                # exception, but try to back out of the port cleanly.
                try:
                    self.close_port_session()
                except Exception:
                    pass
        finally:
            self.disconnect()
