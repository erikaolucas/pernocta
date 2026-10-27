"""The core API, version 0 (docs/spec/api.md): what every frontend uses.

from pernocta import api
session = api.open_project()
print(session.check().to_json())
"""

from pernocta.api.errors import (
    AlreadyExists,
    FetchFailed,
    InvalidChange,
    PernoctaError,
    ProjectLoadError,
    ProjectNotFound,
    StaleWrite,
    UnknownReference,
    UsageError,
)
from pernocta.api.results import (
    CheckResult,
    FetchResult,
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
    WriteResult,
)
from pernocta.api.session import Actor, Session, init, open_project
from pernocta.api.version import API_VERSION
from pernocta.model.records import LIFECYCLE

__all__ = [
    "API_VERSION",
    "LIFECYCLE",
    "Actor",
    "AlreadyExists",
    "CheckResult",
    "FetchFailed",
    "FetchResult",
    "FormatResult",
    "GetResult",
    "InitResult",
    "InvalidChange",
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
    "WriteResult",
    "init",
    "open_project",
]
