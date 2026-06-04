"""Shared fixtures and fakes for consolens unit tests.

The fakes here intentionally mimic only the slice of Netmiko's surface
that consolens touches: ``write_channel``, ``read_channel``,
``send_command_timing``, ``send_command``, ``find_prompt``, and
``disconnect``. That's enough to exercise the driver/manager/discovery
flow without bringing Netmiko into the test path.
"""

from __future__ import annotations

from collections import deque
from typing import Callable

import pytest


class FakeNetmikoConnection:
    """A scriptable stand-in for a Netmiko ``BaseConnection``.

    Tests queue up responses keyed by command string (for
    ``send_command_timing`` / ``send_command``) and queue up channel
    reads (for ``read_channel``). Anything the code-under-test writes via
    ``write_channel`` is recorded for later assertions.
    """

    def __init__(self) -> None:
        self.writes: list[str] = []
        self.disconnected = False
        self._channel_reads: deque[str] = deque()
        self._command_responses: dict[str, deque[str]] = {}
        self._prompt: str = ""

    # -- programming the fake ------------------------------------------- #

    def queue_channel_read(self, text: str) -> None:
        self._channel_reads.append(text)

    def queue_command(self, command: str, response: str) -> None:
        self._command_responses.setdefault(command, deque()).append(response)

    def set_prompt(self, prompt: str) -> None:
        self._prompt = prompt

    # -- the Netmiko-ish surface ---------------------------------------- #

    def write_channel(self, text: str) -> None:
        self.writes.append(text)

    def read_channel(self) -> str:
        if self._channel_reads:
            return self._channel_reads.popleft()
        return ""

    def send_command_timing(self, command: str, **_kwargs) -> str:
        queue = self._command_responses.get(command)
        if queue:
            return queue.popleft()
        return ""

    def send_command(self, command: str, **_kwargs) -> str:
        queue = self._command_responses.get(command)
        if queue:
            return queue.popleft()
        return ""

    def find_prompt(self) -> str:
        return self._prompt

    def disconnect(self) -> None:
        self.disconnected = True


@pytest.fixture
def fake_conn() -> FakeNetmikoConnection:
    return FakeNetmikoConnection()


@pytest.fixture
def patch_connect_handler(monkeypatch) -> Callable[[FakeNetmikoConnection], None]:
    """Patch ``netmiko.ConnectHandler`` to return a supplied fake."""

    def _apply(fake: FakeNetmikoConnection) -> None:
        def fake_connect_handler(**_kwargs):
            return fake

        # Patch at the import site Opengear uses (lazy import inside connect()).
        # The function is looked up via ``from netmiko import ConnectHandler``.
        import netmiko

        monkeypatch.setattr(netmiko, "ConnectHandler", fake_connect_handler)

    return _apply


@pytest.fixture(autouse=True)
def _reset_registry_state():
    """Re-import the bundled drivers each test in case a test mutated state.

    The registry itself is module-level and shouldn't churn between
    tests, but importing the drivers package is cheap and guarantees the
    bundled drivers are registered even if a test cleared the registry.
    """
    import consolens.drivers  # noqa: F401

    yield
