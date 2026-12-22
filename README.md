# fee-rounding-lab

An offline, dependency-free Python CLI that shows how fee totals change when each transaction is rounded separately versus when a whole batch is rounded once. It uses integer arithmetic throughout, so binary floating-point cannot quietly change a cent (or a whole shilling).

## Why compare both?

A fee rate can produce fractions of a currency's smallest unit. Rounding each item and rounding the batch total are both used in real systems, but they can produce different totals. This tool makes that difference visible before you choose an approach for your own tests or implementation.

## Requirements and use

- Python 3.10 or newer
- Python standard library only; no install, network access, telemetry, or file writes

Prepare a CSV with one `amount` column. Any other columns are ignored; amount values are never printed individually.

```csv
amount,reference
100.24,test-a
100.25,test-b
100.25,test-c
```

Run the comparison at 200 basis points (2%), with two decimal places in the currency unit:

```sh
python3 fee_rounding_lab.py examples/transactions.csv --rate-bps 200 --minor-units 2
```

The synthetic example reports a total fee of `6.02` when rounded per transaction and `6.01` when rounded once on the total, using half-up rounding. To use whole-unit currencies such as UGX, pass `--minor-units 0` and supply integer amounts. The default is two decimal places.

Read from standard input or emit a machine-readable report:

```sh
cat transactions.csv | python3 fee_rounding_lab.py - --rate-bps 200 --format json
```

### Options

- `--rate-bps`: whole basis points, from `0` to `10000` (0% to 100%); one basis point is 0.01%.
- `--minor-units`: decimal places in one major currency unit, from 0 to 6 (default `2`). Amounts with extra decimal places are rejected unless the excess digits are zero.
- `--rounding`: `half-up` (default), `half-even`, `down`, or `up`. `up` rounds any fractional minor unit away from zero; inputs are non-negative, so this is the ceiling rule.
- `--format`: `text` (default) or `json`. Money values in JSON are strings, not floating-point numbers.

The report includes the gross total, both fee totals, the difference (per-transaction minus batch), and the net under each approach. It does not include individual rows or echo input values. CSV files must have a unique header named exactly `amount` and at least one data row. Blank or malformed amounts fail closed with a row number and no value in the error.

## Run the tests

```sh
python3 -m unittest discover -s tests -v
```

The suite uses only the standard library and synthetic inputs.

## Scope

This is a small comparison aid, not accounting, tax, payment, or settlement software. It assumes non-negative amounts in one consistent denomination and a fixed fee rate. It does not model refunds, taxes, minimum charges, currency conversion, or legal rules. Verify the rounding policy required by your own system before using any result operationally. Implementation was prepared with AI assistance; review it before production use.
