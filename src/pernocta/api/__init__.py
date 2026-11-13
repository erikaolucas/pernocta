"""The core API, version 0 (docs/spec/api.md): what every frontend uses, and the only
part of the core a frontend imports: findings and requirement kinds are re-exported here.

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
from pernocta.api.install import install_pack
from pernocta.api.results import (
    ChangesResult,
    CheckResult,
    ContextResult,
    ExportResult,
    FetchResult,
    FormatResult,
    GetResult,
    InitResult,
    InstallResult,
    ListResult,
    LockResult,
    NewRequirementResult,
    PacksResult,
    PackStatus,
    Ref,
    ResourceResult,
    Result,
    RevisionResult,
    WriteResult,
)
from pernocta.api.session import Actor, Session, init, open_project
from pernocta.api.version import API_VERSION
from pernocta.export.likec4 import VERSION as LIKEC4_VERSION
from pernocta.model.records import LIFECYCLE
from pernocta.problems import Finding, Location, Severity
from pernocta.requirements import KINDS as REQUIREMENT_KINDS

__all__ = [
    "API_VERSION",
    "LIFECYCLE",
    "LIKEC4_VERSION",
    "REQUIREMENT_KINDS",
    "Actor",
    "AlreadyExists",
    "ChangesResult",
    "CheckResult",
    "ContextResult",
    "ExportResult",
    "FetchFailed",
    "FetchResult",
    "Finding",
    "FormatResult",
    "GetResult",
    "InitResult",
    "InstallResult",
    "InvalidChange",
    "ListResult",
    "Location",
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
    "RevisionResult",
    "Session",
    "Severity",
    "StaleWrite",
    "UnknownReference",
    "UsageError",
    "WriteResult",
    "init",
    "install_pack",
    "open_project",
]
