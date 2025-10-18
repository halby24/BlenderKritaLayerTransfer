"""Tests for data conversion helpers in model.py."""

import struct

import pytest
from PyQt5.QtCore import QByteArray

from model import Model


@pytest.mark.parametrize(
    "value,expected",
    [
        ("hello", b"hello"),
        (42, struct.pack("i", 42)),
        (3.14, struct.pack("d", 3.14)),
    ],
)
def test_encode_value_returns_qbytearray(value, expected):
    encoded = Model._encode_value(value)
    assert isinstance(encoded, QByteArray)
    assert encoded.data() == expected


@pytest.mark.parametrize(
    "raw,type_hint,expected",
    [
        (b"hello", str, "hello"),
        (struct.pack("i", 42), int, 42),
        (struct.pack("d", 3.14), float, pytest.approx(3.14)),
    ],
)
def test_decode_bytes_converts_to_expected_type(raw, type_hint, expected):
    assert Model._decode_bytes(raw, type_hint) == expected


@pytest.mark.parametrize(
    "value,type_hint,expected",
    [
        ("hello", str, "hello"),
        ("42", int, 42),
        ("3.14", float, pytest.approx(3.14)),
    ],
)
def test_parse_string_casts_to_target_type(value, type_hint, expected):
    assert Model._parse_string(value, type_hint) == expected
