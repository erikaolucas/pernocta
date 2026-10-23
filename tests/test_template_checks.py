"""Template checks (slice 1 step 4e, ADR 0017): the mapping, conformance and flows.

Instances of testkit's call template (a caller asks, a callee answers, and the callee never
triggers the caller), written by the store and loaded with the pack installed.
"""

from __future__ import annotations

import dataclasses
import shutil
from pathlib import Path

import pytest
from conftest import REPO

from pernocta.model import (
    Connection,
    Element,
    Interval,
    Invariant,
    Model,
    NameSet,
    Port,
    TemplateEntry,
)
from pernocta.project import ProjectResult, load_project
from pernocta.store import ModelStore

ROOT, CALLER, CALLEE = "E-RRRRRRR0", "E-AAAAAAAA", "E-BBBBBBBB"
ASK, TAKE, ANSWER, HEAR = "P-AAAAAAA1", "P-BBBBBBB1", "P-BBBBBBB2", "P-AAAAAAA2"
CALL, RESULT, NEVER = "C-AAAAAAA1", "C-AAAAAAA2", "I-AAAAAAA1"
REQUEST = NameSet.exactly("data", "trigger")
DATA = NameSet.exactly("data")
COMPONENT = NameSet.exactly("testkit.component")


def _of(key: str, root: str | None = ROOT) -> frozenset[TemplateEntry]:
    return frozenset({TemplateEntry(f"testkit:{key}", root)})


def _instance() -> Model:
    """A complete, conforming instance of testkit:E-TKC00000."""
    elements = [
        Element(ROOT, "a_calls_b", templates=_of("E-TKC00000", None)),
        Element(
            CALLER, "a", kinds=COMPONENT, parents=frozenset({ROOT}), templates=_of("E-TKC00001")
        ),
        Element(
            CALLEE, "b", kinds=COMPONENT, parents=frozenset({ROOT}), templates=_of("E-TKC00002")
        ),
    ]
    request, response = Interval.exactly("testkit.request"), Interval.exactly("testkit.response")
    ports = [
        Port(
            ASK, CALLER, "ask", "produces", kinds=REQUEST, type=request, templates=_of("P-TKC00001")
        ),
        Port(
            TAKE,
            CALLEE,
            "take",
            "consumes",
            kinds=REQUEST,
            type=request,
            templates=_of("P-TKC00002"),
        ),
        Port(
            ANSWER,
            CALLEE,
            "answer",
            "produces",
            kinds=DATA,
            type=response,
            templates=_of("P-TKC00003"),
            affected_by={"data": frozenset({TAKE})},
        ),
        Port(
            HEAR, CALLER, "hear", "consumes", kinds=DATA, type=response, templates=_of("P-TKC00004")
        ),
    ]
    connections = [
        Connection(CALL, ASK, TAKE, kinds=REQUEST, type=request, templates=_of("C-TKC00001")),
        Connection(RESULT, ANSWER, HEAR, kinds=DATA, type=response, templates=_of("C-TKC00002")),
    ]
    invariants = [
        Invariant(
            NEVER,
            "trigger",
            "no_path",
            from_refs=frozenset({CALLEE}),
            to_refs=frozenset({CALLER}),
            templates=_of("I-TKC00001"),
        ),
    ]
    return Model(
        elements={e.id: e for e in elements},
        ports={p.id: p for p in ports},
        connections={c.id: c for c in connections},
        invariants={i.id: i for i in invariants},
    )


@pytest.fixture
def packs(tmp_path: Path) -> Path:
    root = tmp_path / "packs"
    shutil.copytree(REPO / "tests" / "packs" / "testkit", root / "testkit")
    return root


def _load(
    project: Path, packs: Path, model: Model, templates: Model | None = None
) -> ProjectResult:
    (project / "pernocta.toml").write_text(
        'format = 1\n\n[packs]\ntestkit = "*"\n', encoding="utf-8"
    )
    ModelStore(project).save(model, templates or Model())
    return load_project(project, packs)


def _found(result: ProjectResult, *codes: str) -> list[tuple[str, str, str, str]]:
    return [
        (f.code, f.severity, str(f.location), f.message)
        for f in result.findings
        if f.code in (codes or ("D7", "M1", "M2", "M3", "G5", "G6", "G7", "G8", "G9"))
    ]


Record = Element | Port | Connection | Invariant


