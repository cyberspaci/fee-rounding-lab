import contextlib
import io
import json
import unittest
from unittest.mock import patch

from fee_rounding_lab import compare, format_amount, main, parse_amount, read_amounts, round_fee


class AmountTests(unittest.TestCase):
    def test_parse_and_format_exact_minor_units(self):
        self.assertEqual(parse_amount("12.30", 2), 1230)
        self.assertEqual(format_amount(1230, 2), "12.30")
        self.assertEqual(format_amount(7, 0), "7")
        self.assertEqual(format_amount(-7, 2), "-0.07")

    def test_accepts_only_zeroes_beyond_scale(self):
        self.assertEqual(parse_amount("1.2300", 2), 123)
        with self.assertRaises(ValueError):
            parse_amount("1.2301", 2)

    def test_rejects_negative_exponent_and_malformed_amounts(self):
        for value in ("-1.00", "+1", "1e2", "1,000", "", ".50", "NaN"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_amount(value, 2)


class RoundingTests(unittest.TestCase):
    def test_rounding_modes_at_exact_half_minor_unit(self):
        # One whole unit at 50% yields exactly half a minor unit when scale is zero.
        self.assertEqual(round_fee(1, 5000, "half-up"), 1)
        self.assertEqual(round_fee(1, 5000, "half-even"), 0)
        self.assertEqual(round_fee(1, 5000, "down"), 0)
        self.assertEqual(round_fee(1, 5000, "up"), 1)

    def test_batch_and_per_transaction_rounding_can_differ(self):
        amounts = [parse_amount(x, 2) for x in ("100.24", "100.25", "100.25")]
        result = compare(amounts, 200, "half-up", 2)
        self.assertEqual(result["gross_total"], "300.74")
        self.assertEqual(result["fee_rounded_per_transaction"], "6.02")
        self.assertEqual(result["fee_rounded_on_total"], "6.01")
        self.assertEqual(result["difference_per_transaction_minus_total"], "0.01")

    def test_zero_rate_and_whole_unit_currency(self):
        result = compare([120, 99], 0, "half-up", 0)
        self.assertEqual(result["fee_rounded_per_transaction"], "0")
        self.assertEqual(result["net_if_rounded_on_total"], "219")

    def test_rejects_rate_outside_supported_range(self):
        with self.assertRaises(ValueError):
            compare([100], 10001, "half-up", 2)


class CsvAndCliTests(unittest.TestCase):
    def test_csv_header_and_rows(self):
        self.assertEqual(read_amounts(io.StringIO("amount,note\n1.00,one\n2.50,two\n"), 2), [100, 250])

    def test_csv_rejects_duplicate_header_and_invalid_amount_without_echoing_value(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            read_amounts(io.StringIO("amount,amount\n1,2\n"), 0)
        with self.assertRaisesRegex(ValueError, "row 1") as caught:
            read_amounts(io.StringIO("amount\nsecret-value\n"), 2)
        self.assertNotIn("secret-value", str(caught.exception))

    def test_json_cli_outputs_exact_strings_without_input_rows(self):
        source = io.StringIO("amount\n100.24\n100.25\n100.25\n")
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch("sys.stdin", source), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            result = main(["-", "--rate-bps", "200", "--format", "json"])
        self.assertEqual(result, 0)
        report = json.loads(stdout.getvalue())
        self.assertEqual(report["gross_total"], "300.74")
        self.assertEqual(report["fee_rounded_on_total"], "6.01")
        self.assertEqual(stderr.getvalue(), "")

    def test_cli_rejects_invalid_rate(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            result = main(["-", "--rate-bps", "10001"])
        self.assertEqual(result, 2)
        self.assertIn("10000", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
