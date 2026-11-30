import pytest

from payments.money import MoneyError, format_minor, percent_of, split_evenly, to_minor


def test_to_minor_parses_decimal_strings():
    assert to_minor("1500.50", "KZT") == 150050
    assert to_minor("19.99", "USD") == 1999


def test_to_minor_accepts_uzs():
    assert to_minor("12500.00", "UZS") == 1250000
    assert format_minor(1250000, "UZS") == "12500.00 UZS"


def test_to_minor_rejects_fractions_of_a_minor_unit():
    with pytest.raises(MoneyError):
        to_minor("1.005", "USD")


def test_to_minor_rejects_unknown_currency():
    with pytest.raises(MoneyError):
        to_minor("10", "XYZ")


def test_format_minor():
    assert format_minor(150050, "KZT") == "1500.50 KZT"


def test_percent_of_rounds_half_up():
    assert percent_of(1000, 250) == 25
    assert percent_of(1, 5000) == 1


def test_split_evenly_adds_up():
    parts = split_evenly(1000, 3)
    assert parts == [334, 333, 333]
    assert sum(parts) == 1000
