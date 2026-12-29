import csv
import os
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

REQUIRED_FIELDS = ('sku', 'name', 'price', 'stock')

NORMALIZED_FIELDS = ('sku', 'name', 'price', 'stock')

ERROR_FIELDS = (
    'row_number',
    'sku',
    'name',
    'price',
    'stock',
    'error',
)

OUTPUT_ENCODING = 'utf-8-sig'


class CSVInputError(ValueError):
    """Raised when the uploaded CSV cannot be processed."""


@dataclass(frozen=True, slots=True)
class CSVProcessingResult:
    total_rows: int
    valid_rows: int
    error_rows: int


def normalize_price(value: str) -> str:
    value = (
        value.strip()
        .replace(' ', '')
        .replace('\u00a0', '')
        .replace('\u202f', '')
    )

    if not value:
        raise ValueError('Price is required.')

    if ',' in value and '.' in value:
        raise ValueError('Price cannot contain both comma and dot separators.')

    value = value.replace(',', '.')

    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', value):
        raise ValueError('Price must be a non-negative number.')

    return format(Decimal(value), 'f')


def normalize_stock(value: str) -> str:
    value = (
        value.strip()
        .replace(' ', '')
        .replace('\u00a0', '')
        .replace('\u202f', '')
    )

    if not re.fullmatch(r'[0-9]+', value):
        raise ValueError('Stock must be a non-negative integer.')

    return str(int(value))


def process_csv_file(
        input_path: Path,
        normalized_path: Path,
        errors_path: Path,
        options: dict[str, Any],
) -> CSVProcessingResult:
    delimiter: str = options['delimiter']
    encoding: str = options['encoding']
    column_mapping: dict[str, str] = options['column_mapping']

    missing_fields = [
        field
        for field in REQUIRED_FIELDS
        if field not in column_mapping
    ]

    if missing_fields:
        raise CSVInputError(
            f'Column mapping is missing fields: {", ".join(missing_fields)}'
        )

    source_headers = [
        column_mapping[field]
        for field in REQUIRED_FIELDS
    ]

    if len(set(source_headers)) != len(source_headers):
        raise CSVInputError(
            'Each logical field must map to a different CSV column.'
        )

    normalized_path.parent.mkdir(parents=True, exist_ok=True)

    normalized_temp = normalized_path.with_name(
        f'.{normalized_path.name}.tmp'
    )
    errors_temp = errors_path.with_name(
        f'.{errors_path.name}.tmp'
    )

    total_rows = 0
    valid_rows = 0
    error_rows = 0

    seen_skus: set[str] = set()

    try:
        with (
            input_path.open(
                'r',
                encoding=encoding,
                newline='',
            ) as source_file,
            normalized_temp.open(
                'w',
                encoding=OUTPUT_ENCODING,
                newline='',
            ) as normalized_file,
            errors_temp.open(
                'w',
                encoding=OUTPUT_ENCODING,
                newline='',
            ) as errors_file,
        ):
            reader = csv.reader(
                source_file,
                delimiter=delimiter,
                strict=True,
            )

            try:
                raw_headers = next(reader)
            except StopIteration as exc:
                raise CSVInputError(
                    'CSV file is empty or has no header.'
                ) from exc

            headers = [header.strip() for header in raw_headers]

            if not headers or any(not header for header in headers):
                raise CSVInputError(
                    'CSV contains an empty column name.'
                )

            if len(headers) != len(set(headers)):
                raise CSVInputError(
                    'CSV contains duplicate column names.'
                )

            header_indices = {
                header: index
                for index, header in enumerate(headers)
            }

            missing_headers = [
                header
                for header in source_headers
                if header not in header_indices
            ]

            if missing_headers:
                raise CSVInputError(
                    'Required columns not found: '
                    + ', '.join(missing_headers)
                )

            column_indices = {
                field: header_indices[column_mapping[field]]
                for field in REQUIRED_FIELDS
            }

            normalized_writer = csv.DictWriter(
                normalized_file,
                fieldnames=NORMALIZED_FIELDS,
                delimiter=delimiter,
                lineterminator='\n',
            )

            errors_writer = csv.DictWriter(
                errors_file,
                fieldnames=ERROR_FIELDS,
                delimiter=delimiter,
                lineterminator='\n',
            )

            normalized_writer.writeheader()
            errors_writer.writeheader()

            for row in reader:
                row_number = reader.line_num

                if not row or all(not cell.strip() for cell in row):
                    continue

                total_rows += 1

                raw_values = {
                    field: (
                        row[index]
                        if index < len(row)
                        else ''
                    )
                    for field, index in column_indices.items()
                }

                sku = raw_values['sku'].strip()
                name = raw_values['name'].strip()

                errors: list[str] = []

                if len(row) != len(headers):
                    errors.append(
                        f'Expected {len(headers)} columns, got {len(row)}.'
                    )

                if not sku:
                    errors.append('SKU is required.')

                if not name:
                    errors.append('Name is required.')

                try:
                    price = normalize_price(raw_values['price'])
                except ValueError as exc:
                    errors.append(str(exc))
                    price = ''

                try:
                    stock = normalize_stock(raw_values['stock'])
                except ValueError as exc:
                    errors.append(str(exc))
                    stock = ''

                if sku and sku in seen_skus:
                    errors.append('Duplicate SKU in the CSV file.')

                if errors:
                    errors_writer.writerow({
                        'row_number': row_number,
                        'sku': raw_values['sku'],
                        'name': raw_values['name'],
                        'price': raw_values['price'],
                        'stock': raw_values['stock'],
                        'error': '; '.join(errors),
                    })

                    error_rows += 1
                    continue

                seen_skus.add(sku)

                normalized_writer.writerow({
                    'sku': sku,
                    'name': name,
                    'price': price,
                    'stock': stock,
                })

                valid_rows += 1

        if total_rows == 0:
            raise CSVInputError(
                'CSV file does not contain any data rows.'
            )

        os.replace(normalized_temp, normalized_path)
        os.replace(errors_temp, errors_path)

        return CSVProcessingResult(
            total_rows=total_rows,
            valid_rows=valid_rows,
            error_rows=error_rows,
        )

    except UnicodeDecodeError as exc:
        raise CSVInputError(
            'Unable to decode CSV using the selected encoding.'
        ) from exc

    except csv.Error as exc:
        raise CSVInputError(
            'CSV file has an invalid structure or quoting.'
        ) from exc

    finally:
        normalized_temp.unlink(missing_ok=True)
        errors_temp.unlink(missing_ok=True)
