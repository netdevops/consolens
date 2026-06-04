"""Dataclasses describing console ports, attached devices, and port reports."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class PortStatus(str, Enum):
    """High-level state of a console port from the report's perspective."""

    FREE = "free"
    OCCUPIED = "occupied"
    UNKNOWN = "unknown"
    ERROR = "error"


@dataclass
class ConsolePort:
    """A single console port as reported by the terminal server itself.

    `label` is the operator-configured name (often stale). `enabled` reflects
    whether the terminal server considers the port active. `raw` carries the
    untouched vendor metadata so callers can inspect anything the parser did
    not normalise.
    """

    number: int
    label: str
    enabled: bool = True
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class AttachedDevice:
    """The device that the discovery layer believes is on the other end."""

    hostname: str | None
    device_type: str | None
    detection_method: str
    confidence: float
    raw_prompt: str = ""


@dataclass
class PortReport:
    """A single row in the report: a port plus what (if anything) is attached."""

    port: ConsolePort
    status: PortStatus
    attached: AttachedDevice | None = None
    error: str | None = None

    @property
    def label_matches_hostname(self) -> bool | None:
        """True/False if a comparison is meaningful, else None.

        Returns None when there is no discovered hostname or no configured
        label, since "match" is undefined in that case.
        """
        if self.attached is None or not self.attached.hostname or not self.port.label:
            return None
        return self.port.label.strip().lower() == self.attached.hostname.strip().lower()
