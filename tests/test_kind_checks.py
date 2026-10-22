"""Kind checks (slice 1 step 4b): G1–G4, S8 for lists, K14, inheritance, the domain."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from conftest import REPO

from pernocta.packapi.testing import check_domain
from pernocta.project import ProjectResult, load_project
from pernocta.store.files import HEADER

E = '[[element]]\nid = "{id}"\nkinds = {{ exact = ["{kind}"] }}\nname = "{name}"\n'
P = (
    '[[port]]\nid = "{id}"\nelement = "{element}"\nname = "{name}"\ndirection = "{direction}"\n'
    "{extra}"
)
C = '[[connection]]\nid = "{id}"\nfrom = "{source}"\nto = "{target}"\n{extra}'


@pytest.fixture
def packs(tmp_path: Path) -> Path:
    root = tmp_path / "packs"
    shutil.copytree(REPO / "tests" / "packs" / "testkit", root / "testkit")
    return root


def _load(project: Path, packs: Path, conventions: str = "", **files: str) -> ProjectResult:
    (project / "pernocta.toml").write_text(
        f'format = 1\n\n[packs]\ntestkit = "*"\n{conventions}', encoding="utf-8"
    )
    (project / "model").mkdir(exist_ok=True)
    for stem, body in files.items():
        (project / "model" / f"{stem}.toml").write_text(HEADER + "\n" + body, encoding="utf-8")
    return load_project(project, packs)


def _graded(result: ProjectResult, *codes: str) -> list[tuple[str, str, str]]:
    return [(f.code, f.severity, f.message) for f in result.findings if f.code in codes]


def _pair(source: str, target: str, connection: str, roles: str = "") -> dict[str, str]:
    """Two elements, a producing port and a consuming port, and one connection."""
    return {
        "elements": E.format(id="E-AAAAAAAA", kind="testkit.component", name="a")
        + "\n"
        + E.format(id="E-BBBBBBBB", kind="testkit.component", name="b"),
        "ports": P.format(
            id="P-AAAAAAAA", element="E-AAAAAAAA", name="out", direction="produces", extra=source
        )
        + "\n"
        + P.format(
            id="P-BBBBBBBB", element="E-BBBBBBBB", name="in", direction="consumes", extra=target
        ),
        "connections": C.format(
            id="C-AAAAAAAA", source="P-AAAAAAAA", target="P-BBBBBBBB", extra=connection
        ),
    }


TRIGGER = 'kinds = { exact = ["trigger"] }\n'
DATA = 'kinds = { exact = ["data"] }\n'


def test_a_connection_within_its_ports(empty_project: Path, packs: Path) -> None:
    fits = _load(empty_project, packs, **_pair(TRIGGER, TRIGGER, TRIGGER))
    assert _graded(fits, "G1") == []
    wrong = _load(empty_project, packs, **_pair(TRIGGER, DATA, TRIGGER))
    assert _graded(wrong, "G1") == [
        ("G1", "error", "the connection is of kind 'trigger', which port b:in doesn't take part in")
    ]
    required = 'kinds = { must = ["data"], may = ["data", "trigger"] }\n'
    lacking = _load(empty_project, packs, **_pair(TRIGGER, required, TRIGGER))
    assert (
        "G1",
        "error",
        "port b:in takes part only in connections of kind 'data'; this one isn't",
    ) in _graded(lacking, "G1")


def test_refinement_counts(empty_project: Path, packs: Path) -> None:
    interrupt = 'kinds = { exact = ["testkit.interrupt"] }\n'
    # An interrupt is also a wait and a trigger, which a port of triggers alone excludes.
    narrow = _load(empty_project, packs, **_pair(interrupt, TRIGGER, interrupt))
    assert [m for _, _, m in _graded(narrow, "G1")] == [
        "the connection is of kind 'testkit.interrupt', which port b:in doesn't take part in"
    ]
    wide = 'kinds = { exact = ["testkit.interrupt", "testkit.wait", "trigger"] }\n'
    assert _graded(_load(empty_project, packs, **_pair(wide, wide, interrupt)), "G1") == []


FAST = (
    '[[kind]]\nname = "custom.fast"\napplies_to = [\n  "connection",\n]\n'
    'refines = [\n  "trigger",\n]\n'
)


def test_more_specific_kinds_add_meaning(empty_project: Path, packs: Path) -> None:
    fast = 'kinds = { exact = ["custom.fast"] }\n'
    # A fast trigger is more than a trigger, so a port of plain triggers excludes it.
    narrow = _load(empty_project, packs, kinds=FAST, **_pair(TRIGGER, TRIGGER, fast))
    assert [m for _, _, m in _graded(narrow, "G1")] == [
        "the connection is of kind 'custom.fast', which port a:out doesn't take part in",
        "the connection is of kind 'custom.fast', which port b:in doesn't take part in",
    ]
    # A port that takes at least triggers, and leaves the rest open, takes it.
    open_port = 'kinds = { must = ["trigger"] }\n'
    wide = _load(empty_project, packs, kinds=FAST, **_pair(open_port, open_port, fast))
    assert _graded(wide, "G1") == []
    # A plain trigger lacks what a port of fast triggers requires.
    general = _load(empty_project, packs, kinds=FAST, **_pair(fast, fast, TRIGGER))
    assert [m for _, _, m in _graded(general, "G1")] == [
        "port a:out takes part only in connections of kind 'custom.fast'; this one isn't",
        "port b:in takes part only in connections of kind 'custom.fast'; this one isn't",
    ]
    # A list for a more specific kind than the port carries is reported.
    listed = TRIGGER + 'affected_by."custom.fast" = []\n'
    result = _load(empty_project, packs, kinds=FAST, **_pair(listed, TRIGGER, TRIGGER))
    assert [m for _, _, m in _graded(result, "S8")] == [
        "lists what affects it along kind 'custom.fast', which the port can't carry"
    ]


def test_unknown_kinds_are_possible_mismatches(empty_project: Path, packs: Path) -> None:
    unknown = _load(empty_project, packs, **_pair(TRIGGER, TRIGGER, ""))
    assert _graded(unknown, "G1") == [
        (
            "G1",
            "warning",
            "the connection's kinds may not fit port a:out's: the connection's kinds aren't known",
        ),
        (
            "G1",
            "warning",
            "the connection's kinds may not fit port b:in's: the connection's kinds aren't known",
        ),
    ]
    undecided = 'kinds = { may = ["data", "trigger"], basis = "open" }\n'
    opened = _load(empty_project, packs, **_pair(TRIGGER, TRIGGER, undecided))
    assert {severity for _, severity, _ in _graded(opened, "G1")} == {"info"}


def test_messages_bring_their_kinds(empty_project: Path, packs: Path) -> None:
    call = 'protocol = { exact = "testkit.call@1" }\n'
    files = _pair(
        call + 'role = { exact = "caller" }\n',
        call + 'role = { exact = "callee" }\n',
        DATA + 'protocol = { exact = "testkit.call@1" }\nmessage = "call"\n',  # call: data, trigger
    )
    result = _load(empty_project, packs, **files)
    assert _graded(result, "G2") == [
        (
            "G2",
            "error",
            "implements message 'call' of testkit.call@1, which is of kind 'trigger'; "
            "the connection is not",
        )
    ]


def test_roles_require_element_kinds(empty_project: Path, packs: Path) -> None:
    protocols = (
        '[[protocol]]\nname = "custom.store@1"\nroles = [\n  "client",\n  "server",\n]\n'
        'messages = [\n  "put",\n]\n'
        'role.server = { kinds = ["testkit.queue"] }\n'
        'message.put = { from = "client", to = "server", kinds = ["data"], type = "nothing" }\n'
    )
    server = 'protocol = { exact = "custom.store@1" }\nrole = { exact = "server" }\n'
    files = _pair("", server, "")
    result = _load(empty_project, packs, protocols=protocols, **files)
    assert _graded(result, "G3") == [
        (
            "G3",
            "error",
            "plays role 'server' of custom.store@1 (port in), which needs kind "
            "'testkit.queue'; 'testkit.component' is not one",
        )
    ]
    files["elements"] = files["elements"].replace(
        '["testkit.component"] }\nname = "b"', '["testkit.queue"] }\nname = "b"'
    )
    assert _graded(_load(empty_project, packs, protocols=protocols, **files), "G3") == []


def test_conventions(empty_project: Path, packs: Path) -> None:
    convention = '\n[conventions.kinds]\ntrigger = ["data"]\n'
    interrupt = 'kinds = { exact = ["testkit.interrupt", "testkit.wait", "trigger"] }\n'
    perhaps = 'kinds = { must = ["trigger"], may = ["data", "trigger"] }\n'
    both = 'kinds = { exact = ["data", "trigger"] }\n'
    result = _load(empty_project, packs, convention, **_pair(interrupt, perhaps, both))
    assert _graded(result, "G4") == [
        (
            "G4",
            "error",
            "by convention, kind 'trigger' goes with 'data': port out is 'trigger' "
            "and is not 'data'",
        ),
        (
            "G4",
            "warning",
            "by convention, kind 'trigger' goes with 'data': port in is 'trigger' "
            "and may not be 'data'",
        ),
    ]
    untyped = _load(empty_project, packs, convention, **_pair(DATA, DATA, ""))
    assert _graded(untyped, "G4") == [
        (
            "G4",
            "warning",
            "by convention, kind 'trigger' goes with 'data': the connection may "
            "be 'trigger' and may not be 'data'",
        )
    ]


def test_lists_for_kinds_a_port_cant_carry(empty_project: Path, packs: Path) -> None:
    source = DATA + "affected_by.trigger = []\naffected_by.data = []\n"
    result = _load(empty_project, packs, **_pair(source, DATA, DATA))
    assert [(c, m) for c, _, m in _graded(result, "S8")] == [
        ("S8", "lists what affects it along kind 'trigger', which the port can't carry")
    ]


KINDS = (
    '[[kind]]\nname = "custom.a"\napplies_to = [\n  "element",\n]\n'
    'attrs.size = { type = "testkit.count", default = 1 }\n\n'
    '[[kind]]\nname = "custom.b"\napplies_to = [\n  "element",\n]\n'
    'attrs.size = { type = "testkit.flag", default = 2 }\n\n'
    '[[kind]]\nname = "custom.both"\napplies_to = [\n  "element",\n]\n'
    'refines = [\n  "custom.a",\n  "custom.b",\n]\n\n'
    '[[kind]]\nname = "custom.below"\napplies_to = [\n  "element",\n]\n'
    'refines = [\n  "custom.both",\n]\n\n'
    '[[kind]]\nname = "custom.settled"\napplies_to = [\n  "element",\n]\n'
    'refines = [\n  "custom.a",\n  "custom.b",\n]\n'
    'attrs.size = { type = "testkit.count", default = 0 }\n\n'
    '[[kind]]\nname = "custom.pair"\napplies_to = [\n  "element",\n]\n'
    'refines = [\n  "testkit.component",\n  "testkit.queue",\n]\n'
)


def test_inherited_attributes_and_icons(empty_project: Path, packs: Path) -> None:
    result = _load(empty_project, packs, kinds=KINDS)
    # Conflicting defaults are reported where they meet, once.
    assert [(str(f.location), f.message) for f in result.findings if f.code == "K14"] == [
        (
            "model/kinds.toml:18 [custom.both].attrs.size",
            "inherits different defaults for attrs.size (1 from custom.a, 2 from custom.b): "
            "declare one here",
        )
    ]
    registry = result.registry
    size = registry.attributes("custom.settled")["size"]
    assert size.type == "(testkit.count) & (testkit.flag)"
    assert size.default == 0
    assert registry.attributes("custom.below")["size"].default is None
    # Icons: the kind's own, or the one every path agrees on.
    assert registry.icon("testkit.queue") == ("testkit.queue", "icons/queue.svg")
    assert registry.icon("custom.below") is None
    queue_only = registry.icon("custom.pair")  # both paths reach queue's or component's
    assert queue_only is None


def test_the_kind_domain_obeys_the_laws(empty_project: Path, packs: Path) -> None:
    registry = _load(empty_project, packs).registry
    domain = registry.kind_domain("connection")
    values = [
        domain.parse(t)
        for t in ("trigger", "data", "testkit.interrupt", "data, testkit.wait", "nothing")
    ]
    check_domain(domain, values)
    assert domain.render(domain.parse("testkit.interrupt")) == (
        "testkit.interrupt, testkit.wait, trigger"
    )
