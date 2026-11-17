"""Two modules registering one name: refused."""

from pernocta.api import operations
from pernocta.api.results import InitResult

OPERATIONS = (
    operations.Operation(
        name="same",
        params=(),
        result="InitResult",
        run=lambda invocation, arguments: InitResult(()),
        lines=lambda result, finding, pernocta_dir, here: [],
    ),
)
