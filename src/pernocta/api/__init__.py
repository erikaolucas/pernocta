"""The core API, version 0 (docs/spec/api.md): what every frontend and every operation slice
uses, and the only part of the core a frontend imports: findings and requirement kinds are
re-exported here. Each operation's own work and results are its slice's (ADR 0034 §3).

from pernocta import api
session = api.open_project()
print(session.get("quakelog.sync").to_json())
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
    ChangesResult,
    CheckResult,
    GetResult,
    InitResult,
    ListResult,
    Ref,
    ResourceResult,
    Result,
    RevisionResult,
    WriteResult,
)
from pernocta.api.session import Actor, Session, init, open_project
from pernocta.api.version import API_VERSION
from pernocta.model.records import LIFECYCLE
from pernocta.problems import Finding, Location, Severity
from pernocta.requirements import KINDS as REQUIREMENT_KINDS

__all__ = [
    "API_VERSION",
    "LIFECYCLE",
    "REQUIREMENT_KINDS",
    "Actor",
    "AlreadyExists",
    "ChangesResult",
    "CheckResult",
    "FetchFailed",
    "Finding",
    "GetResult",
    "InitResult",
    "InvalidChange",
    "ListResult",
    "Location",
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
    "open_project",
]
