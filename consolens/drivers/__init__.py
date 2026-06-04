"""Bundled terminal-server drivers.

Importing this package triggers self-registration of every vendor driver
through the `@register_driver(...)` decorator.
"""

from consolens.drivers import lantronix
from consolens.drivers import opengear
from consolens.drivers import perle  # noqa: F401

__all__ = ["lantronix", "opengear", "perle"]