def _replace(model: Model, *records: Record, remove: tuple[str, ...] = ()) -> Model:
    """The model with some records added or replaced, and some removed."""
    elements, ports = dict(model.elements), dict(model.ports)
    connections, invariants = dict(model.connections), dict(model.invariants)
    for record in records:
        match record:
            case Element():
                elements[record.id] = record
            case Port():
                ports[record.id] = record
            case Connection():
                connections[record.id] = record
            case Invariant():
                invariants[record.id] = record
    for key in remove:
        for table in (elements, ports, connections, invariants):
            table.pop(key, None)
    return Model(elements=elements, ports=ports, connections=connections, invariants=invariants)


def _with(model: Model, key: str, **fields: object) -> Record:
    """A record of the model with some fields changed."""
    record = (
        model.elements.get(key)
        or model.ports.get(key)
        or model.connections.get(key)
        or model.invariants.get(key)
    )
    assert record is not None
    return dataclasses.replace(record, **fields)  # pyright: ignore[reportArgumentType]


def test_a_conforming_instance(empty_project: Path, packs: Path) -> None:
    assert _found(_load(empty_project, packs, _instance())) == []


def test_missing_and_duplicate_images(empty_project: Path, packs: Path) -> None:
    model = _instance()
    second = Port(
        "P-AAAAAAA3",
        CALLER,
        "ask_again",
        "produces",
        kinds=REQUEST,
        type=Interval.exactly("testkit.request"),
        templates=_of("P-TKC00001"),
    )
    model = _replace(model, second, remove=(RESULT, NEVER))
    assert _found(_load(empty_project, packs, model), "M1", "M2") == [
        (
            "M2",
            "warning",
            "model/elements.toml:26 [E-RRRRRRR0].templates",
            "instance of element call (testkit:E-TKC00000) is incomplete: no image of "
            "connection testkit:C-TKC00002, invariant testkit:I-TKC00001",
        ),
        (
            "M1",
            "error",
            "model/ports.toml:26 [P-AAAAAAA3].templates",
            "is a second image of port call (testkit:P-TKC00001) in instance E-RRRRRRR0, "
            "after P-AAAAAAA1",
        ),
    ]


def test_entries_and_roots(empty_project: Path, packs: Path) -> None:
    model = _instance()
    other = Element("E-RRRRRRR1", "unrelated")
    model = _replace(
        model,
        other,
        _with(model, CALLER, templates=_of("E-TKC00001", None)),  # a part, without a root
        _with(model, ASK, templates=_of("P-TKC00001", "E-RRRRRRR1")),  # a root that isn't one
        _with(model, CALLEE, templates=frozenset({TemplateEntry("nowhere:E-TKC00002", ROOT)})),
    )
    messages = [
        (c, loc, m) for c, _, loc, m in _found(_load(empty_project, packs, model), "D7", "M1")
    ]
    assert (
        "D7",
        "model/elements.toml:15 [E-BBBBBBBB].templates",
        "template nowhere:E-TKC00002 is unknown: no pack 'nowhere' is listed in `[packs]`",
    ) in messages
    assert (
        "M1",
        "model/elements.toml:4 [E-AAAAAAAA].templates",
        "follows testkit:E-TKC00001, a part of a template, so its entry names its instance's "
        "`root`",
    ) in messages
    assert (
        "M1",
        "model/ports.toml:4 [P-AAAAAAA1].templates",
        "names E-RRRRRRR1 as the root of its instance of testkit:P-TKC00001, but E-RRRRRRR1 "
        "is no instance of that template",
    ) in messages


def test_images_in_their_place(empty_project: Path, packs: Path) -> None:
    model = _instance()
    model = _replace(
        model,
        _with(model, CALLEE, parents=frozenset[str]()),  # not inside the instance
        _with(model, HEAR, element=CALLEE),  # on the wrong element
        _with(model, RESULT, to_port=HEAR, from_port=ANSWER),
    )
    model = _replace(model, _with(model, TAKE, direction="produces"))
    found = [m for _, _, _, m in _found(_load(empty_project, packs, model), "M1")]
    assert (
        "as the image of element callee (testkit:E-TKC00002), isn't inside E-RRRRRRR0, the "
        "image of its template's parent"
    ) in found
    assert (
        "as the image of port result (testkit:P-TKC00004), belongs to E-BBBBBBBB, not to "
        "E-AAAAAAAA, the image of its template's element"
    ) in found
    assert (
        "as the image of port call (testkit:P-TKC00002), produces, where its template consumes"
        in found
    )


