"""Two modules registering one name: refused."""

from pernocta.api import operations

OPERATIONS = (
    operations.Operation(
        name="same",
        params=(),
        result="CheckResult",
        run=lambda invocation, arguments: invocation.session().check(),
        lines=lambda result, finding, pernocta_dir, here: [],
    ),
)
