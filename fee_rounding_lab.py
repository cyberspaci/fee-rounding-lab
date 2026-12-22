#!/usr/bin/env python3
"""Compare per-transaction and aggregate fee rounding, using integer arithmetic."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from typing import TextIO

RATE_DENOMINATOR = 10_000  # basis points per 100 percent
ROUNDING_MODES = ("half-up", "half-even", "down", "up")
_AMOUNT_RE = re.compile(r"[0-9]+(?:\.[0-9]*)?\Z")


def parse_amount(value: str, minor_units: int) -> int:
    """Parse a non-negative decimal amount into integer minor units."""
    if not 0 <= minor_units <= 6 or not isinstance(value, str):
        raise ValueError("invalid amount format")
    value = value.strip()
    if not _AMOUNT_RE.fullmatch(value):
        raise ValueError("invalid amount format")
    whole, dot, fraction = value.partition(".")
    if len(fraction) > minor_units and any(char != "0" for char in fraction[minor_units:]):
        raise ValueError("amount has more precision than the selected minor-unit scale")
    fraction = fraction[:minor_units].ljust(minor_units, "0")
    scale = 10 ** minor_units
    return int(whole) * scale + (int(fraction) if fraction else 0)


def format_amount(minor_value: int, minor_units: int) -> str:
    """Format an integer minor-unit value without floating-point arithmetic."""
    sign = "-" if minor_value < 0 else ""
    value = abs(minor_value)
    scale = 10 ** minor_units
    whole, fraction = divmod(value, scale)
    if minor_units == 0:
        return f"{sign}{whole}"
    return f"{sign}{whole}.{fraction:0{minor_units}d}"


def round_fee(amount_minor: int, rate_bps: int, mode: str) -> int:
    """Round amount * rate_bps / 10,000 to an integer minor-unit fee."""
    if mode not in ROUNDING_MODES:
        raise ValueError("unknown rounding mode")
    quotient, remainder = divmod(amount_minor * rate_bps, RATE_DENOMINATOR)
    if mode == "down":
        return quotient
    if mode == "up":
        return quotient + (remainder != 0)
    doubled = remainder * 2
    if mode == "half-up":
        return quotient + (doubled >= RATE_DENOMINATOR)
    return quotient + (doubled > RATE_DENOMINATOR or (doubled == RATE_DENOMINATOR and quotient % 2 == 1))


def read_amounts(stream: TextIO, minor_units: int) -> list[int]:
    """Read a CSV with exactly one `amount` column; never include values in errors."""
    reader = csv.DictReader(stream)
    headers = reader.fieldnames
    if not headers:
        raise ValueError("CSV needs a header row with an amount column")
    if len(headers) != len(set(headers)):
        raise ValueError("CSV header names must be unique")
    if headers.count("amount") != 1:
        raise ValueError("CSV needs exactly one column named amount")

    amounts: list[int] = []
    for record_number, row in enumerate(reader, start=1):
        if None in row or row.get("amount") is None:
            raise ValueError(f"row {record_number}: missing or extra CSV fields")
        try:
            amounts.append(parse_amount(row["amount"], minor_units))
        except ValueError:
            raise ValueError(f"row {record_number}: invalid amount format or precision") from None
    if not amounts:
        raise ValueError("CSV needs at least one data row")
    return amounts


def compare(amounts: list[int], rate_bps: int, mode: str, minor_units: int) -> dict[str, object]:
    if not amounts:
        raise ValueError("at least one amount is required")
    if not 0 <= rate_bps <= RATE_DENOMINATOR:
        raise ValueError("rate-bps must be between 0 and 10000 (0% to 100%)")
    if mode not in ROUNDING_MODES:
        raise ValueError("unknown rounding mode")
    if not 0 <= minor_units <= 6:
        raise ValueError("minor-units must be between 0 and 6")

    gross = sum(amounts)
    per_transaction_fee = sum(round_fee(amount, rate_bps, mode) for amount in amounts)
    aggregate_fee = round_fee(gross, rate_bps, mode)
    return {
        "transactions": len(amounts),
        "minor_units": minor_units,
        "rate_basis_points": rate_bps,
        "rounding": mode,
        "gross_total": format_amount(gross, minor_units),
        "fee_rounded_per_transaction": format_amount(per_transaction_fee, minor_units),
        "fee_rounded_on_total": format_amount(aggregate_fee, minor_units),
        "difference_per_transaction_minus_total": format_amount(per_transaction_fee - aggregate_fee, minor_units),
        "net_if_rounded_per_transaction": format_amount(gross - per_transaction_fee, minor_units),
        "net_if_rounded_on_total": format_amount(gross - aggregate_fee, minor_units),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compare fee rounding per transaction with rounding once on the batch total."
    )
    parser.add_argument("csv_file", help="CSV file with an amount column, or - to read standard input")
    parser.add_argument("--rate-bps", type=int, required=True, help="fee rate in basis points (1 bp = 0.01%%; range 0-10000)")
    parser.add_argument("--minor-units", type=int, default=2, help="decimal places in one major currency unit (default: 2; use 0 for whole-unit currencies)")
    parser.add_argument("--rounding", choices=ROUNDING_MODES, default="half-up", help="rounding rule (default: half-up)")
    parser.add_argument("--format", choices=("text", "json"), default="text", help="report format (default: text)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not 0 <= args.minor_units <= 6:
        print("error: minor-units must be between 0 and 6", file=sys.stderr)
        return 2
    if not 0 <= args.rate_bps <= RATE_DENOMINATOR:
        print("error: rate-bps must be between 0 and 10000 (0% to 100%)", file=sys.stderr)
        return 2
    try:
        if args.csv_file == "-":
            amounts = read_amounts(sys.stdin, args.minor_units)
        else:
            with open(args.csv_file, "r", encoding="utf-8-sig", newline="") as source:
                amounts = read_amounts(source, args.minor_units)
        result = compare(amounts, args.rate_bps, args.rounding, args.minor_units)
    except (OSError, UnicodeError):
        print("error: could not read CSV input", file=sys.stderr)
        return 2
    except (csv.Error, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"Transactions: {result['transactions']}")
        print(f"Gross total: {result['gross_total']}")
        print(f"Minor-unit scale: {args.minor_units}")
        print(f"Fee rate: {args.rate_bps} basis points; rounding: {args.rounding}")
        print(f"Fee rounded per transaction: {result['fee_rounded_per_transaction']}")
        print(f"Fee rounded once on total: {result['fee_rounded_on_total']}")
        print(f"Difference (per transaction minus total): {result['difference_per_transaction_minus_total']}")
        print(f"Net after per-transaction fee: {result['net_if_rounded_per_transaction']}")
        print(f"Net after one-time fee: {result['net_if_rounded_on_total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
