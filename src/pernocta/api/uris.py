"""The URIs that name what pernocta holds (api.md §5): `pernocta://requirement/R-EY9YGQ5V`,
`pernocta://icon/c4.component`. A URI is a reference, as an ID or a path is: the core
defines the scheme and hands URIs out in results, whatever answers them. The slices that
register resources (ADR 0034 §3) answer them, and build their templates here too
(`uri("element", "{id}")`), so no slice spells out another's URIs.
"""

from __future__ import annotations

SCHEME = "pernocta://"


def uri(*segments: str) -> str:
    """The URI of these path segments: `uri("requirement", key)`, `uri("findings")`."""
    return SCHEME + "/".join(segments)
