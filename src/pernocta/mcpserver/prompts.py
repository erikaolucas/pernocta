"""The MCP server's prompts (ADR 0028 §1, api.md §8): workflows a person starts, each one
message that says what to do and carries what pernocta knows for it, so the agent begins
with the context in hand rather than a first tool call.

Each is registered by the operation slice it belongs to, in `PROMPTS` (ADR 0034 §3,
`pernocta.api.operations`): `scope_change` by `context`, `review_drift` by `check`. The
server presents every registered prompt and names none.

Pure: nothing here knows the SDK, so prompts are tested by rendering them on a session.
"""

from __future__ import annotations

from pernocta.api.operations import Argument, Prompt, prompts

PROMPTS: tuple[Prompt, ...] = prompts()
PROMPTS_BY_NAME = {p.name: p for p in PROMPTS}

__all__ = ["PROMPTS", "PROMPTS_BY_NAME", "Argument", "Prompt"]
