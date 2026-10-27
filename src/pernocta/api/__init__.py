"""The core API, version 0 (docs/spec/api.md): what every frontend uses.

from pernocta import api
session = api.open_project()
print(session.check().to_json())
"""

from pernocta.api.errors import (
    AlreadyExists,
    PernoctaError,
    ProjectLoadError,
    ProjectNotFound,
    StaleWrite,
    UnknownReference,
    UsageError,
)
from pernocta.api.results import (
    CheckResult,
    FormatResult,
    GetResult,
    InitResult,
    ListResult,
    LockResult,
    NewRequirementResult,
    PacksResult,
    PackStatus,
    Ref,
    ResourceResult,
    Result,
)
from pernocta.api.session import Actor, Session, init, open_project
from pernocta.api.version import API_VERSION

__all__ = [
    "API_VERSION",
    "Actor",
    "AlreadyExists",
    "CheckResult",
    "FormatResult",
    "GetResult",
    "InitResult",
    "ListResult",
    "LockResult",
    "NewRequirementResult",
    "PackStatus",
    "PacksResult",
    "PernoctaError",
    "ProjectLoadError",
    "ProjectNotFound",
    "Ref",
    "ResourceResult",
    "Result",
    "Session",
    "StaleWrite",
    "UnknownReference",
    "UsageError",
    "init",
    "open_project",
]
