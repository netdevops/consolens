"""Tests for the Opengear pmshell-output parser."""

from __future__ import annotations

from consolens.drivers.opengear import OpengearTerminalServer


PMSHELL_SAMPLE = """
Connected to pmshell...

 1: switch-core-01
 2: edge-router
 3: [disabled] spare-port
 4: rack5-pdu  (in use)
12: legacy-host

 q: quit
"""


def test_parses_basic_menu():
    ports = OpengearTerminalServer.parse_pmshell_output(PMSHELL_SAMPLE)
    numbers = [p.number for p in ports]
    assert numbers == [1, 2, 3, 4, 12]


def test_disabled_flag_recognised():
    ports = OpengearTerminalServer.parse_pmshell_output(PMSHELL_SAMPLE)
    by_num = {p.number: p for p in ports}
    assert by_num[3].enabled is False
    assert by_num[3].label == "spare-port"


def test_in_use_hint_stripped_from_label_but_kept_in_raw():
    ports = OpengearTerminalServer.parse_pmshell_output(PMSHELL_SAMPLE)
    p4 = next(p for p in ports if p.number == 4)
    assert p4.label == "rack5-pdu"
    assert p4.raw["hint"] == "(in use)"


def test_quit_option_not_parsed_as_port():
    ports = OpengearTerminalServer.parse_pmshell_output(PMSHELL_SAMPLE)
    assert all(p.number != 0 for p in ports)
    assert all("quit" not in p.label.lower() for p in ports)


def test_empty_input_yields_empty_list():
    assert OpengearTerminalServer.parse_pmshell_output("") == []


def test_duplicate_numbers_keep_last_occurrence():
    text = """
1: first-value
1: second-value
"""
    ports = OpengearTerminalServer.parse_pmshell_output(text)
    assert len(ports) == 1
    assert ports[0].label == "second-value"


def test_tolerates_dot_and_paren_separators():
    text = """
1. dotted-port
2) paren-port
3: colon-port
"""
    ports = OpengearTerminalServer.parse_pmshell_output(text)
    labels = {p.number: p.label for p in ports}
    assert labels == {1: "dotted-port", 2: "paren-port", 3: "colon-port"}