def test_kinds_and_types_within_their_templates(empty_project: Path, packs: Path) -> None:
    model = _instance()
    model = _replace(
        model,
        _with(model, CALLER, kinds=NameSet.exactly("testkit.queue")),  # a component: fine
        _with(model, CALLEE, kinds=NameSet()),  # unknown: possible
        # At least data, says the template's `must`: also being a trigger is allowed.
        _with(model, ANSWER, kinds=NameSet.exactly("data", "trigger")),
        _with(model, HEAR, type=Interval.exactly("testkit.request")),  # disjoint from response
        _with(model, ASK, type=Interval(may="testkit.message", basis="open")),  # possible
    )
    found = _found(_load(empty_project, packs, model), "G5", "G6")
    assert found == [
        (
            "G5",
            "warning",
            "model/elements.toml:15 [E-BBBBBBBB].kinds",
            "may not lie within the kinds of element callee (testkit:E-TKC00002): it may lack "
            "kind 'testkit.component'",
        ),
        (
            "G6",
            "info",
            "model/ports.toml:4 [P-AAAAAAA1].type",
            "may have a type outside that of port call (testkit:P-TKC00001) (at most "
            "testkit.request)",
        ),
        (
            "G6",
            "error",
            "model/ports.toml:15 [P-AAAAAAA2].type",
            "has a type that can't lie within that of port result (testkit:P-TKC00004) (at "
            "most testkit.response): no type is in both",
        ),
    ]


def test_what_may_affect_an_output(empty_project: Path, packs: Path) -> None:
    # The template's result may be affected by its call input and by `unmodelled`: an extra
    # input of the callee's that images nothing is admitted, the caller's ask is not.
    model = _instance()
    extra = Port("P-BBBBBBB3", CALLEE, "config", "consumes", kinds=DATA)
    model = _replace(
        model,
        extra,
        _with(model, ANSWER, affected_by={"data": frozenset({TAKE, "P-BBBBBBB3"})}),
    )
    assert _found(_load(empty_project, packs, model), "G7") == []
    project_template = Model(
        elements={
            "E-TTTTTTT0": Element("E-TTTTTTT0", "pipe"),
            "E-TTTTTTT1": Element("E-TTTTTTT1", "stage", parents=frozenset({"E-TTTTTTT0"})),
        },
        ports={
            "P-TTTTTTT1": Port("P-TTTTTTT1", "E-TTTTTTT1", "in", "consumes"),
            "P-TTTTTTT3": Port("P-TTTTTTT3", "E-TTTTTTT1", "control", "consumes"),
            "P-TTTTTTT2": Port(
                "P-TTTTTTT2",
                "E-TTTTTTT1",
                "out",
                "produces",
                affected_by={"data": frozenset({"P-TTTTTTT1"})},
            ),
        },
    )
    piped = Model(
        elements={
            "E-SSSSSSS0": Element(
                "E-SSSSSSS0", "pipe", templates=frozenset({TemplateEntry("custom:E-TTTTTTT0")})
            ),
            "E-SSSSSSS1": Element(
                "E-SSSSSSS1",
                "stage",
                parents=frozenset({"E-SSSSSSS0"}),
                templates=frozenset({TemplateEntry("custom:E-TTTTTTT1", "E-SSSSSSS0")}),
            ),
        },
        ports={
            "P-SSSSSSS1": Port(
                "P-SSSSSSS1",
                "E-SSSSSSS1",
                "in",
                "consumes",
                templates=frozenset({TemplateEntry("custom:P-TTTTTTT1", "E-SSSSSSS0")}),
            ),
            "P-SSSSSSS2": Port(
                "P-SSSSSSS3",
                "E-SSSSSSS1",
                "out",
                "produces",
                templates=frozenset({TemplateEntry("custom:P-TTTTTTT2", "E-SSSSSSS0")}),
            ),
        },
    )
    control = Port(
        "P-SSSSSSS4",
        "E-SSSSSSS1",
        "control",
        "consumes",
        templates=frozenset({TemplateEntry("custom:P-TTTTTTT3", "E-SSSSSSS0")}),
    )
    piped = dataclasses.replace(piped, ports={p.id: p for p in (*piped.ports.values(), control)})
    # No list: the output may depend on anything, which the template rules out: possible.
    assert _found(_load(empty_project, packs, piped, project_template), "G7") == [
        (
            "G7",
            "warning",
            "model/ports.toml:13 [P-SSSSSSS3].affected_by.data",
            "may be affected along kind 'data' by P-SSSSSSS4, unmodelled, which port out "
            "(custom:P-TTTTTTT2) doesn't allow (instance E-SSSSSSS0)",
        )
    ]
    # A written list is exact (ADR 0018): depending on the image of the template's control
    # input, which the template's output doesn't list, is definite.
    out = piped.ports["P-SSSSSSS3"]
    listed = dataclasses.replace(out, affected_by={"data": frozenset({"P-SSSSSSS4"})})
    piped = dataclasses.replace(piped, ports={**piped.ports, out.id: listed})
    assert _found(_load(empty_project, packs, piped, project_template), "G7") == [
        (
            "G7",
            "error",
            "model/ports.toml:13 [P-SSSSSSS3].affected_by.data",
            "is affected along kind 'data' by P-SSSSSSS4, which port out (custom:P-TTTTTTT2) "
            "doesn't allow (instance E-SSSSSSS0)",
        )
    ]


