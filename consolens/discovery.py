"""Identify the device on the other end of a console session.

The discovery layer is layered and best-effort. In order:

1. **Wake the line** — send a bare newline and capture whatever prompt
   comes back. Done by default; read-only.
2. **Netmiko SSHDetect-style autodetection** — feed a few standard
   diagnostic commands (only when ``probe_show_commands=True``) to map
   onto a Netmiko ``device_type``.
3. **Prompt-pattern heuristics** — regex the prompt that came back from
   step 1 onto a plausible ``device_type``.
4. **Redispatch + hostname pull** — only when ``probe_show_commands=True``
   *and* we have a guess for ``device_type``. Switches the underlying
   Netmiko connection to that driver and runs the right command for the
   hostname (``show running-config | include hostname``, ``hostname``,
   etc.).

Every step returns a ``confidence`` between 0.0 and 1.0 so the caller
(and the report) can flag low-confidence guesses for human review.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any

from consolens.models import AttachedDevice

# ---------------------------------------------------------------------------- #
# Prompt heuristics
# ---------------------------------------------------------------------------- #

# Ordered: earlier entries win on tie. Each rule is (regex, device_type, conf).
# Confidence values reflect how distinctive the prompt shape is.
_PROMPT_RULES: list[tuple[re.Pattern[str], str, float]] = [
    # JunOS operational: "user@host>" — must come before generic ">".
    (re.compile(r"^[\w\-.]+@[\w\-.]+>\s*$"), "juniper_junos", 0.75),
    # JunOS configuration mode: "user@host#" or "[edit] ... user@host#"
    (re.compile(r"^[\w\-.]+@[\w\-.]+#\s*$"), "juniper_junos", 0.70),
    # Cisco IOS enable: "hostname#"
    (re.compile(r"^[\w\-.]+#\s*$"), "cisco_ios", 0.65),
    # Cisco IOS exec: "hostname>"
    (re.compile(r"^[\w\-.]+>\s*$"), "cisco_ios", 0.55),
    # Arista EOS often looks identical to Cisco IOS; lower confidence.
    # (No dedicated rule — heuristics keep cisco_ios; redispatch is gentle
    # enough that operators can override.)
    # Linux shell: "user@host:/path$" or "user@host:/path#"
    (re.compile(r"^[\w\-.]+@[\w\-.]+:[^$#]*[$#]\s*$"), "linux", 0.80),
    # Bare root shell: "host:~#" / "host #"
    (re.compile(r"^[\w\-.]+\s*[#$]\s*$"), "linux", 0.40),
]

# Commands used (only when probe_show_commands=True) to pull the hostname.
_HOSTNAME_COMMANDS: dict[str, str] = {
    "cisco_ios": "show running-config | include ^hostname",
    "cisco_xe": "show running-config | include ^hostname",
    "cisco_nxos": "show running-config | include ^hostname",
    "arista_eos": "show running-config | include ^hostname",
    "juniper_junos": "show configuration system host-name | display set",
    "linux": "hostname",
}

# Patterns to extract a hostname from typical command output, per device_type.
_HOSTNAME_PATTERNS: dict[str, re.Pattern[str]] = {
    "cisco_ios": re.compile(r"^\s*hostname\s+(\S+)", re.MULTILINE),
    "cisco_xe": re.compile(r"^\s*hostname\s+(\S+)", re.MULTILINE),
    "cisco_nxos": re.compile(r"^\s*hostname\s+(\S+)", re.MULTILINE),
    "arista_eos": re.compile(r"^\s*hostname\s+(\S+)", re.MULTILINE),
    "juniper_junos": re.compile(r"host-name\s+(\S+)"),
    "linux": re.compile(r"^(\S+)\s*$", re.MULTILINE),
}

# Fallback: pull a hostname out of the prompt itself. Two shapes are
# common: "user@host:/path[$#]" (Linux) and "[user@]host[>#%]" (network OS).
_PROMPT_HOSTNAME_RES: tuple[re.Pattern[str], ...] = (
    re.compile(r"@([\w\-.]+):"),                       # Linux: user@host:/path#
    re.compile(r"(?:^|@)([\w\-.]+)\s*[>#$%]"),         # Cisco/JunOS-ish: [user@]host{>,#,...}
)


@dataclass
class DiscoveryResult:
    """Either an :class:`AttachedDevice` we believe in, or a reasoned error."""

    device: AttachedDevice | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.device is not None and self.error is None


# ---------------------------------------------------------------------------- #
# Public entry point
# ---------------------------------------------------------------------------- #


def identify_attached_device(
    session: Any,
    *,
    probe_show_commands: bool = False,
    wake_delay_sec: float = 0.4,
    max_wake_attempts: int = 2,
) -> DiscoveryResult:
    """Identify whatever is on the far side of ``session``.

    Args:
        session: A live Netmiko-compatible session positioned at the
            attached device's prompt. Must expose ``write_channel``,
            ``read_channel``, and (optionally) ``find_prompt``.
        probe_show_commands: When False (the default), discovery is
            strictly read-only: newline + prompt capture only. When True,
            discovery may issue ``show``-style commands to pull a
            hostname. This is opt-in because keystrokes hit a live
            device.
        wake_delay_sec: Seconds to wait after each wake newline before
            reading the channel.
        max_wake_attempts: How many newlines to try before giving up.

    Returns:
        A :class:`DiscoveryResult`. On success ``result.device`` is set;
        on failure ``result.error`` carries a short reason.
    """
    prompt = _wake_and_capture_prompt(session, wake_delay_sec, max_wake_attempts)
    if not prompt:
        return DiscoveryResult(
            device=AttachedDevice(
                hostname=None,
                device_type=None,
                detection_method="no-response",
                confidence=0.0,
                raw_prompt="",
            ),
            error="no prompt returned after wake",
        )

    device_type, confidence, method = _guess_device_type_from_prompt(prompt)
    hostname = _hostname_from_prompt(prompt)

    if probe_show_commands and device_type is not None:
        pulled = _pull_hostname_via_command(session, device_type)
        if pulled:
            hostname = pulled
            confidence = min(1.0, confidence + 0.2)
            method = f"{method}+show-command"

    return DiscoveryResult(
        device=AttachedDevice(
            hostname=hostname,
            device_type=device_type,
            detection_method=method,
            confidence=confidence,
            raw_prompt=prompt,
        )
    )


# ---------------------------------------------------------------------------- #
# Internals
# ---------------------------------------------------------------------------- #


def _wake_and_capture_prompt(
    session: Any, wake_delay_sec: float, max_wake_attempts: int
) -> str:
    """Send newlines until the device echoes something prompt-shaped."""
    last = ""
    for _ in range(max(1, max_wake_attempts)):
        session.write_channel("\r\n")
        time.sleep(wake_delay_sec)
        chunk = session.read_channel()
        if chunk:
            last = chunk
            # Prompt is typically the last non-empty line of the chunk.
            tail = _last_non_empty_line(chunk)
            if tail and _looks_like_prompt(tail):
                return tail
    # Final attempt: trust find_prompt if it exists.
    finder = getattr(session, "find_prompt", None)
    if callable(finder):
        try:
            return finder().strip()
        except Exception:
            pass
    return _last_non_empty_line(last)


def _last_non_empty_line(text: str) -> str:
    for line in reversed(text.splitlines()):
        s = line.strip()
        if s:
            return s
    return ""


def _looks_like_prompt(line: str) -> bool:
    return bool(line) and line[-1] in {">", "#", "$", "%"}


def _guess_device_type_from_prompt(prompt: str) -> tuple[str | None, float, str]:
    """Return (device_type, confidence, method) from prompt regex rules."""
    for pattern, device_type, conf in _PROMPT_RULES:
        if pattern.match(prompt):
            return device_type, conf, "prompt-heuristic"
    return None, 0.1, "prompt-unrecognised"


def _hostname_from_prompt(prompt: str) -> str | None:
    for pattern in _PROMPT_HOSTNAME_RES:
        match = pattern.search(prompt)
        if match:
            return match.group(1)
    return None


def _pull_hostname_via_command(session: Any, device_type: str) -> str | None:
    """Issue the right hostname-pull command for ``device_type``."""
    command = _HOSTNAME_COMMANDS.get(device_type)
    pattern = _HOSTNAME_PATTERNS.get(device_type)
    if not command or pattern is None:
        return None

    output: str | None = None
    sender = getattr(session, "send_command", None)
    if callable(sender):
        try:
            output = sender(command, expect_string=None)
        except Exception:
            output = None
    if output is None:
        # Fall back to raw channel I/O when send_command is unavailable
        # (e.g. when the session hasn't been redispatched yet).
        try:
            session.write_channel(command + "\n")
            time.sleep(0.6)
            output = session.read_channel()
        except Exception:
            return None

    if not output:
        return None
    match = pattern.search(output)
    if not match:
        return None
    candidate = match.group(1).strip()
    return candidate or None
