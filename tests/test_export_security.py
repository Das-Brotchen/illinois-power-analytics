import pytest

from app.export import sanitize_csv_cell


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@", "\t", "\r"])
def test_sanitize_csv_cell_blocks_spreadsheet_formulas(prefix):
    value = f"{prefix}dangerous()"
    assert sanitize_csv_cell(value) == f"'{value}"


def test_sanitize_csv_cell_preserves_normal_values():
    assert sanitize_csv_cell("Prairie State") == "Prairie State"
    assert sanitize_csv_cell(42) == 42