def test_invariant_copies_are_at_least_as_strong(empty_project: Path, packs: Path) -> None:
    model = _instance()
    weaker = _with(model, NEVER, kind="data", to_refs=frozenset({"P-AAAAAAA2"}))
    found = [m for _, _, _, m in _found(_load(empty_project, packs, _replace(model, weaker)), "G8")]
    assert found == [
        "covers kind 'data', which is not invariant testkit:I-TKC00001's kind 'trigger' or broader",
        "is weaker than invariant testkit:I-TKC00001: its `to` lacks E-AAAAAAAA",
    ]
    stronger = _with(model, NEVER, to_refs=frozenset({CALLER, ROOT}))
    assert _found(_load(empty_project, packs, _replace(model, stronger)), "G8") == []


def test_template_contexts_report_errors_only(empty_project: Path, packs: Path) -> None:
    # A project template that follows testkit's call, incompletely (a warning, not reported)
    # and with a part outside its instance (an error, reported); one of its parts follows
    # the template it is in (a cycle).
    templates = Model(
        elements={
            "E-TTTTTTT0": Element("E-TTTTTTT0", "rpc", templates=_of("E-TKC00000", None)),
            "E-TTTTTTT1": Element(
                "E-TTTTTTT1", "client", templates=_of("E-TKC00001", "E-TTTTTTT0")
            ),
            "E-TTTTTTT2": Element(
                "E-TTTTTTT2",
                "server",
                parents=frozenset({"E-TTTTTTT0"}),
                templates=frozenset({TemplateEntry("custom:E-TTTTTTT0")}),
            ),
        }
    )
    found = _found(_load(empty_project, packs, Model(), templates))
    assert [(c, s, loc) for c, s, loc, _ in found] == [
        ("M1", "error", "templates/elements.toml:11 [E-TTTTTTT1].templates"),
        ("M3", "error", "templates/elements.toml:18 [E-TTTTTTT2].templates"),
    ]
    assert found[1][3] == (
        "template cycle custom:E-TTTTTTT0 → custom:E-TTTTTTT0: a template can't follow itself"
    )


def test_flows_between_ports(empty_project: Path, packs: Path) -> None:
    model = _instance()
    model = _replace(
        model,
        # The call carries a response, which neither the asking nor the taking port has.
        _with(model, CALL, type=Interval.exactly("testkit.response")),
        # The result declares nothing: what the answering port produces is what it carries.
        _with(model, RESULT, type=Interval()),
    )
    # Abstract types are open world, so a response isn't known to be no request: the flow
    # is a known mismatch, not an impossible one. The result's derived type is safe.
    found = _found(_load(empty_project, packs, model), "G9")
    assert [(s, loc, m) for _, s, loc, m in found] == [
        (
            "warning",
            "model/connections.toml:4 [C-AAAAAAA1].type",
            "carries values port a_calls_b.a:ask doesn't produce (for example testkit.response)",
        ),
        (
            "warning",
            "model/connections.toml:4 [C-AAAAAAA1].type",
            "carries values port a_calls_b.b:take doesn't accept (for example testkit.response)",
        ),
    ]
