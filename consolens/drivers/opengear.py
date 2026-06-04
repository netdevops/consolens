"""Opengear console-server driver.

Phase 1 lists ports by parsing the ``pmshell`` menu, which looks roughly
like::

    1: switch01
    2: router-edge-a
    3: [disabled] spare-port
    4: rack5-pdu
    q: quit

Phase 2 opens a session to a single port by selecting it from the menu
and backs out using Opengear's nested escape sequence ``~~.``. The extra
``~`` is required because the first ``~`` is consumed by the outer SSH
session.
"""

from __future__ import annotations

import re
import time
from typing import Any

from consolens.base import BaseTerminalServer
from consolens.models import ConsolePort
from consolens.registry import register_driver

# Examples of lines we want to match:
#   "1: switch-core-01"
#   "  2 : edge-router"
#   "3: [disabled] spare"
#   "12: rack5-pdu  (in use)"
_PORT_LINE_RE = re.compile(
    r"""
    ^\s*
    (?P<number>\d+)               # port number
    \s*[:.)]\s*                   # separator (':', '.', or ')')
    (?P<rest>.+?)                 # label + optional flags
    \s*$
    """,
    re.VERBOSE,
)

_DISABLED_TAG_RE = re.compile(r"\[\s*(disabled|down|off)\s*\]", re.IGNORECASE)


@register_driver("opengear")
class OpengearTerminalServer(BaseTerminalServer):
    """Driver for Opengear IM/CM/ACM-family console servers running pmshell."""

    netmiko_device_type = "linux"
    pmshell_command = "pmshell"
    # Escape sequence to back out of a port when reached *through* SSH.
    # Direct serial would use a single tilde; nested SSH eats one.
    port_escape_sequence = "~~."

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #

    def connect(self) -> Any:
        """Open the Netmiko session to the Opengear box itself."""
        # Imported lazily so the package can be imported in environments
        # that do not ship Netmiko (e.g. unit-test runners with mocks).
        from netmiko import ConnectHandler

        kwargs = {
            "device_type": self.netmiko_device_type,
            "host": self.host,
            "username": self.username,
            "password": self.password,
            "port": self.port,
            "secret": self.secret,
            **self.netmiko_kwargs,
        }
        # Drop keys with None values; Netmiko prefers absent over None.
        kwargs = {k: v for k, v in kwargs.items() if v is not None}
        self._conn = ConnectHandler(**kwargs)
        return self._conn

    # ------------------------------------------------------------------ #
    # Phase 1: parse pmshell menu
    # ------------------------------------------------------------------ #

    def get_ports(self) -> list[ConsolePort]:
        """Return the port inventory by capturing and parsing pmshell."""
        raw = self._capture_pmshell_menu()
        ports = self.parse_pmshell_output(raw)
        # Make sure we exit the menu cleanly so subsequent commands work.
        try:
            self._exit_pmshell_menu()
        except Exception:
            pass
        return ports

    def _capture_pmshell_menu(self) -> str:
        """Run pmshell and return its raw menu output."""
        conn = self.connection
        # `send_command_timing` waits on output gaps rather than a prompt
        # regex, which is what we want because pmshell shows its own
        # interactive prompt rather than the shell prompt.
        return conn.send_command_timing(
            self.pmshell_command,
            strip_command=False,
            strip_prompt=False,
        )

    def _exit_pmshell_menu(self) -> None:
        """Send 'q' to leave the pmshell menu and return to the shell."""
        conn = self.connection
        conn.write_channel("q\n")
        time.sleep(0.5)
        # Drain whatever pmshell printed on the way out.
        conn.read_channel()

    @staticmethod
    def parse_pmshell_output(text: str) -> list[ConsolePort]:
        """Parse the numbered pmshell menu into ConsolePort objects.

        Tolerates:
        * leading whitespace and blank lines
        * ``[disabled]`` / ``[down]`` markers (port marked enabled=False)
        * stray banner / footer lines (quit option, escape help)

        Duplicate port numbers keep the *last* occurrence, which matches
        pmshell's own redraw behaviour when output is captured mid-refresh.
        """
        seen: dict[int, ConsolePort] = {}
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            # Skip the menu's own option lines like "q: quit" or "h: help"
            # that begin with a non-digit before the colon.
            if stripped[0] in {"q", "Q", "h", "H", "?"} and ":" in stripped[:3]:
                continue
            match = _PORT_LINE_RE.match(line)
            if not match:
                continue
            number = int(match.group("number"))
            rest = match.group("rest")

            enabled = True
            disabled_match = _DISABLED_TAG_RE.search(rest)
            if disabled_match:
                enabled = False
                rest = _DISABLED_TAG_RE.sub("", rest).strip()

            # Strip a trailing "(in use)" / "(connected)" hint, but keep
            # it in `raw` so callers can inspect.
            paren_hint = ""
            paren_idx = rest.rfind("(")
            if paren_idx != -1 and rest.endswith(")"):
                paren_hint = rest[paren_idx:].strip()
                rest = rest[:paren_idx].rstrip()

            label = rest.strip()
            seen[number] = ConsolePort(
                number=number,
                label=label,
                enabled=enabled,
                raw={
                    "source": "pmshell",
                    "raw_line": line.rstrip(),
                    "hint": paren_hint,
                },
            )

        return [seen[n] for n in sorted(seen)]

    # ------------------------------------------------------------------ #
    # Phase 2: open / close one port session
    # ------------------------------------------------------------------ #

    def open_port_session(self, port: ConsolePort) -> Any:
        """Open the chosen port via pmshell and return the live connection.

        The returned object is the same Netmiko connection used to reach
        the terminal server; it has simply been re-positioned inside the
        port's serial channel. The discovery layer can call
        ``write_channel`` / ``read_channel`` / ``find_prompt`` on it.
        """
        if self._active_port is not None:
            raise RuntimeError(
                f"another port session is already open on port "
                f"{self._active_port.number}; close it first"
            )

        conn = self.connection
        # Launch pmshell directly into the chosen port. The ``-l`` flag is
        # Opengear's way of saying "connect to this serial line and skip
        # the menu".
        command = f"{self.pmshell_command} -l port{port.number:02d}"
        conn.write_channel(command + "\n")
        # Give pmshell a moment to attach to the line.
        time.sleep(1.0)
        # Drain the connect banner so the discovery layer doesn't see it
        # as part of the device prompt.
        conn.read_channel()
        self._active_port = port
        return conn

    def close_port_session(self) -> None:
        """Send ``~~.`` to back out of the port and return to the shell."""
        if self._active_port is None:
            return
        conn = self.connection
        # The escape sequence must be sent without a trailing newline; on
        # Opengear, the tilde must appear *immediately* after a newline
        # for the line discipline to interpret it. Sending CR first
        # primes that condition.
        conn.write_channel("\r")
        time.sleep(0.2)
        conn.write_channel(self.port_escape_sequence)
        time.sleep(0.5)
        try:
            conn.read_channel()
        finally:
            self._active_port = None
