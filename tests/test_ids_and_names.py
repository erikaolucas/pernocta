from __future__ import annotations

import random

import pytest

from pernocta.model import names
from pernocta.model.ids import IdError, is_id, new_id, normalize_id


def test_new_id_format_and_prefix() -> None:
    for prefix in ("E", "P", "C", "R", "V", "I"):
        value = new_id(prefix)
        assert is_id(value, prefix)
        assert not is_id(value, "E" if prefix != "E" else "P")


def test_new_id_avoids_taken_ids() -> None:
    rng = random.Random(7)
    first = new_id("E", rng=random.Random(7))
    assert new_id("E", taken={first}, rng=rng) != first


def test_new_id_is_reproducible_with_a_seed() -> None:
    assert new_id("C", rng=random.Random(1)) == new_id("C", rng=random.Random(1))


@pytest.mark.parametrize(
    ("typed", "canonical"),
    [
        ("e-4k7q9mz2", "E-4K7Q9MZ2"),
        ("E-4K7Q9MZ2", "E-4K7Q9MZ2"),
        ("p-o1il0000", "P-0111" + "0000"),  # Crockford aliases: O→0, I→1, L→1
        ("  R-ABCDEFGH  ", "R-ABCDEFGH"),
    ],
)
def test_normalize_id(typed: str, canonical: str) -> None:
    assert normalize_id(typed) == canonical


@pytest.mark.parametrize("bad", ["E4K7Q9MZ2", "X-4K7Q9MZ2", "E-4K7Q", "E-4K7Q9MZU", ""])
def test_normalize_id_rejects(bad: str) -> None:
    with pytest.raises(IdError):
        normalize_id(bad)


@pytest.mark.parametrize("good", ["event_store", "a", "get_query", "v2"])
def test_snake_names(good: str) -> None:
    assert names.is_snake_name(good)


@pytest.mark.parametrize("bad", ["EventStore", "event-store", "_x", "x_", "a__b", "2x", ""])
def test_not_snake_names(bad: str) -> None:
    assert not names.is_snake_name(bad)


def test_registry_names_and_versions() -> None:
    assert names.is_registry_name("python.call")
    assert names.is_registry_name("custom.usgs_fdsn_event")
    assert not names.is_registry_name("Python.call")
    assert not names.is_registry_name("python.call@>=3.12")
    assert names.is_versioned_registry_name("python.call@>=3.12")
    assert not names.is_versioned_registry_name("python.call@>=3.12 <4")
    assert names.split_version("python.call@>=3.12") == ("python.call", ">=3.12")
    assert names.split_version("data") == ("data", None)
