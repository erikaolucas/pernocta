"""The registry: every name a project can use, from the core, its packs and itself."""

from pernocta.registry.assemble import RegistryResult, assemble
from pernocta.registry.registry import Entry, Origin, Registry

__all__ = ["Entry", "Origin", "Registry", "RegistryResult", "assemble"]
