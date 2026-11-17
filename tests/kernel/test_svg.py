"""Icons are graphics only (ADR 0014 §5): the SVG allowlist."""

from __future__ import annotations

import pytest

from pernocta.store.svg import MAX_ICON_BYTES, svg_problems
from tests.support import REPO

ICONS = REPO / "tests" / "packs" / "testkit" / "0.1.0" / "icons"
NS = 'xmlns="http://www.w3.org/2000/svg"'
XLINK = 'xmlns:xlink="http://www.w3.org/1999/xlink"'


def _svg(body: str, attrs: str = "") -> bytes:
    return f'<svg {NS} {XLINK} viewBox="0 0 8 8"{attrs}>{body}</svg>'.encode()


def test_plain_icons_pass() -> None:
    for icon in sorted(ICONS.glob("*.svg")):
        assert svg_problems(icon.read_bytes()) == [], icon.name


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("<script>alert(1)</script>", "element <script> is not allowed"),
        ("<foreignObject><p>x</p></foreignObject>", "element <foreignObject> is not allowed"),
        ('<image href="a.png"/>', "element <image> is not allowed"),
        ('<animate attributeName="href" to="javascript:x"/>', "element <animate> is not allowed"),
        ("<style>rect { fill: red }</style>", "element <style> is not allowed"),
        ('<rect onclick="x()"/>', "<rect> has the event handler 'onclick'"),
        ('<use href="other.svg#a"/>', "<use> refers outside the file: href='other.svg#a'"),
        ('<use xlink:href="https://e.x/a.svg#a"/>', "<use> refers outside the file"),
        ('<rect fill="url(https://e.x/p)"/>', "`fill` refers outside the file: url(https://e.x/p)"),
        ("<rect style=\"fill: url('a.svg#p')\"/>", "`style` refers outside the file"),
        ("<rect style=\"@import 'x.css'\"/>", "`style` contains '@import'"),
        ('<rect data-x="1"/>', "<rect> attribute 'data-x' is not allowed"),
    ],
)
def test_refused(body: str, expected: str) -> None:
    problems = svg_problems(_svg(body))
    assert any(problem.startswith(expected) for problem in problems), problems


def test_foreign_namespaces_are_refused() -> None:
    inkscape = 'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"'
    problems = svg_problems(_svg('<g inkscape:label="layer"/>', f" {inkscape}"))
    assert problems == [
        "<g> attribute 'label' from namespace http://www.inkscape.org/namespaces/inkscape "
        "is not allowed"
    ]
    assert svg_problems(b"<svg><rect/></svg>")[0] == (
        "the root element must be <svg> in the SVG namespace"
    )


def test_dtds_entities_and_size_are_refused() -> None:
    entity = b'<!DOCTYPE svg [<!ENTITY a "aaaa">]><svg xmlns="http://www.w3.org/2000/svg">&a;</svg>'
    assert svg_problems(entity)[0].startswith("not a plain XML document")
    assert svg_problems(b"<svg")[0].startswith("not a plain XML document")
    padding = "<!--" + "x" * MAX_ICON_BYTES + "-->"
    assert svg_problems(_svg(padding)) == [f"larger than {MAX_ICON_BYTES} bytes"]
