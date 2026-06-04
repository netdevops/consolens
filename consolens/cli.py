"""Command-line wrapper around :class:`ConsoleServerManager`."""

from __future__ import annotations

import argparse
import getpass
import json
import logging
import sys
from dataclasses import asdict
from typing import Sequence

from consolens.manager import ConsoleServerManager
from consolens.models import PortReport
from consolens.registry import list_drivers


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="consolens",
        description=(
            "Discover and report on devices attached to terminal/console "
            "server ports."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    report_p = subparsers.add_parser(
        "report",
        help="Probe every port on a terminal server and print a report.",
    )
    _add_common_args(report_p)
    report_p.add_argument(
        "--format",
        choices=("table", "json"),
        default="table",
        help="Output format (default: table).",
    )

    identify_p = subparsers.add_parser(
        "identify",
        help="Probe a single port and print what is attached.",
    )
    _add_common_args(identify_p)
    identify_p.add_argument(
        "--port-number",
        required=True,
        type=int,
        help="Numeric port to identify (matches the pmshell port number).",
    )
    identify_p.add_argument(
        "--format",
        choices=("table", "json"),
        default="table",
    )

    subparsers.add_parser(
        "list-drivers",
        help="List vendor drivers registered in this build.",
    )

    return parser


def _add_common_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--vendor", required=True, help="Driver vendor (e.g. opengear).")
    p.add_argument("--host", required=True, help="Terminal-server hostname or IP.")
    p.add_argument("--username", required=True)
    p.add_argument(
        "--password",
        help="Password (omit to be prompted on stdin).",
    )
    p.add_argument(
        "--ssh-port",
        type=int,
        default=22,
        help="SSH port to the terminal server itself (default: 22).",
    )
    p.add_argument(
        "--probe-show-commands",
        action="store_true",
        help=(
            "Allow the discovery layer to send show-style commands to "
            "attached devices. Off by default to keep probes read-only."
        ),
    )
    p.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        help="Increase log verbosity (repeat for more).",
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "list-drivers":
        for name in list_drivers():
            print(name)
        return 0

    _configure_logging(args.verbose)
    password = args.password or getpass.getpass(
        f"Password for {args.username}@{args.host}: "
    )

    manager = ConsoleServerManager(
        vendor=args.vendor,
        host=args.host,
        username=args.username,
        password=password,
        probe_show_commands=args.probe_show_commands,
        driver_kwargs={"port": args.ssh_port},
    )

    try:
        with manager:
            if args.command == "report":
                reports = manager.report()
                _emit(reports, args.format)
                return 0
            if args.command == "identify":
                report = manager.identify(args.port_number)
                _emit([report], args.format)
                return 0
    except Exception as exc:  # pragma: no cover - top-level handler
        print(f"error: {exc}", file=sys.stderr)
        return 1

    parser.error(f"unknown command: {args.command}")
    return 2


def _configure_logging(verbosity: int) -> None:
    level = logging.WARNING
    if verbosity == 1:
        level = logging.INFO
    elif verbosity >= 2:
        level = logging.DEBUG
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")


def _emit(reports: list[PortReport], fmt: str) -> None:
    if fmt == "json":
        payload = [_report_to_dict(r) for r in reports]
        print(json.dumps(payload, indent=2, default=str))
        return
    _print_table(reports)


def _report_to_dict(report: PortReport) -> dict:
    data = asdict(report)
    data["status"] = report.status.value
    data["label_matches_hostname"] = report.label_matches_hostname
    return data


def _print_table(reports: list[PortReport]) -> None:
    header = ("Port", "Status", "Label", "Hostname", "Device Type", "Conf", "Match")
    rows: list[tuple[str, ...]] = [header]
    for r in reports:
        attached = r.attached
        rows.append(
            (
                str(r.port.number),
                r.status.value,
                r.port.label or "-",
                (attached.hostname if attached and attached.hostname else "-"),
                (attached.device_type if attached and attached.device_type else "-"),
                (f"{attached.confidence:.2f}" if attached else "-"),
                _match_cell(r.label_matches_hostname),
            )
        )
    widths = [max(len(row[i]) for row in rows) for i in range(len(header))]
    for i, row in enumerate(rows):
        line = "  ".join(cell.ljust(widths[j]) for j, cell in enumerate(row))
        print(line)
        if i == 0:
            print("  ".join("-" * w for w in widths))


def _match_cell(value: bool | None) -> str:
    if value is None:
        return "-"
    return "yes" if value else "NO"


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
