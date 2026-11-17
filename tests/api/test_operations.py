"""Registration (ADR 0034 §3, api.md §10): operations, prompts and resources declared as
data, by module, and collected. `tests.support.sample_operations` is a package of two
operation slices, as the real ones in `pernocta.operations` are."""

from __future__ import annotations

import pytest

from pernocta.api import operations
from pernocta.api.errors import UsageError
from tests.support import CLASHING, SAMPLE


def test_registered_operations() -> None:
    assert [o.name for o in operations.registered(SAMPLE)] == ["count", "echo", "retitle"]
    assert [p.name for p in operations.prompts(SAMPLE)] == ["tally"]
    # pernocta's own: each module of `pernocta.operations` declares what it offers.
    assert operations.registered()


def test_one_name_once() -> None:
    with pytest.raises(ValueError, match="registers the operation same"):
        operations.registered(CLASHING)


def test_arguments_are_checked() -> None:
    (_, echo, _) = operations.registered(SAMPLE)
    assert echo.checked({"words": ["hi"]}) == {"words": ["hi"], "times": 1, "loud": False}
    with pytest.raises(UsageError, match="echo takes words, times, loud, not shout"):
        echo.checked({"shout": True})
    with pytest.raises(UsageError, match="`times` is 1 or more"):
        echo.checked({"times": 0})


def test_schemas_include_what_operations_add() -> None:
    assert {"CountResult", "EchoResult"} <= operations.definitions(SAMPLE).keys()
    own = operations.definitions()
    assert all(o.result in own for o in operations.registered())


def test_resources() -> None:
    count, title = operations.resources(SAMPLE)
    assert (count.uri, count.template, title.listed is not None) == (
        "pernocta://count/{record_type}",
        True,
        True,
    )
    assert count.values("pernocta://count/element") == {"record_type": "element"}
    assert count.values("pernocta://count/element/more") is None
    assert count.values("pernocta://counts/element") is None
    two = operations.Resource("pernocta://t/{owner}/{id}", "t", "", "text/plain", count.read)
    assert two.values("pernocta://t/custom/E-6Q2CA7KX") == {"owner": "custom", "id": "E-6Q2CA7KX"}
    fixed = operations.Resource("pernocta://findings", "f", "", "text/plain", count.read)
    assert not fixed.template and fixed.values("pernocta://findings") == {}
