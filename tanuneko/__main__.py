from __future__ import annotations

import argparse
import sys

from skills.mttr.mttr import run as mttr_run


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tanuneko",
        description="Tanuneko Agent Skills CLI",
    )
    subparsers = parser.add_subparsers(dest="command")
    subparsers.required = True

    mttr = subparsers.add_parser("mttr", help="Calculate DoRA MTTR from PagerDuty incidents")
    mttr.add_argument("keyword", nargs="?", default=None, help="filter by service name or title")

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "mttr":
        mttr_run(keyword=args.keyword)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
