"""Measures of a model (ADR 0034 §7): numbers that describe one state of a project, for
`check --stats` to report and for `status` and `diff` to compare. No thresholds: a measure
says how things are, and a finding, not a measure, says what is wrong.

- `coupling`: how interconnected the elements are along declared `requires` connections.
"""

from pernocta.metrics.coupling import Coupling, Edge, coupling, reachable

__all__ = ["Coupling", "Edge", "coupling", "reachable"]
