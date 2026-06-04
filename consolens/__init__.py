"""consolens: discover devices attached to terminal/console server ports."""

from importlib.metadata import PackageNotFoundError, version as _pkg_version

from consolens.base import BaseTerminalServer
from consolens.discovery import DiscoveryResult, identify_attached_device
from consolens.manager import ConsoleServerManager
from consolens.models import (
    AttachedDevice,
    ConsolePort,
    PortReport,
    PortStatus,
)
from consolens.registry import get_driver, list_drivers, register_driver

# Importing the drivers module triggers self-registration of bundled drivers.
from consolens import drivers as _drivers  # noqa: F401

__all__ = [
    "AttachedDevice",
    "BaseTerminalServer",
    "ConsolePort",
    "ConsoleServerManager",
    "DiscoveryResult",
    "PortReport",
    "PortStatus",
    "get_driver",
    "identify_attached_device",
    "list_drivers",
    "register_driver",
]

try:
    __version__ = _pkg_version("consolens")
except PackageNotFoundError:  # running from a source tree without install
    __version__ = "0.0.0+unknown"
