"""Icons are graphics only (ADR 0014 §5): an allowlist check for SVG files.

A browser frontend renders icons from packs, which anyone can write, so an icon must not be
able to run scripts, react to events or fetch anything. Rather than look for known dangers,
only listed elements and attributes are accepted, and every reference must stay inside the
file. The XML is parsed by defusedxml, which refuses DTDs and entity expansion.
"""

from __future__ import annotations

import re
from xml.etree.ElementTree import ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
XML_NS = "http://www.w3.org/XML/1998/namespace"
MAX_ICON_BYTES = 64 * 1024

ELEMENTS = frozenset(
    {
        "svg",
        "g",
        "defs",
        "symbol",
        "use",
        "path",
        "rect",
        "circle",
        "ellipse",
        "line",
        "polyline",
        "polygon",
        "linearGradient",
        "radialGradient",
        "stop",
        "clipPath",
        "mask",
        "title",
        "desc",
    }
)

ATTRIBUTES = frozenset(
    {
        # structure and geometry
        "id",
        "class",
        "style",
        "version",
        "viewBox",
        "preserveAspectRatio",
        "width",
        "height",
        "x",
        "y",
        "x1",
        "y1",
        "x2",
        "y2",
        "cx",
        "cy",
        "r",
        "rx",
        "ry",
        "fx",
        "fy",
        "fr",
        "d",
        "points",
        "pathLength",
        "transform",
        "transform-origin",
        "href",
        # gradients, clipping and masking
        "offset",
        "gradientUnits",
        "gradientTransform",
        "spreadMethod",
        "clipPathUnits",
        "maskUnits",
        "maskContentUnits",
        # presentation
        "fill",
        "fill-opacity",
        "fill-rule",
        "stroke",
        "stroke-width",
        "stroke-linecap",
        "stroke-linejoin",
        "stroke-miterlimit",
        "stroke-dasharray",
        "stroke-dashoffset",
        "stroke-opacity",
        "opacity",
        "color",
        "color-interpolation",
        "display",
        "visibility",
        "overflow",
        "clip-path",
        "clip-rule",
        "mask",
        "stop-color",
        "stop-opacity",
        "vector-effect",
        "paint-order",
        "shape-rendering",
        # accessibility
        "role",
    }
)

_URL = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.IGNORECASE)
_STYLE_FORBIDDEN = ("@import", "expression(", "javascript:", "\\")


def _split(name: str) -> tuple[str | None, str]:
    if name.startswith("{"):
        namespace, _, local = name[1:].partition("}")
        return namespace, local
    return None, name


def _value_problems(name: str, value: str) -> list[str]:
    problems: list[str] = []
    for _, target in _URL.findall(value):
        if not target.startswith("#"):
            problems.append(f"`{name}` refers outside the file: url({target})")
    if "url(" in value.lower() and not _URL.search(value):
        problems.append(f"`{name}` has a malformed url()")
    if name == "style":
        lowered = value.lower()
        problems.extend(
            f"`style` contains {token!r}" for token in _STYLE_FORBIDDEN if token in lowered
        )
    return problems


def _attribute_problems(element: str, raw_name: str, value: str) -> list[str]:
    namespace, name = _split(raw_name)
    if namespace == XLINK_NS and name == "href":
        namespace = None
    if namespace == XML_NS and name in ("lang", "space"):
        return []
    if namespace is not None:
        return [f"<{element}> attribute {name!r} from namespace {namespace} is not allowed"]
    if name.lower().startswith("on"):
        return [f"<{element}> has the event handler {name!r}"]
    if name not in ATTRIBUTES and not name.startswith("aria-"):
        return [f"<{element}> attribute {name!r} is not allowed"]
    if name == "href" and not value.startswith("#"):
        return [f"<{element}> refers outside the file: href={value!r}"]
    return _value_problems(name, value)


def svg_problems(data: bytes) -> list[str]:
    """Why `data` isn't a graphics-only SVG icon; empty if it is one."""
    if len(data) > MAX_ICON_BYTES:
        return [f"larger than {MAX_ICON_BYTES} bytes"]
    try:
        root = fromstring(data, forbid_dtd=True)
    except (DefusedXmlException, ParseError) as error:
        return [f"not a plain XML document: {error}"]
    problems: list[str] = []
    if root.tag != f"{{{SVG_NS}}}svg":
        problems.append("the root element must be <svg> in the SVG namespace")
    for element in root.iter():
        namespace, name = _split(element.tag)
        if namespace != SVG_NS or name not in ELEMENTS:
            problems.append(f"element <{name}> is not allowed")
            continue
        for attribute, value in element.attrib.items():
            problems.extend(_attribute_problems(name, attribute, value))
    return list(dict.fromkeys(problems))
