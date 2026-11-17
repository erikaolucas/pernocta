"""Two modules registering one name: refused."""

from pernocta.api import operations
from pernocta.api.results import CheckResult

OPERATIONS = (
    operations.Operation(
        name="same",
        params=(),
        result="CheckResult",
        run=lambda invocation, arguments: CheckResult(()),
        lines=lambda result, finding, pernocta_dir, here: [],
    ),
)
