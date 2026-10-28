"""Layout (ADR 0022): integer geometry for scenes, built rather than adopted (P4, project
owner). Every decision uses integers, and record IDs break every tie, so the same inputs
give the same layout on every machine (P7).

- `shapes`: rectangles and points in grid units
- `cost`: the cost terms a layout minimises
- `order`: cycles, layers and crossing reduction (the Sugiyama framework)
- `level`: laying out one container's boxes
- `place`: placing one box among fixed ones, and pushing
- `clusters`: arranging boxes that overlap because they share descendants
- `route`: orthogonal routes between ports
"""
